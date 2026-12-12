"""Install a CPU-safe llama-cpp-python build selected for this machine.

AVX-512 is always disabled. If AVX2/FMA/F16C and a compiler are available,
build an AVX2-specific package. Otherwise prefer the upstream basic CPU wheel.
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
CPU_INDEX = "https://abetlen.github.io/llama-cpp-python/whl/cpu"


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
        "--force-reinstall", "--no-cache-dir", "llama-cpp-python",
        "--extra-index-url", CPU_INDEX,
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

    avx2_profile = arch == "x86_64" and {"avx2", "fma", "f16c"}.issubset(flags)
    compiler = has_compiler()
    profile = "portable CPU baseline"
    required = []
    installed = False

    # Compile an optimized AVX2 build only when the CPU and compiler both qualify.
    # GGML_NATIVE stays OFF and AVX-512 is explicitly OFF: host compiler defaults
    # must never leak AVX-512 into the resulting binary.
    if avx2_profile and compiler:
        args = (
            "-DGGML_NATIVE=OFF -DGGML_AVX=ON -DGGML_AVX2=ON "
            "-DGGML_FMA=ON -DGGML_F16C=ON -DGGML_AVX512=OFF"
        )
        installed = pip_install(["--no-binary=llama-cpp-python"], args)
        if installed:
            profile = "AVX2 (AVX-512 disabled)"
            required = ["avx2", "fma", "f16c"]

    # Otherwise use the upstream basic CPU wheel. It is built for a portable
    # baseline rather than the build host's native instruction set.
    if not installed:
        installed = pip_install(["--only-binary=llama-cpp-python"])
        if installed:
            profile = "portable CPU wheel"
            required = []

    # If no suitable wheel exists but a compiler is present, build a conservative
    # x86 baseline with all optional AVX extensions explicitly disabled.
    if not installed and compiler and arch == "x86_64":
        args = (
            "-DGGML_NATIVE=OFF -DGGML_AVX=OFF -DGGML_AVX2=OFF "
            "-DGGML_FMA=OFF -DGGML_F16C=OFF -DGGML_AVX512=OFF"
        )
        installed = pip_install(["--no-binary=llama-cpp-python"], args)
        if installed:
            profile = "generic x86 CPU (AVX extensions disabled)"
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
