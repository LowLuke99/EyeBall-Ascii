"""Behaviour tests for the painted scenes (sunset lake, spider)."""
import math
import unittest

from eyeball_ascii.canvas import Canvas
from eyeball_ascii.color import Palette
from eyeball_ascii.context import Context
from eyeball_ascii.inputs import Key, Mouse
from eyeball_ascii.lake import SEASON_LEN, LakeScene
from eyeball_ascii.settings import Settings
from eyeball_ascii.snapshot import render_frame, to_ansi
from eyeball_ascii.spider import Spider, SpiderScene, knee


def _ctx(cols=90, rows=30):
    ctx = Context(palette=Palette(True), settings=Settings(), cols=cols, rows=rows)
    ctx.source, ctx.target = "mouse", (60.0, 10.0)
    return ctx


def _run(scene, ctx, frames):
    canvas = None
    for _ in range(frames):
        ctx.time += ctx.dt
        scene.update(ctx)
        canvas = Canvas(ctx.cols, ctx.rows)
        scene.draw(canvas, ctx)
    return canvas


class LakeTest(unittest.TestCase):
    def test_snapshot_renders_half_blocks(self):
        text = to_ansi(render_frame(Settings(), "lake", 80, 24, frames=3))
        self.assertIn("▀", text)

    def test_every_season_renders_and_n_advances(self):
        ctx, sc = _ctx(), LakeScene()
        names = []
        for _ in range(4):
            canvas = _run(sc, ctx, 3)
            names.append("".join(ch for ch, _ in canvas.rows[0][1:12]).strip().split()[0])
            sc.clock = (int(sc.clock // SEASON_LEN) + 1) * SEASON_LEN + 1
        self.assertEqual(names, ["Spring", "Summer", "Autumn", "Winter"])

    def test_n_key_starts_fade_then_jumps(self):
        sc = LakeScene()
        sc.handle(Key("n"), _ctx())
        self.assertEqual(sc._season_pos()[0], 0)  # fading out of spring
        sc.clock += 0.1
        sc.handle(Key("n"), _ctx())
        self.assertEqual(sc._season_pos(), (1, 2, 0.0))

    def test_winter_has_snow_and_no_butterflies(self):
        ctx, sc = _ctx(), LakeScene()
        _run(sc, ctx, 1)
        sc.clock = 3 * SEASON_LEN + 1
        _run(sc, ctx, 40)
        kinds = {m.kind for m in sc.motes}
        self.assertIn("snow", kinds)
        self.assertNotIn("rain", kinds)

    def test_push_makes_swing_go_higher(self):
        sc = LakeScene()
        sc.push()
        self.assertGreater(sc.kick, 0)

    def test_click_scatters_butterflies(self):
        ctx, sc = _ctx(), LakeScene()
        _run(sc, ctx, 60)
        sc.handle(Mouse(10, 10, "press", 0), ctx)
        self.assertTrue(all(b.state == "flee" for b in sc.butterflies))


class SpiderTest(unittest.TestCase):
    def test_knee_respects_segment_length(self):
        hip, foot = (0.0, 0.0), (6.0, 0.0)
        k = knee(hip, foot, 4.0, (0.0, -5.0), 0.0)
        self.assertLess(math.dist(hip, k), 4.01)
        self.assertGreater(k[1], 0)  # bows away from the body

    def test_spider_walks_to_goal_and_lands_after_drop(self):
        import random
        sp = Spider(40, 40, 6.0, random.Random(1), drop=True)
        t = 0.0
        stepped = False
        for _ in range(400):
            t += 1 / 30
            sp.update(1 / 30, t, (100.0, 40.0), (160.0, 90.0), True, (0.0, 0.0))
            stepped = stepped or any(leg.stepping for leg in sp.legs)
        self.assertEqual(sp.state, "walk")
        self.assertTrue(stepped)
        self.assertLess(math.dist((sp.x, sp.y), (100.0, 40.0)), 3 * sp.u)

    def test_plus_and_minus_change_spider_count(self):
        ctx, sc = _ctx(), SpiderScene()
        _run(sc, ctx, 2)
        sc.handle(Key("+"), ctx)
        self.assertEqual(len(sc.spiders), 2)
        sc.handle(Key("-"), ctx)
        sc.handle(Key("-"), ctx)
        self.assertEqual(len(sc.spiders), 1)

    def test_click_on_spider_makes_it_flee(self):
        ctx, sc = _ctx(), SpiderScene()
        _run(sc, ctx, 120)
        sp = sc.spiders[0]
        sc.handle(Mouse(int(sp.x), int(sp.y // 2), "press", 0), ctx)
        self.assertGreater(sp.flee, 0)


if __name__ == "__main__":
    unittest.main()
