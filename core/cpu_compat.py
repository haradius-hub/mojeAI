"""Safe CPU feature detection and llama.cpp backend compatibility checks."""
import json
import os
import platform

from config import Config


def _normalise_arch(value):
    value = (value or "").lower()
    if value in ("amd64", "x86_64", "x64"):
        return "x86_64"
    if value in ("aarch64", "arm64"):
        return "aarch64"
    return value or "unknown"


def detect_cpu():
    """Return CPU architecture and instruction flags without loading llama_cpp."""
    architecture = _normalise_arch(platform.machine())
    flags = []
    processor = platform.processor() or platform.machine()
    try:
        import cpuinfo
        info = cpuinfo.get_cpu_info() or {}
        flags = sorted({str(flag).lower() for flag in info.get("flags", [])})
        processor = info.get("brand_raw") or processor
        architecture = _normalise_arch(info.get("arch") or architecture)
    except Exception:
        # Without reliable CPUID data we deliberately report no optional ISA.
        pass
    return {
        "architecture": architecture, "processor": processor, "flags": flags,
        "avx": "avx" in flags, "avx2": "avx2" in flags,
        "fma": "fma" in flags, "f16c": "f16c" in flags,
        "avx512": any(flag.startswith("avx512") for flag in flags),
    }


def _manifest_path():
    return os.path.join(Config.DATA_DIR, "llama_backend.json")


def backend_status():
    cpu = detect_cpu()
    result = {"available": False, "compatible": False, "state": "not_configured",
              "cpu": cpu, "build": None, "message": ""}
    try:
        with open(_manifest_path(), "r", encoding="utf-8") as handle:
            manifest = json.load(handle)
    except FileNotFoundError:
        result["message"] = (
            "Lokální CPU backend nemá ověřený instalační záznam. "
            "Spusť tools\\verify_existing_llama_backend.bat pro kontrolu stávající instalace "
            "nebo repair_llama_backend.bat pro novou bezpečnou instalaci. "
            "Cloudové modely zůstávají dostupné."
        )
        return result
    except Exception as exc:
        result["state"] = "invalid_manifest"
        result["message"] = f"Záznam instalace CPU backendu nelze přečíst: {type(exc).__name__}: {exc}"
        return result

    result["build"] = manifest
    if manifest.get("avx512_enabled") is not False:
        result["state"] = "unsafe_build"
        result["message"] = "Backend nepotvrdil vypnutí AVX-512; lokální backend zůstává zablokován."
        return result

    installed_arch = _normalise_arch(manifest.get("architecture"))
    if installed_arch not in ("unknown", cpu["architecture"]):
        result["state"] = "architecture_mismatch"
        result["message"] = "Backend byl ověřen pro jinou architekturu procesoru."
        return result

    required = {str(item).lower() for item in manifest.get("required_features", [])}
    missing = sorted(required.difference(cpu["flags"]))
    if missing:
        result["state"] = "incompatible_cpu"
        result["message"] = (
            "Backend vyžaduje instrukce, které procesor nepodporuje: "
            + ", ".join(missing) + ". Lokální backend je vypnutý; cloudové modely mohou dál fungovat."
        )
        return result

    method = manifest.get("verification_method")
    if method == "runtime_probe":
        probe = manifest.get("runtime_probe") or {}
        if probe.get("success") is not True:
            result["state"] = "unverified_build"
            result["message"] = "Runtime kontrola backendu není úplná; lokální backend zůstává vypnutý."
            return result
        result["message"] = (
            "Stávající lokální backend prošel izolovanou runtime kontrolou "
            f"({manifest.get('profile', 'CPU')}). Výpis knihovny nehlásí AVX-512. "
            "Nejde o úplný statický audit všech instrukcí DLL."
        )
    elif manifest.get("safe_cpu_build") is True:
        result["message"] = (
            f"Lokální CPU backend je kompatibilní ({manifest.get('profile', 'CPU')}); "
            "instalace má ověřený bezpečný build."
        )
    else:
        result["state"] = "unverified_build"
        result["message"] = "Instalace backendu není ověřená; lokální backend zůstává vypnutý."
        return result

    result["available"] = True
    result["compatible"] = True
    result["state"] = "ready"
    return result


def require_compatible_backend():
    status = backend_status()
    if not status["compatible"]:
        raise RuntimeError(status["message"])
    return status
