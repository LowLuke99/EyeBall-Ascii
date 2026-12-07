"""Stdlib-only tests. Run: python3 -m unittest discover -s tests"""
import os
import tempfile
import unittest

from eyeball_ascii import settings as settings_mod
from eyeball_ascii.canvas import Canvas
from eyeball_ascii.color import Palette, detect_truecolor, rgb_to_256
from eyeball_ascii.eye import EyeState
from eyeball_ascii.inputs import Key, Mouse, parse
from eyeball_ascii.settings import OPTIONS, Settings
from eyeball_ascii.snapshot import render_frame, to_ansi, to_svg
from eyeball_ascii.tracking import AxisFit, Calibrator


class InputParsingTest(unittest.TestCase):
    def test_arrow_and_plain_keys(self):
        events, rest = parse(b"\x1b[Aq\r")
        self.assertEqual(events, [Key("up"), Key("q"), Key("enter")])
        self.assertEqual(rest, b"")

    def test_sgr_mouse_move_is_zero_based(self):
        events, _ = parse(b"\x1b[<35;30;10M")
        self.assertEqual(events, [Mouse(29, 9, "move", 3)])

    def test_sgr_scroll_and_press(self):
        events, _ = parse(b"\x1b[<64;5;5M\x1b[<0;1;1M")
        self.assertEqual([e.kind for e in events], ["scroll-up", "press"])

    def test_incomplete_sequence_is_kept_for_next_read(self):
        events, rest = parse(b"x\x1b[<35;3")
        self.assertEqual(events, [Key("x")])
        self.assertEqual(rest, b"\x1b[<35;3")


class ColorTest(unittest.TestCase):
    def test_256_extremes(self):
        self.assertEqual(rgb_to_256(0, 0, 0), 16)
        self.assertEqual(rgb_to_256(255, 255, 255), 231)

    def test_truecolor_detection(self):
        self.assertTrue(detect_truecolor({"COLORTERM": "truecolor"}))
        self.assertFalse(detect_truecolor({"TERM_PROGRAM": "Apple_Terminal"}))

    def test_palette_styles(self):
        self.assertIn("38;2;252;0;0", Palette(True).style((255, 0, 0)))  # 6-bit quantized
        self.assertIn("38;5;196", Palette(False).style((255, 0, 0)))


class SettingsTest(unittest.TestCase):
    def test_cycle_wraps_and_returns_new_object(self):
        s = Settings()
        last = s
        for _ in OPTIONS["style"]:
            last = last.cycle("style")
        self.assertEqual(last.style, s.style)
        self.assertIsNot(last, s)

    def test_invalid_value_rejected(self):
        with self.assertRaises(ValueError):
            Settings().with_value("iris", "Rainbow")

    def test_save_load_roundtrip_and_bad_values_fall_back(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "s.json")
            self.assertTrue(settings_mod.save(Settings(iris="Ice"), path))
            self.assertEqual(settings_mod.load(path).iris, "Ice")
            with open(path, "w") as fh:
                fh.write('{"iris": "Nope", "style": "Mono ASCII"}')
            loaded = settings_mod.load(path)
            self.assertEqual((loaded.iris, loaded.style), (Settings().iris, "Mono ASCII"))
            self.assertEqual(settings_mod.load(os.path.join(d, "missing.json")), Settings())


class CalibrationTest(unittest.TestCase):
    def test_axis_fit_recovers_linear_mapping(self):
        fit = AxisFit(3.0, 40.0)
        for c in range(0, 40, 3):
            fit.add(c, 100 + 8.0 * c)
        self.assertAlmostEqual(fit.to_cell(100 + 8.0 * 17), 17.0, places=5)

    def test_uncalibrated_falls_back_to_centre(self):
        col, row = Calibrator().to_cell(500, 400, 80, 24, (1000, 800))
        self.assertEqual((col, row), (40, 12))


class EyeStateTest(unittest.TestCase):
    def test_blink_closes_then_reopens(self):
        e = EyeState(seed=1, blink_rate="Never")
        e.blink_now()
        closed = 0.0
        for _ in range(60):
            e.update(1 / 30, 0.5)
            closed = max(closed, e.blink)
        self.assertGreater(closed, 0.9)
        self.assertLess(e.blink, 0.1)


class CanvasTest(unittest.TestCase):
    def test_diff_only_emits_changes(self):
        a, b = Canvas(10, 3), Canvas(10, 3)
        self.assertEqual(b.diff(a), "")
        b.put(4, 1, "X", "")
        self.assertIn("\x1b[2;5HX", b.diff(a))


class RenderSmokeTest(unittest.TestCase):
    def test_every_style_and_scene_renders(self):
        for scene in ("eye", "pair", "swarm", "lake", "spider"):
            for style in OPTIONS["style"]:
                for theme in OPTIONS["theme"]:
                    canvas = render_frame(Settings(style=style, theme=theme), scene, 90, 30, frames=5)
                    text = to_ansi(canvas)
                    self.assertGreater(len(text.strip()), 100, (scene, style, theme))
        self.assertTrue(to_svg(canvas).startswith("<svg"))


if __name__ == "__main__":
    unittest.main()
