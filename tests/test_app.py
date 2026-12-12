"""Tests for the Flask application's browser-facing routes and diagnostics."""
import contextlib
import io
import sys
import types
import unittest
from unittest.mock import Mock, patch

from flask import jsonify

# Keep app import isolated from the user's real persistent memory database.
memory_stub = types.ModuleType("core.memory")
memory_stub.memory_manager = Mock()
sys.modules.setdefault("core.memory", memory_stub)

# The search package is not needed by these route tests.
ddgs_stub = types.ModuleType("ddgs")


class _UnusedDDGS:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


ddgs_stub.DDGS = _UnusedDDGS
sys.modules.setdefault("ddgs", ddgs_stub)

import app as app_module


class AppRouteTests(unittest.TestCase):
    def setUp(self):
        self.register_patch = patch.object(app_module, "register_routes")
        self.init_dirs_patch = patch.object(app_module.Config, "init_dirs")
        self.register_patch.start()
        self.init_dirs_patch.start()
        self.app = app_module.create_app()
        self.client = self.app.test_client()

    def tearDown(self):
        self.init_dirs_patch.stop()
        self.register_patch.stop()

    def test_favicon_is_served_from_templates_directory(self):
        response = self.client.get("/favicon.ico", base_url="http://localhost:5000")

        self.assertEqual(response.status_code, 200)
        self.assertIn("image/vnd.microsoft.icon", response.content_type)
        self.assertTrue(response.data.startswith(b"\x00\x00\x01\x00"))

    def test_api_http_400_diagnostic_logs_reason_without_request_body(self):
        @self.app.route("/api/test-invalid", methods=["POST"])
        def invalid_request():
            return jsonify({"odpoved": "Testovací důvod"}), 400

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            response = self.client.post(
                "/api/test-invalid",
                json={"dotaz": "Tento soukromý text se nesmí logovat"},
                base_url="http://localhost:5000",
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn("[HTTP 400] POST /api/test-invalid: Testovací důvod", output.getvalue())
        self.assertNotIn("soukromý text", output.getvalue())


if __name__ == "__main__":
    unittest.main()
