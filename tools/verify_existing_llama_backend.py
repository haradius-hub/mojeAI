"""Safely probe an already-installed llama-cpp-python without reinstalling it.

The probe runs in a child process so an illegal-instruction crash cannot take
down the main application. It records runtime-reported build features, not a
full static audit of every instruction in the native DLL.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.cpu_compat import detect_cpu  # noqa: E402

MARKER = "MOJEAI_LLAMA_PROBE="

PROBE_CODE = r"""
import json
import llama_cpp
from llama_cpp import llama_cpp as lib
info = lib.llama_print_system_info()
if isinstance(info, bytes):
    info = info.decode("utf-8", errors="replace")
print("MOJEAI_LLAMA_PROBE=" + json.dumps({
    "version": getattr(llama_cpp, "__version__", "unknown"),
    "module": getattr(llama_cpp, "__file__", ""),
    "system_info": str(info)
}))
"""


def main():
    cpu = detect_cpu()
    if not cpu["flags"]:
        print("[CHYBA] Nelze spolehlivě zjistit instrukce procesoru. Backend neověřuji.")
        return 2
    if cpu["architecture"] != "x86_64":
        print("[INFO] Tento ověřovací postup je zatím určen pouze pro x86_64.")
        return 2

    print(f"[INFO] Procesor: {cpu['processor']}")
    print("[INFO] Spouštím izolovanou kontrolu stávající llama-cpp-python...")
    try:
        completed = subprocess.run(
            [sys.executable, "-c", PROBE_CODE],
            cwd=str(ROOT), capture_output=True, text=True, timeout=30,
        )
    except subprocess.TimeoutExpired:
        print("[CHYBA] Kontrola backendu překročila časový limit 30 sekund.")
        return 3

    if completed.returncode != 0:
        print(f"[CHYBA] Nativní backend kontrolou neprošel (exit code {completed.returncode}).")
        if completed.stderr:
            print(completed.stderr[-3000:])
        print("[INFO] Stávající knihovna nebyla přeinstalována ani změněna.")
        return 3

    probe_line = next((line for line in completed.stdout.splitlines() if line.startswith(MARKER)), None)
    if not probe_line:
        print("[CHYBA] Knihovna neposkytla očekávané diagnostické údaje.")
        print(completed.stdout[-3000:])
        return 3

    probe = json.loads(probe_line[len(MARKER):])
    system_info = probe.get("system_info", "")
    reported = {key.upper(): int(value) for key, value in re.findall(r"([A-Z][A-Z0-9_]*)\s*=\s*([01])", system_info)}
    cpu_flags = set(cpu["flags"])

    if reported.get("AVX512", 0) or any(key.startswith("AVX512") and value for key, value in reported.items()):
        print("[CHYBA] Knihovna hlásí AVX-512. Na tomto procesoru ji nelze bezpečně povolit.")
        return 4

    required = []
    for feature, cpu_name in (("AVX", "avx"), ("AVX2", "avx2"), ("FMA", "fma"), ("F16C", "f16c")):
        if reported.get(feature, 0):
            if cpu_name not in cpu_flags:
                print(f"[CHYBA] Backend hlásí {feature}, ale procesor tuto instrukci nemá.")
                return 4
            required.append(cpu_name)

    if not any(reported.get(feature, 0) for feature in ("AVX", "AVX2", "FMA", "F16C")):
        print("[CHYBA] Výpis backendu neobsahuje ověřitelné údaje o CPU instrukcích.")
        return 4

    manifest = {
        "schema_version": 1,
        "verification_method": "runtime_probe",
        "architecture": cpu["architecture"],
        "processor": cpu["processor"],
        "profile": "runtime-verified " + ("AVX2" if reported.get("AVX2") else "CPU"),
        "required_features": required,
        "safe_cpu_build": False,
        "avx512_enabled": False,
        "runtime_probe": {
            "success": True,
            "python_package_version": probe.get("version"),
            "module_path": probe.get("module"),
            "system_info": system_info,
            "reported_features": sorted(key for key, value in reported.items() if value),
        },
    }

    data_dir = ROOT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    target = data_dir / "llama_backend.json"
    temp = target.with_suffix(".json.tmp")
    temp.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, target)

    print(f"[OK] {probe.get('version')} prošel izolovanou runtime kontrolou.")
    print(f"[INFO] Instrukce hlášené backendem: {', '.join(manifest['runtime_probe']['reported_features'])}")
    print("[OK] AVX-512 knihovna nehlásí. Stávající instalace nebyla přeinstalována.")
    print("[UPOZORNENI] Jde o runtime kontrolu, nikoli statický audit celé DLL.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
