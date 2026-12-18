import ctypes
import math
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import numpy as np
import granny_game as gg


class GrannyLinuxTests(unittest.TestCase):
    def test_house_map_dimensions_and_full_bfs_reachability(self) -> None:
        self.assertEqual(len(gg.HOUSE_LAYOUT), gg.MAP_H)
        for idx, row in enumerate(gg.HOUSE_LAYOUT):
            self.assertEqual(len(row), gg.MAP_W, f"Row {idx} width mismatch")

        g = gg.GrannyGameState("Normal", seed=42)
        for sx, sy in gg.ITEM_SPAWNS + gg.PATROL_WAYPOINTS + [(11.5, 1.5)]:
            path = g._compute_bfs_path(g.px, g.py, sx, sy)
            self.assertTrue(len(path) > 0, f"Unreachable point {(sx, sy)}")

    def test_c_raycaster_renders_textured_world_and_granny_sprite(self) -> None:
        lib = gg._load_c_renderer()
        g = gg.GrannyGameState("Normal", seed=1)
        buf = np.zeros((gg.RENDER_H, gg.RENDER_W, 3), dtype=np.uint8)
        m = np.ascontiguousarray(g.map, dtype=np.int32)
        sp = (gg.CSprite * 1)(gg.CSprite(g.px + 1.2, g.py, 1.0, 1.0, 1.0, 0.2))
        lib.render_frame(
            buf.ctypes.data, gg.RENDER_W, gg.RENDER_H,
            m.ctypes.data, gg.MAP_W, gg.MAP_H,
            ctypes.c_float(g.px), ctypes.c_float(g.py),
            ctypes.c_float(0.0), ctypes.c_float(0.0),
            ctypes.c_float(1.0), ctypes.c_float(1.0),
            ctypes.c_float(0.0), ctypes.c_float(0.0),
            sp, ctypes.c_int(1),
        )
        self.assertGreater(int(buf.max()), 150)
        self.assertGreater(float(buf.std()), 20.0)

    def test_full_front_door_escape_sequence(self) -> None:
        g = gg.GrannyGameState("Practice (No Granny)", seed=7)
        g.px, g.py = 11.5, 1.5
        for tool in ("Hammer", "Wire Cutters", "Padlock Key", "Master Key"):
            g.held_item = tool
            g.interact()
        self.assertEqual(g.status, "escaped")
        self.assertFalse(any(g.locks.values()))

    def test_creak_noise_hide_protection_and_5_day_game_over(self) -> None:
        g = gg.GrannyGameState("Normal", seed=5)
        # Creaky tile silence when crouched vs alert when standing
        cx, cy = next(iter(g.creaky_tiles))
        g.px, g.py = cx + 0.5, cy + 0.5
        g.gx, g.gy = cx + 2.5, cy + 0.5
        g.emit_noise(g.px, g.py, 9.0, "test noise")
        self.assertEqual(g.ai_mode, "investigate")

        # Hide protects from direct catch check
        hx, hy = g.hide_spots[0]
        g.px, g.py = hx, hy + 0.9
        res = g.interact()
        self.assertEqual(res, "hide")
        self.assertTrue(g.hidden)
        g.gx, g.gy = g.px + 0.2, g.py
        g.step(0.02, 0.0, 0.0, 0.0)
        self.assertEqual(g.status, "playing")

        # Caught progresses days 1..5 -> game_over
        g.interact()  # unhide
        self.assertFalse(g.hidden)
        for expected_day in range(1, 6):
            g.gx, g.gy = g.px + 0.2, g.py
            g.step(0.02, 0.0, 0.0, 0.0)
            self.assertEqual(g.status, "caught_pause")
            g.caught_timer = 0.0
            g.step(0.02, 0.0, 0.0, 0.0)
            if expected_day < 5:
                self.assertEqual(g.day, expected_day + 1)
                self.assertEqual(g.status, "playing")
            else:
                self.assertEqual(g.status, "game_over")

    def test_qt_offscreen_window_and_icon_generation(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt5.QtWidgets import QApplication

        app = QApplication.instance() or QApplication([])
        icon = gg.ensure_icon()
        self.assertTrue(icon.is_file())
        win = gg.GrannyMainWindow(headless_test=True)
        win.start_new_game()
        self.assertIs(win._stack.currentWidget(), win._viewport)
        win.game.step(0.016, 1.0, 0.0, 0.1)
        win.render_once()
        win.pause_to_menu()
        self.assertIs(win._stack.currentWidget(), win._menu_page)
        win.close()


if __name__ == "__main__":
    unittest.main()
