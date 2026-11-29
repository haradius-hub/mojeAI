"""Tests for auxiliary embedding model discovery and legacy model migration."""
import os
import tempfile
import unittest
from unittest.mock import patch

from config import Config


class EmbeddingModelConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        root = self.temp_dir.name
        self.paths = {
            "BASE_DIR": root,
            "PAMET_DIR": os.path.join(root, "pamet"),
            "API_KLICE_DIR": os.path.join(root, "api_klic"),
            "DATA_DIR": os.path.join(root, "data"),
            "MODELY_DIR": os.path.join(root, "modely"),
            "AUXILIARY_MODELS_DIR": os.path.join(root, "modely", "auxiliary"),
            "EMBEDDINGS_DIR": os.path.join(root, "modely", "auxiliary", "embeddings"),
            "CONFIG_FILE": os.path.join(root, "config.json"),
        }
        self.patches = [patch.object(Config, key, value) for key, value in self.paths.items()]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.temp_dir.cleanup()

    def test_embedding_models_are_discovered_only_in_auxiliary_folder(self):
        Config.init_dirs()
        embedding_path = os.path.join(Config.EMBEDDINGS_DIR, "nomic-test.gguf")
        chat_path = os.path.join(Config.MODELY_DIR, "chat-model.gguf")
        mmproj_path = os.path.join(Config.EMBEDDINGS_DIR, "mmproj-test.gguf")
        for path in (embedding_path, chat_path, mmproj_path):
            with open(path, "wb") as model_file:
                model_file.write(b"test")

        models = Config.dostupne_embedding_modely()
        self.assertEqual([model["id"] for model in models], ["nomic-test.gguf"])
        self.assertEqual(models[0]["cesta"], embedding_path)

    def test_legacy_nomic_model_is_moved_to_auxiliary_folder(self):
        os.makedirs(Config.MODELY_DIR, exist_ok=True)
        legacy_path = os.path.join(Config.MODELY_DIR, "nomic-embed-text-v1.5.Q8_0.gguf")
        with open(legacy_path, "wb") as model_file:
            model_file.write(b"legacy-model")

        Config.init_dirs()

        new_path = os.path.join(Config.EMBEDDINGS_DIR, os.path.basename(legacy_path))
        self.assertTrue(os.path.isfile(new_path))
        self.assertFalse(os.path.exists(legacy_path))
        self.assertEqual(Config.dostupne_embedding_modely()[0]["cesta"], new_path)


if __name__ == "__main__":
    unittest.main()
