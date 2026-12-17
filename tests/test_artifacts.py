"""Tests for locally generated assistant artifacts."""
import os
import tempfile
import unittest
from flask import Flask
from config import Config
from routes.artifacts import artifacts_bp


class ArtifactRouteTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_data_dir = Config.DATA_DIR
        Config.DATA_DIR = self.temp_dir.name
        self.app = Flask(__name__)
        self.app.register_blueprint(artifacts_bp)
        self.client = self.app.test_client()

    def tearDown(self):
        Config.DATA_DIR = self.original_data_dir
        self.temp_dir.cleanup()

    def test_markdown_artifact_is_created_and_downloaded(self):
        response = self.client.post("/api/artifacts", json={
            "content": "# Přehled\n\nHotový výstup.",
            "format": "md",
            "filename": "projektovy-prehled"
        })
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["filename"], "projektovy-prehled.md")
        download = self.client.get(data["download_url"] + "?name=" + data["filename"])
        self.assertEqual(download.status_code, 200)
        self.assertIn(b"Hotov", download.data)
        self.assertIn("projektovy-prehled.md", download.headers.get("Content-Disposition", ""))

    def test_plain_text_export_as_html_is_a_complete_document(self):
        response = self.client.post("/api/artifacts", json={
            "content": "Ahoj <světe>",
            "format": "html"
        })
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        path = os.path.join(Config.DATA_DIR, "artifacts", data["artifact_id"] + ".html")
        with open(path, encoding="utf-8") as file:
            html = file.read()
        self.assertIn("<!doctype html>", html.lower())
        self.assertIn("&lt;světe&gt;", html)

    def test_office_and_pdf_formats_create_real_container_files(self):
        import zipfile
        expected = {
            "docx": ".docx", "odt": ".odt", "ods": ".ods",
            "odp": ".odp", "xlsx": ".xlsx", "pptx": ".pptx",
        }
        for fmt, extension in expected.items():
            with self.subTest(format=fmt):
                response = self.client.post("/api/artifacts", json={
                    "content": "# Test\n\nŘešení",
                    "format": fmt
                })
                self.assertEqual(response.status_code, 200, response.get_json())
                artifact_id = response.get_json()["artifact_id"]
                path = os.path.join(Config.DATA_DIR, "artifacts", artifact_id + extension)
                self.assertTrue(zipfile.is_zipfile(path))
        pdf = self.client.post("/api/artifacts", json={
            "content": "# Test\n\nŘešení",
            "format": "pdf"
        })
        self.assertEqual(pdf.status_code, 200, pdf.get_json())
        pdf_id = pdf.get_json()["artifact_id"]
        with open(os.path.join(Config.DATA_DIR, "artifacts", pdf_id + ".pdf"), "rb") as file:
            self.assertTrue(file.read(5).startswith(b"%PDF-"))

    def test_rtf_export_contains_unicode_text_and_paragraphs(self):
        response = self.client.post("/api/artifacts", json={
            "content": "První řádek\nDruhý řádek – řešení",
            "format": "rtf"
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        artifact_id = response.get_json()["artifact_id"]
        path = os.path.join(Config.DATA_DIR, "artifacts", artifact_id + ".rtf")
        with open(path, encoding="ascii") as file:
            rtf = file.read()
        self.assertTrue(rtf.startswith(r"{\rtf1"))
        self.assertIn(r"\u345?", rtf)


    def test_html_export_unwraps_code_fence_with_filename_metadata(self):
        fence = chr(96) * 3
        html_source = "<!doctype html><html><body>Hotová stránka</body></html>"
        content = fence + "html filename=stranka.html\n" + html_source + "\n" + fence
        response = self.client.post("/api/artifacts", json={
            "content": content,
            "format": "html",
            "filename": "stranka"
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        artifact_id = response.get_json()["artifact_id"]
        path = os.path.join(Config.DATA_DIR, "artifacts", artifact_id + ".html")
        with open(path, encoding="utf-8") as file:
            self.assertEqual(file.read(), html_source)


    def test_invalid_format_is_rejected(self):
        response = self.client.post("/api/artifacts", json={
            "content": "test",
            "format": "exe"
        })
        self.assertEqual(response.status_code, 400)

    def test_empty_content_is_rejected(self):
        response = self.client.post("/api/artifacts", json={
            "content": " ",
            "format": "txt"
        })
        self.assertEqual(response.status_code, 400)

    def test_download_rejects_invalid_identifier(self):
        response = self.client.get("/api/artifacts/../../config")
        self.assertIn(response.status_code, (400, 404))


if __name__ == "__main__":
    unittest.main()
