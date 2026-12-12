"""Build a CPU-safe llama-cpp-python package selected for this machine.

AVX-512 is always disabled. Only source builds with explicit ISA settings are
accepted. If no compiler is available, leave the local backend disabled rather
than install an unverified binary wheel.
"""
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

try:
    import cpuinfo
except Exception as exc:
    print(f"[CHYBA] Nelze zjistit instrukční sady CPU: {exc}")
    raise SystemExit(2)

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
MANIFEST = DATA_DIR / "llama_backend.json"
def cpu_details():
    info = cpuinfo.get_cpu_info() or {}
    flags = sorted({str(flag).lower() for flag in info.get("flags", [])})
    arch = (info.get("arch") or platform.machine() or "unknown").lower()
    if arch in ("amd64", "x64"):
        arch = "x86_64"
    elif arch == "arm64":
        arch = "aarch64"
    return info.get("brand_raw") or platform.processor() or arch, arch, flags


def has_compiler():
    if os.name == "nt":
        return bool(shutil.which("cl"))
    return bool(shutil.which("cc") or shutil.which("gcc") or shutil.which("clang"))


def pip_install(extra_args, cmake_args=None):
    env = os.environ.copy()
    if cmake_args is not None:
        env["CMAKE_ARGS"] = cmake_args
    else:
        env.pop("CMAKE_ARGS", None)
    command = [
        sys.executable, "-m", "pip", "install", "--upgrade",
        "--force-reinstall", "--no-cache-dir", "--no-binary=llama-cpp-python",
        "llama-cpp-python",
    ] + extra_args
    print("[INFO] Spouštím instalaci llama-cpp-python...")
    return subprocess.run(command, cwd=str(ROOT), env=env).returncode == 0


def main():
    processor, arch, flags = cpu_details()
    print(f"[INFO] Procesor: {processor}")
    print(f"[INFO] Architektura: {arch}")
    print("[INFO] Detekované instrukce: " + (", ".join(flags) if flags else "neznámé"))

    if arch not in ("x86_64", "aarch64"):
        print("[VAROVANI] Pro tuto architekturu není automatická instalace lokálního backendu nastavena.")
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        MANIFEST.unlink(missing_ok=True)
        return 0

    avx2_profile = arch == "x86_64" and {"avx", "xsave", "osxsave", "avx2", "fma", "f16c"}.issubset(flags)
    compiler = has_compiler()
    profile = "portable CPU baseline"
    required = []
    installed = False

    # Never trust a prebuilt CPU wheel unless its exact compiler flags are
    # attested. Build locally with GGML_NATIVE=OFF and AVX-512 explicitly OFF.
    # This prevents compiler-host features from leaking into the binary.
    if not compiler:
        print("[VAROVANI] Nebyl nalezen C/C++ kompilator (Windows: MSVC cl.exe).")
        print("[INFO] Z bezpecnostnich duvodu neinstaluji neoverenou binarku.")
        print("[INFO] Cloudove modely zustavaji dostupne. Pro lokalni backend nainstaluj C++ Build Tools a spust repair_llama_backend.bat.")
        MANIFEST.unlink(missing_ok=True)
        return 0

    if avx2_profile:
        args = (
            "-DGGML_NATIVE=OFF -DGGML_AVX=ON -DGGML_AVX2=ON "
            "-DGGML_FMA=ON -DGGML_F16C=ON -DGGML_AVX512=OFF"
        )
        installed = pip_install([], args)
        if installed:
            profile = "AVX2 (AVX-512 disabled)"
            required = ["avx", "xsave", "osxsave", "avx2", "fma", "f16c"]

    # Older CPUs get a conservative x86 baseline. AVX, AVX2, FMA, F16C and
    # AVX-512 are explicitly disabled; SSE2 remains the x86-64 ABI baseline.
    if not installed and arch == "x86_64":
        args = (
            "-DGGML_NATIVE=OFF -DGGML_AVX=OFF -DGGML_AVX2=OFF "
            "-DGGML_FMA=OFF -DGGML_F16C=OFF -DGGML_AVX512=OFF"
        )
        installed = pip_install([], args)
        if installed:
            profile = "generic x86 CPU (AVX extensions disabled)"
            required = []

    if not installed and arch == "aarch64":
        args = "-DGGML_NATIVE=OFF"
        installed = pip_install([], args)
        if installed:
            profile = "portable ARM64 CPU"
            required = []

    if not installed:
        print("[VAROVANI] Bezpečný llama-cpp-python backend se nepodařilo nainstalovat.")
        print("[INFO] Cloudové modely zůstávají dostupné; lokální GGUF a sémantická paměť nebudou aktivní.")
        MANIFEST.unlink(missing_ok=True)
        return 0

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": 1,
        "architecture": arch,
        "processor": processor,
        "detected_features": flags,
        "profile": profile,
        "required_features": required,
        "safe_cpu_build": True,
        "avx512_enabled": False,
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[OK] Instalováno: {profile}. AVX-512 je zakázané.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
