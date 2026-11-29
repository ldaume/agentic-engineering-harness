import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from contrast import check_pairs, ratio, resolve  # noqa: E402

TOKENS = {
    "color": {
        "gray": {
            "900": {"$type": "color", "$value": "#111111"},
            "500": {"$type": "color", "$value": "#949494"},
            "0": {"$type": "color", "$value": {"colorSpace": "srgb", "components": [1, 1, 1]}},
            "600": {"$type": "color", "$value": "#6b6b6b"},
        },
        "text": {"default": {"$value": "{color.gray.900}"}, "muted": {"$value": "{color.gray.500}"}},
        "surface": {"default": {"$value": "{color.gray.0}"}},
    }
}


class Contrast(unittest.TestCase):
    def test_given_black_on_white_when_measured_then_ratio_is_21(self):
        self.assertAlmostEqual(ratio("#000000", "#ffffff"), 21.0, places=2)

    def test_given_known_gray_when_measured_then_matches_wcag_example(self):
        # #767676 on white is the commonly cited lightest gray that passes 4.5:1.
        self.assertGreaterEqual(ratio("#767676", "#ffffff"), 4.5)
        self.assertLess(ratio("#777777", "#ffffff"), 4.5)

    def test_given_dtcg_alias_and_srgb_object_when_resolved_then_hex(self):
        self.assertEqual(resolve(TOKENS, "color.text.default"), "#111111")
        self.assertEqual(resolve(TOKENS, "color.surface.default"), "#ffffff")

    def test_given_pairs_when_checked_then_text_threshold_applies_by_use(self):
        pairs = [
            {"fg": "color.text.default", "bg": "color.surface.default", "use": "text"},
            {"fg": "color.text.muted", "bg": "color.surface.default", "use": "text"},
            {"fg": "color.text.muted", "bg": "color.surface.default", "use": "ui"},
        ]
        results = check_pairs(TOKENS, pairs)
        self.assertEqual([r["pass"] for r in results], [True, False, True])

    def test_given_a_text_color_used_at_85_percent_opacity_when_checked_then_it_is_composited_first(self):
        # Given #6b6b6b, which passes 4.5:1 on white, used as text at 85 % opacity
        solid = {"fg": "color.gray.600", "bg": "color.surface.default", "use": "text"}
        faded = {**solid, "alpha": 0.85}
        # When both pairs are checked
        results = check_pairs(TOKENS, [solid, faded])
        # Then the solid color passes and the faded one, blended over its background, fails
        self.assertEqual([r["pass"] for r in results], [True, False])

    def test_given_oklch_tokens_when_resolved_then_they_convert_to_srgb_hex(self):
        # Given OKLCH tokens, as a DTCG object and as a CSS string
        tokens = {"w": {"$value": {"colorSpace": "oklch", "components": [1, 0, 0]}},
                  "red": {"$value": "oklch(0.6279 0.2577 29.23)"},
                  "k": {"$value": "oklch(0% 0 0)"}}
        # When resolved, Then they are the sRGB colors they name
        self.assertEqual(resolve(tokens, "w"), "#ffffff")
        self.assertEqual(resolve(tokens, "red"), "#ff0000")
        self.assertEqual(resolve(tokens, "k"), "#000000")

    def test_given_alias_cycle_when_resolved_then_value_error(self):
        tokens = {"a": {"$value": "{b}"}, "b": {"$value": "{a}"}}
        with self.assertRaises(ValueError):
            resolve(tokens, "a")


if __name__ == "__main__":
    unittest.main()
