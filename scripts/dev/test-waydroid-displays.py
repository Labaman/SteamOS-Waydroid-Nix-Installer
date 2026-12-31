from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "waydroid-settings"))
import displays


class DisplayTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name, modes, enabled in [
            ("card0-eDP-1", ["1920x1200", "1280x800"], "enabled"),
            ("card1-DP-1", ["1920x1080", "1920x1080", "1280x800"], "enabled"),
        ]:
            folder = self.root / name
            folder.mkdir()
            (folder / "status").write_text("connected\n")
            (folder / "enabled").write_text(enabled)
            (folder / "modes").write_text("\n".join(modes))
        self.enterContext(patch.object(displays, "kms_modes", lambda output: (
            {"preferred": "1920x1200", "current": "1920x1200"} if "eDP" in output.name
            else {"preferred": "1920x1080", "current": "1280x800"}
        )))

    def test_external_active_mode_and_native_labels(self):
        screens = displays.displays(self.root)
        self.assertEqual(displays.automatic(screens), "1280x800")
        self.assertEqual(displays.choices(screens), {
            "1920x1200": ["eDP-1"], "1920x1080": ["DP-1"], "1280x800": [],
        })

    def test_disabled_then_unplugged(self):
        output = self.root / "card1-DP-1"
        (output / "enabled").write_text("disabled")
        screens = displays.displays(self.root)
        self.assertEqual(displays.automatic(screens), "1920x1200")
        self.assertIn("1920x1080", displays.choices(screens))
        (output / "status").write_text("disconnected")
        self.assertNotIn("1920x1080", displays.choices(displays.displays(self.root)))

    def test_no_kms_or_no_active_display(self):
        with patch.object(displays, "kms_modes", return_value={}):
            self.assertEqual(displays.automatic(displays.displays(self.root)), "1920x1080")
        self.assertEqual(displays.automatic([]), "1280x800")

    def test_config(self):
        config = self.root / "resolution"
        with patch.object(displays, "CAGE_FILE", config):
            self.assertEqual(displays.saved_resolution(), "1280x800")
            for text, value in [("auto", "auto"), ("1440 × 900", "1440x900"),
                                ("8000x6000", None), ("1280x800; exit", None)]:
                config.write_text(text + "\n")
                self.assertEqual(displays.saved_resolution(), value)


if __name__ == "__main__":
    unittest.main()
