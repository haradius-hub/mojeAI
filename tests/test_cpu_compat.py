"""Tests for CPU feature detection and safe llama backend manifests."""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from config import Config
from core import cpu_compat


class CpuCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data_patch = patch.object(Config, "DATA_DIR", self.temp.name)
        self.data_patch.start()

    def tearDown(self):
        self.data_patch.stop()
        self.temp.cleanup()

    def _manifest(self, **overrides):
        data = {
            "schema_version": 1, "architecture": "x86_64",
            "profile": "portable CPU", "required_features": [],
            "safe_cpu_build": True, "avx512_enabled": False,
        }
        data.update(overrides)
        with open(os.path.join(self.temp.name, "llama_backend.json"), "w", encoding="utf-8") as handle:
            json.dump(data, handle)

    @patch("core.cpu_compat.detect_cpu")
    def test_portable_baseline_is_compatible_without_avx512(self, detect):
        detect.return_value = {"architecture": "x86_64", "processor": "Test CPU",
                               "flags": ["sse2"], "avx": False, "avx2": False,
                               "fma": False, "f16c": False, "avx512": False}
        self._manifest()
        status = cpu_compat.backend_status()
        self.assertTrue(status["compatible"])
        self.assertEqual(status["state"], "ready")

    @patch("core.cpu_compat.detect_cpu")
    def test_avx2_build_is_rejected_when_cpu_lacks_required_flags(self, detect):
        detect.return_value = {"architecture": "x86_64", "processor": "Old CPU",
                               "flags": ["sse2"], "avx": False, "avx2": False,
                               "fma": False, "f16c": False, "avx512": False}
        self._manifest(profile="AVX2", required_features=["avx2", "fma", "f16c"])
        status = cpu_compat.backend_status()
        self.assertFalse(status["compatible"])
        self.assertEqual(status["state"], "incompatible_cpu")

    @patch("core.cpu_compat.detect_cpu")
    def test_runtime_verified_existing_install_is_accepted(self, detect):
        detect.return_value = {"architecture": "x86_64", "processor": "Ryzen",
                               "flags": ["avx", "avx2", "fma", "f16c", "xsave", "osxsave"],
                               "avx": True, "avx2": True, "fma": True, "f16c": True, "avx512": False}
        self._manifest(
            safe_cpu_build=False, verification_method="runtime_probe",
            required_features=["avx", "avx2", "fma", "f16c"],
            runtime_probe={"success": True, "reported_features": ["AVX", "AVX2", "FMA", "F16C"]},
        )
        status = cpu_compat.backend_status()
        self.assertTrue(status["compatible"])
        self.assertEqual(status["state"], "ready")
        self.assertIn("statický audit", status["message"])

    def test_manifest_that_does_not_confirm_avx512_disabled_is_rejected(self):
        self._manifest(avx512_enabled=True)
        status = cpu_compat.backend_status()
        self.assertFalse(status["compatible"])
        self.assertEqual(status["state"], "unsafe_build")

    def test_runtime_probe_must_be_successful(self):
        self._manifest(
            safe_cpu_build=False, verification_method="runtime_probe",
            runtime_probe={"success": False}, avx512_enabled=False,
        )
        status = cpu_compat.backend_status()
        self.assertFalse(status["compatible"])
        self.assertEqual(status["state"], "unverified_build")

    def test_missing_manifest_disables_only_local_backend(self):
        status = cpu_compat.backend_status()
        self.assertFalse(status["compatible"])
        self.assertEqual(status["state"], "not_configured")


if __name__ == "__main__":
    unittest.main()
