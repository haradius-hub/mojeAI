"""Safe CPU feature detection and llama.cpp backend compatibility checks.

The native llama.cpp DLL is never imported until its installation manifest has
been checked against the current CPU.
"""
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
        "architecture": architecture,
        "processor": processor,
        "flags": flags,
        "avx": "avx" in flags,
        "avx2": "avx2" in flags,
        "fma": "fma" in flags,
        "f16c": "f16c" in flags,
        "avx512": any(flag.startswith("avx512") for flag in flags),
    }


def _manifest_path():
    return os.path.join(Config.DATA_DIR, "llama_backend.json")


def backend_status():
    cpu = detect_cpu()
    result = {
        "available": False,
        "compatible": False,
        "state": "not_configured",
        "cpu": cpu,
        "build": None,
        "message": "",
    }
    try:
        with open(_manifest_path(), "r", encoding="utf-8") as handle:
            manifest = json.load(handle)
    except FileNotFoundError:
        result["message"] = (
            "Lokální CPU backend nemá ověřený instalační záznam. "
            "Spusť setup_portable.bat nebo repair_llama_backend.bat. "
            "Pokud chybí kompilátor, nainstaluj C/C++ Build Tools (Windows: MSVC) a spusť opravu z vývojářského příkazového řádku. "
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
        result["message"] = (
            "Instalace backendu nemá potvrzené vypnutí AVX-512. "
            "Lokální backend je z bezpečnostních důvodů zablokován; přeinstaluj jej."
        )
        return result

    installed_arch = _normalise_arch(manifest.get("architecture"))
    if installed_arch not in ("unknown", cpu["architecture"]):
        result["state"] = "architecture_mismatch"
        result["message"] = "Backend byl sestaven pro jinou architekturu procesoru."
        return result

    required = {str(item).lower() for item in manifest.get("required_features", [])}
    missing = sorted(required.difference(cpu["flags"]))
    if missing:
        result["state"] = "incompatible_cpu"
        result["message"] = (
            "Tento CPU backend vyžaduje instrukce, které procesor nepodporuje: "
            + ", ".join(missing)
            + ". Lokální backend je vypnutý; cloudové modely mohou dál fungovat."
        )
        return result

    if manifest.get("safe_cpu_build") is not True:
        result["state"] = "unverified_build"
        result["message"] = (
            "Instalace backendu není označena jako bezpečné CPU sestavení. "
            "Lokální backend zůstává vypnutý do bezpečné reinstalace."
        )
        return result

    result["available"] = True
    result["compatible"] = True
    result["state"] = "ready"
    profile = manifest.get("profile", "CPU")
    result["message"] = f"Lokální CPU backend je kompatibilní ({profile}); AVX-512 je vypnuté."
    return result


def require_compatible_backend():
    status = backend_status()
    if not status["compatible"]:
        raise RuntimeError(status["message"])
    return status
