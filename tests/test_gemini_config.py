import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import services.gemini_service as gemini_service


class TestGeminiModelConfig(unittest.TestCase):
    def test_rejects_known_placeholder_values(self):
        for placeholder in (
            "your_supported_gemini_model",
            " YOUR_SUPPORTED_GEMINI_MODEL ",
            "your_gemini_model",
            "<supported-model>",
            "placeholder",
            "changeme",
        ):
            with patch.dict(os.environ, {"GEMINI_MODEL": placeholder}):
                with self.assertRaises(ValueError) as ctx:
                    gemini_service.get_gemini_model()
                self.assertIn("placeholder", str(ctx.exception).lower())

            with self.assertRaises(ValueError):
                gemini_service.get_gemini_model(model=placeholder)

    def test_preserves_env_override_and_whitespace_fallback(self):
        self.assertEqual(gemini_service.DEFAULT_GEMINI_MODEL, "gemini-3.5-flash-lite")

        clean_env = {k: v for k, v in os.environ.items() if k != "GEMINI_MODEL"}
        with patch.dict(os.environ, clean_env, clear=True):
            self.assertEqual(gemini_service.get_gemini_model(), "gemini-3.5-flash-lite")

        with patch.dict(os.environ, {"GEMINI_MODEL": "   "}):
            self.assertEqual(gemini_service.get_gemini_model(), "gemini-3.5-flash-lite")

        with patch.dict(os.environ, {"GEMINI_MODEL": " gemini-valid-test "}):
            self.assertEqual(gemini_service.get_gemini_model(), "gemini-valid-test")


if __name__ == "__main__":
    unittest.main(verbosity=2)
