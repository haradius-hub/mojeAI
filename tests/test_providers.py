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


if __name__ == "__main__":
    unittest.main()
