"""Unit tests for bounded model context assembly."""
import sys
import types
import unittest
from unittest.mock import Mock

memory_stub = types.ModuleType("core.memory")
memory_stub.memory_manager = Mock()
sys.modules.setdefault("core.memory", memory_stub)

ddgs_stub = types.ModuleType("ddgs")
class _UnusedDDGS:
    def __enter__(self):
        return self
    def __exit__(self, *_args):
        return False
ddgs_stub.DDGS = _UnusedDDGS
sys.modules.setdefault("ddgs", ddgs_stub)

from routes.chat import _build_history_context


class ContextAssemblyTests(unittest.TestCase):
    def test_context_is_bounded_and_keeps_recent_messages_in_chronological_order(self):
        messages = [
            {"role": "user", "content": "STARŠÍ DOTAZ"},
            {"role": "assistant", "content": "STARŠÍ ODPOVĚĎ"},
            {"role": "user", "content": "NOVĚJŠÍ DOTAZ"},
            {"role": "assistant", "content": "NOVĚJŠÍ ODPOVĚĎ"},
        ]
        result = _build_history_context(messages, max_chars=1000, max_messages=2)
        self.assertIn("nejvýše posledních 2 zpráv", result)
        self.assertNotIn("STARŠÍ DOTAZ", result)
        self.assertLess(result.index("NOVĚJŠÍ DOTAZ"), result.index("NOVĚJŠÍ ODPOVĚĎ"))

    def test_zero_character_budget_returns_no_history(self):
        self.assertEqual(
            _build_history_context([{"role": "user", "content": "dotaz"}], max_chars=0),
            ""
        )

    def test_tiny_character_budget_is_never_exceeded(self):
        result = _build_history_context(
            [{"role": "user", "content": "Důležitý text"}], max_chars=8
        )
        self.assertLessEqual(len(result), 8)

    def test_context_respects_character_budget(self):
        messages = [
            {"role": "user", "content": "A" * 100},
            {"role": "assistant", "content": "B" * 100},
        ]
        result = _build_history_context(messages, max_chars=200, max_messages=10)
        self.assertLessEqual(len(result), 200)
        self.assertIn('B', result)


if __name__ == "__main__":
    unittest.main()
