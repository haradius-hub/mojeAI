"""Tests for provider API error handling and request limits."""
import sys
import types
import unittest
from unittest.mock import Mock, patch

from core.providers import Providers


class GeminiProviderTests(unittest.TestCase):
    def test_gemini_request_has_a_120_second_timeout(self):
        interaction = types.SimpleNamespace(output_text="Testovací odpověď")
        create = Mock(return_value=interaction)
        client = types.SimpleNamespace(
            interactions=types.SimpleNamespace(create=create)
        )
        genai = types.SimpleNamespace(Client=Mock(return_value=client))
        google = types.ModuleType("google")
        google.genai = genai

        with patch.object(Providers, "nacti_klic", return_value="test-api-key"), \
             patch.dict(sys.modules, {"google": google}):
            answer = Providers.odpoved_gemini("Testovací dotaz")

        self.assertEqual(answer, "Testovací odpověď")
        genai.Client.assert_called_once_with(api_key="test-api-key")
        create.assert_called_once_with(
            model="gemini-3.8-flash",
            input="Testovací dotaz",
            store=False,
            timeout=120,
        )

    def test_gemini_timeout_returns_clear_error(self):
        genai = types.SimpleNamespace(
            Client=Mock(side_effect=TimeoutError("request timeout"))
        )
        google = types.ModuleType("google")
        google.genai = genai

        with patch.object(Providers, "nacti_klic", return_value="test-api-key"), \
             patch.dict(sys.modules, {"google": google}):
            answer = Providers.odpoved_gemini("Testovací dotaz")

        self.assertIn("120 sekund", answer)
        self.assertIn("timeout", answer.lower())


class LocalModelDiscoveryTests(unittest.TestCase):
    def test_auxiliary_embedding_models_are_not_listed_as_chat_models(self):
        import os
        import tempfile

        from config import Config

        with tempfile.TemporaryDirectory() as root:
            model_root = os.path.join(root, 'modely')
            auxiliary_root = os.path.join(model_root, 'auxiliary')
            embeddings_root = os.path.join(auxiliary_root, 'embeddings')
            chat_root = os.path.join(model_root, 'chat')
            os.makedirs(embeddings_root)
            os.makedirs(chat_root)
            chat_model = os.path.join(chat_root, 'chat-model.gguf')
            embedding_model = os.path.join(embeddings_root, 'nomic.gguf')
            with open(chat_model, 'wb') as stream:
                stream.write(b'chat')
            with open(embedding_model, 'wb') as stream:
                stream.write(b'embedding')

            with patch.object(Config, 'MODELY_DIR', model_root), \
                 patch.object(Config, 'AUXILIARY_MODELS_DIR', auxiliary_root), \
                 patch.object(Providers, 'nacti_klic', return_value=None), \
                 patch('core.providers.requests.get', side_effect=Exception('Ollama not running')):
                models = Providers.dostupne_modely()

            local_paths = {
                item['info']['cesta']
                for item in models
                if item.get('typ') == 'lokalni'
            }
            self.assertIn(chat_model, local_paths)
            self.assertNotIn(embedding_model, local_paths)

if __name__ == "__main__":
    unittest.main()
