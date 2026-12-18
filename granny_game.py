#!/usr/bin/env python3
"""
Granny: House Escape — Native Linux Desktop Game
Powered by compiled C 2.5D raycaster (`libgranny_ray.so`), PyQt5 display/input,
and non-blocking `sounddevice` procedural horror audio.
"""
from __future__ import annotations

import ctypes
import math
import os
import random
import shutil
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path
from typing import Optional

import numpy as np
from PyQt5.QtCore import QPoint, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

APP_DIR = Path(__file__).resolve().parent
ASSETS_DIR = APP_DIR / "assets"
ICON_PATH = ASSETS_DIR / "granny_icon.png"
LIB_PATH = APP_DIR / "libgranny_ray.so"

RENDER_W = 480
RENDER_H = 270
MAP_W = 24
MAP_H = 20

HOUSE_LAYOUT = [
    "WWWWWWWWWWWEWWWWWWWWWWWW",
    "WH...W...........W....HW",
    "W....D...........D.....W",
    "W....W...........W.....W",
    "WWWDWWWWW....WWWWWWWDWWW",
    "B........,,............B",
    "B......B.......B.......B",
    "WWWDWWWW..D....WWWDWWWWW",
    "W......W.......K.......K",
    "W.H....D.......D.......K",
    "W......W.......K......HK",
    "W......W.......K.......K",
    "WWWWDWWWWWW..WWWWWWWDWWW",
    "S..........,,..........S",
    "S......................S",
    "SSSDSSSS..SSSSSS...SSSDS",
    "S......S...........S...S",
    "S......D...........D...S",
    "S.H....S...........S...S",
    "SSSSSSSSSSSSSSSSSSSSSSSS",
]

TILE_MAP = {
    ".": 0,
    ",": 0,
    "W": 1,
    "S": 2,
    "D": 3,
    "E": 4,
    "B": 5,
    "H": 6,
    "K": 7,
    "G": 8,
}

DIFFICULTY_CFG = {
    "Practice (No Granny)": {"granny_speed": 0.0, "sight_dist": 0.0, "hear_mult": 0.0, "enabled": False},
    "Easy": {"granny_speed": 1.65, "sight_dist": 7.5, "hear_mult": 0.75, "enabled": True},
    "Normal": {"granny_speed": 2.25, "sight_dist": 9.5, "hear_mult": 1.0, "enabled": True},
    "Hard": {"granny_speed": 2.75, "sight_dist": 12.0, "hear_mult": 1.25, "enabled": True},
}

# Candidate room locations for random item placement
ITEM_SPAWNS = [
    (4.5, 9.5),   # Study
    (21.5, 2.5),  # Bathroom
    (11.5, 9.5),  # Living Room
    (19.5, 9.5),  # Kitchen
    (3.5, 17.5),  # Cellar Fuse Room
    (14.5, 17.5), # Boiler Room
    (21.5, 17.5), # Basement Vault
]

PATROL_WAYPOINTS = [
    (11.5, 2.5),  # Grand Foyer
    (11.5, 5.5),  # Upper Hall Center
    (3.5, 5.5),   # Hall West
    (19.5, 5.5),  # Hall East
    (20.5, 2.5),  # Bathroom
    (19.5, 9.5),  # Kitchen
    (11.5, 9.5),  # Living Room
    (3.5, 9.5),   # Study
    (11.5, 13.5), # Upper Cellar
    (13.5, 17.5), # Boiler
    (3.5, 17.5),  # Fuse Room
    (21.5, 17.5), # Vault
]


class CSprite(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_float),
        ("y", ctypes.c_float),
        ("type", ctypes.c_float),
        ("scale", ctypes.c_float),
        ("visible", ctypes.c_float),
        ("anim", ctypes.c_float),
    ]


def _load_c_renderer():
    if not LIB_PATH.exists():
        c_src = APP_DIR / "engine.c"
        if c_src.exists() and shutil.which("gcc"):
            subprocess.run(
                ["gcc", "-O3", "-shared", "-fPIC", str(c_src), "-lm", "-o", str(LIB_PATH)],
                check=True,
            )
    lib = ctypes.CDLL(str(LIB_PATH))
    lib.render_frame.argtypes = [
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_float,
        ctypes.c_float,
        ctypes.c_float,
        ctypes.c_float,
        ctypes.c_float,
        ctypes.c_float,
        ctypes.c_float,
        ctypes.c_float,
        ctypes.POINTER(CSprite),
        ctypes.c_int,
    ]
    lib.render_frame.restype = None
    return lib


def ensure_icon() -> Path:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    if ICON_PATH.exists():
        return ICON_PATH
    try:
        from PIL import Image, ImageDraw

        sz = 128
        img = Image.new("RGBA", (sz, sz), (14, 8, 10, 255))
        d = ImageDraw.Draw(img)
        # Blood moon backdrop & pale silhouette
        d.ellipse((10, 10, 118, 118), fill=(48, 10, 14, 255), outline=(185, 28, 32, 255), width=4)
        # Hair bun
        d.ellipse((46, 18, 82, 46), fill=(155, 155, 165, 255))
        # Skull face
        d.ellipse((34, 34, 94, 98), fill=(215, 208, 192, 255), outline=(65, 45, 40, 255), width=2)
        # Hollow glowing red eyes
        d.ellipse((44, 54, 58, 68), fill=(240, 28, 22, 255))
        d.ellipse((70, 54, 84, 68), fill=(240, 28, 22, 255))
        # Grin
        d.arc((46, 72, 82, 92), start=15, end=165, fill=(40, 10, 10, 255), width=4)
        img.save(ICON_PATH)
    except Exception:
        pass
    return ICON_PATH


class HorrorSoundFX:
    """Lightweight offline procedural audio FX using sounddevice + numpy."""

    def __init__(self) -> None:
        self.muted = False
        self._sd = None
        self._rate = 22050
        self._clips: dict[str, np.ndarray] = {}
        try:
            import sounddevice as sd  # type: ignore

            self._sd = sd
            self._build_clips()
        except Exception:
            self._sd = None

    def _build_clips(self) -> None:
        sr = self._rate

        def _tone(dur: float, fn) -> np.ndarray:
            t = np.linspace(0.0, dur, int(sr * dur), endpoint=False, dtype=np.float32)
            w = fn(t).astype(np.float32)
            return np.clip(w, -0.85, 0.85)

        self._clips["step"] = _tone(0.06, lambda t: np.sin(2 * np.pi * 110 * t) * np.exp(-40 * t) * 0.14)
        self._clips["creak"] = _tone(0.28, lambda t: np.sin(2 * np.pi * (160 + 45 * np.sin(18 * t)) * t) * np.exp(-5 * t) * 0.25)
        self._clips["door"] = _tone(0.24, lambda t: np.sin(2 * np.pi * (190 - 70 * t) * t) * np.exp(-6 * t) * 0.26)
        self._clips["pickup"] = _tone(0.18, lambda t: (np.sin(2 * np.pi * 520 * t) + np.sin(2 * np.pi * 780 * t)) * np.exp(-10 * t) * 0.20)
        self._clips["unlock"] = _tone(0.22, lambda t: np.sin(2 * np.pi * 340 * t) * np.exp(-11 * t) * 0.30)
        self._clips["heartbeat"] = _tone(0.18, lambda t: np.sin(2 * np.pi * 58 * t) * np.exp(-18 * t) * 0.38)
        self._clips["scare"] = _tone(
            0.55,
            lambda t: (
                np.sin(2 * np.pi * (560 + 260 * np.sin(38 * t)) * t) * 0.45
                + np.random.uniform(-0.25, 0.25, size=t.shape)
            ) * np.exp(-2.2 * t),
        )
        self._clips["win"] = _tone(
            0.70,
            lambda t: (
                np.sin(2 * np.pi * 440 * t)
                + np.sin(2 * np.pi * 554.37 * t)
                + np.sin(2 * np.pi * 659.25 * t)
            ) * np.exp(-2.4 * t) * 0.18,
        )

    def play(self, name: str) -> None:
        if self.muted or self._sd is None:
            return
        clip = self._clips.get(name)
        if clip is None:
            return

        def _bg() -> None:
            try:
                self._sd.play(clip, self._rate, blocking=False)
            except Exception:
                pass

        threading.Thread(target=_bg, daemon=True).start()


class GrannyGameState:
    """Core pure-logic simulation state (headless-testable & deterministic steps)."""

    def __init__(self, difficulty: str = "Normal", seed: Optional[int] = None) -> None:
        self.difficulty = difficulty if difficulty in DIFFICULTY_CFG else "Normal"
        self.rng = random.Random(seed)
        self.map = np.zeros((MAP_H, MAP_W), dtype=np.int32)
        self.creaky_tiles: set[tuple[int, int]] = set()
        self.hide_spots: list[tuple[float, float]] = []
        self.exit_pos = (11, 0)

        for r, row in enumerate(HOUSE_LAYOUT):
            for c, ch in enumerate(row):
                self.map[r, c] = TILE_MAP.get(ch, 0)
                if ch == ",":
                    self.creaky_tiles.add((c, r))
                elif ch == "H":
                    self.hide_spots.append((c + 0.5, r + 0.5))
                elif ch == "E":
                    self.exit_pos = (c, r)

        self.day = 1
        self.max_days = 5
        self.status = "playing"  # playing | caught_pause | escaped | game_over
        self.banner_msg = "Day 1 — Find Hammer, Wire Cutters, Padlock Key & Master Key to unlock the Front Door!"
        self.banner_timer = 5.0
        self.elapsed = 0.0

        # Front exit locks remaining
        self.locks = {
            "plank": True,
            "alarm": True,
            "padlock": True,
            "master": True,
        }

        # Player state
        self.px = 2.5
        self.py = 2.5
        self.pdir = 0.0
        self.pitch = 0.0
        self.crouching = False
        self.hidden = False
        self.hide_anchor: Optional[tuple[float, float]] = None
        self.flashlight_on = True
        self.battery = 1.0
        self.held_item: Optional[str] = None
        self.unlocked_items: set[str] = set()
        self.hurt_flash = 0.0
        self.terror_pulse = 0.0
        self._step_acc = 0.0
        self._creak_cd = 0.0
        self._hb_cd = 0.0
        self.caught_timer = 0.0

        # Collectible world items
        spots = list(ITEM_SPAWNS)
        self.rng.shuffle(spots)
        item_defs = [
            ("Hammer", 2.0, spots[0][0], spots[0][1]),
            ("Wire Cutters", 3.0, spots[1][0], spots[1][1]),
            ("Padlock Key", 2.0, spots[2][0], spots[2][1]),
            ("Master Key", 4.0, spots[6][0], spots[6][1]),
        ]
        self.items: list[dict] = [
            {"name": nm, "stype": st, "x": x, "y": y, "collected": False}
            for nm, st, x, y in item_defs
        ]

        # Granny AI state
        self.gx = 18.5
        self.gy = 14.5
        self.ai_mode = "patrol"
        self.target_pos: tuple[float, float] = PATROL_WAYPOINTS[0]
        self.wp_idx = 0
        self.search_timer = 0.0
        self._path: list[tuple[float, float]] = []
        self._repath_cd = 0.0

    def reset_player_for_new_day(self) -> None:
        self.px = 2.5
        self.py = 2.5
        self.pdir = 0.0
        self.pitch = 0.0
        self.hidden = False
        self.crouching = False
        self.flashlight_on = True
        self.battery = max(0.65, self.battery)
        self.gx = 18.5
        self.gy = 14.5
        self.ai_mode = "patrol"
        self._path.clear()
        self.hurt_flash = 0.0
        self.status = "playing"
        self._notify(f"Day {self.day} / {self.max_days} — Be quiet... Granny is roaming.")

    def _notify(self, msg: str, duration: float = 3.5) -> None:
        self.banner_msg = msg
        self.banner_timer = duration

    def is_walkable(self, x: float, y: float, radius: float = 0.24) -> bool:
        for ox in (-radius, radius):
            for oy in (-radius, radius):
                cx = int(math.floor(x + ox))
                cy = int(math.floor(y + oy))
                if cx < 0 or cy < 0 or cx >= MAP_W or cy >= MAP_H:
                    return False
                cell = int(self.map[cy, cx])
                if cell > 0 and cell < 10:
                    return False
        return True

    def has_line_of_sight(self, x1: float, y1: float, x2: float, y2: float) -> bool:
        dx = x2 - x1
        dy = y2 - y1
        dist = math.hypot(dx, dy)
        if dist < 0.15:
            return True
        steps = max(4, int(dist * 6.0))
        for i in range(1, steps):
            t = i / steps
            cx = int(math.floor(x1 + dx * t))
            cy = int(math.floor(y1 + dy * t))
            if cx < 0 or cy < 0 or cx >= MAP_W or cy >= MAP_H:
                return False
            cell = int(self.map[cy, cx])
            if cell > 0 and cell < 10:
                return False
        return True

    def emit_noise(self, x: float, y: float, radius: float, label: str = "") -> None:
        cfg = DIFFICULTY_CFG[self.difficulty]
        if not cfg["enabled"]:
            return
        eff_r = radius * cfg["hear_mult"]
        if math.hypot(self.gx - x, self.gy - y) <= eff_r:
            if self.ai_mode != "chase":
                self.ai_mode = "investigate"
                self.target_pos = (x, y)
                self._path.clear()
                if label:
                    self._notify(f"Noise ({label})! Granny heard you!", 2.4)

    def _compute_bfs_path(self, sx: float, sy: float, tx: float, ty: float) -> list[tuple[float, float]]:
        start = (max(0, min(MAP_W - 1, int(sx))), max(0, min(MAP_H - 1, int(sy))))
        goal = (max(0, min(MAP_W - 1, int(tx))), max(0, min(MAP_H - 1, int(ty))))
        if start == goal:
            return [(tx, ty)]

        q = deque([start])
        parent: dict[tuple[int, int], Optional[tuple[int, int]]] = {start: None}
        while q:
            cur = q.popleft()
            if cur == goal:
                break
            cx, cy = cur
            for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                if nx <= 0 or ny <= 0 or nx >= MAP_W - 1 or ny >= MAP_H - 1:
                    continue
                if (nx, ny) in parent:
                    continue
                cell = int(self.map[ny, nx])
                # Granny can walk through empty space (0), open doors (10), and wooden room doors (3)
                if cell in (0, 10, 3):
                    parent[(nx, ny)] = cur
                    q.append((nx, ny))

        if goal not in parent:
            return []
        rev = []
        cur: Optional[tuple[int, int]] = goal
        while cur is not None and cur != start:
            rev.append((cur[0] + 0.5, cur[1] + 0.5))
            cur = parent[cur]
        rev.reverse()
        return rev

    def interact(self, sfx: Optional[HorrorSoundFX] = None) -> str:
        """Contextual [E] / Click interact: Hide, Pick item, Open Door, or Unlock Front Exit."""
        if self.status != "playing":
            return ""

        # If currently hiding -> unhide
        if self.hidden:
            self.hidden = False
            self._notify("Stepped out of hiding spot.", 1.6)
            return "unhide"

        # 1. Check nearby hiding spot (within 1.55 units around center)
        for hx, hy in self.hide_spots:
            if math.hypot(self.px - hx, self.py - hy) <= 1.55:
                self.hidden = True
                self.hide_anchor = (hx, hy)
                self._notify("HIDING — Press [E] to come back out.", 3.0)
                return "hide"

        # 2. Check nearby Front Exit Door
        ex, ey = self.exit_pos
        if math.hypot(self.px - (ex + 0.5), self.py - (ey + 0.5)) <= 1.65:
            msg = self._try_front_door(sfx)
            self._notify(msg, 3.2)
            return msg

        # 3. Check nearby world items to pick up / swap
        best_idx = -1
        best_d = 1.45
        for i, it in enumerate(self.items):
            if it["collected"]:
                continue
            d = math.hypot(self.px - it["x"], self.py - it["y"])
            if d < best_d:
                best_d = d
                best_idx = i
        if best_idx >= 0:
            picked = self.items[best_idx]
            picked["collected"] = True
            prev = self.held_item
            if prev is not None:
                # Drop previous item at current player spot (clatter makes noise!)
                for it in self.items:
                    if it["name"] == prev:
                        it["x"] = self.px
                        it["y"] = self.py
                        it["collected"] = False
                        break
                self.emit_noise(self.px, self.py, 7.0, f"dropped {prev}")
            self.held_item = picked["name"]
            if sfx:
                sfx.play("pickup")
            self._notify(f"Picked up: {self.held_item}", 2.6)
            return f"picked:{self.held_item}"

        # 4. Check wooden door ahead or adjacent (`cell == 3` -> `10`, `10` -> `3`)
        fx = self.px + math.cos(self.pdir) * 1.15
        fy = self.py + math.sin(self.pdir) * 1.15
        for cx, cy in (
            (int(math.floor(fx)), int(math.floor(fy))),
            (int(math.floor(self.px + math.cos(self.pdir) * 0.85)), int(math.floor(self.py + math.sin(self.pdir) * 0.85))),
        ):
            if 0 <= cx < MAP_W and 0 <= cy < MAP_H:
                cell = int(self.map[cy, cx])
                if cell == 3:
                    self.map[cy, cx] = 10
                    if sfx:
                        sfx.play("door")
                    self.emit_noise(cx + 0.5, cy + 0.5, 4.5, "door creak")
                    self._notify("Opened door.", 1.5)
                    return "open_door"
                if cell == 10 and (int(self.px) != cx or int(self.py) != cy):
                    self.map[cy, cx] = 3
                    if sfx:
                        sfx.play("door")
                    self._notify("Closed door.", 1.5)
                    return "close_door"

        return ""

    def _try_front_door(self, sfx: Optional[HorrorSoundFX]) -> str:
        held = self.held_item
        if self.locks["plank"]:
            if held == "Hammer":
                self.locks["plank"] = False
                self.emit_noise(self.px, self.py, 8.5, "plank smashed")
                if sfx:
                    sfx.play("unlock")
                return "Broken wooden plank off Front Door!"
            return "Front Door locked: Need HAMMER to pry off plank."

        if self.locks["alarm"]:
            if held == "Wire Cutters":
                self.locks["alarm"] = False
                if sfx:
                    sfx.play("unlock")
                return "Alarm wires cut cleanly!"
            return "Front Door wired: Need WIRE CUTTERS to disarm!"

        if self.locks["padlock"]:
            if held == "Padlock Key":
                self.locks["padlock"] = False
                if sfx:
                    sfx.play("unlock")
                return "Padlock unlocked!"
            return "Padlock locked: Need PADLOCK KEY!"

        if self.locks["master"]:
            if held == "Master Key":
                self.locks["master"] = False
                self.status = "escaped"
                if sfx:
                    sfx.play("win")
                return "ESCAPED THE HOUSE! YOU WIN!"
            return "Final deadbolt locked: Find the MASTER KEY (check Basement)!"

        self.status = "escaped"
        return "ESCAPED THE HOUSE! YOU WIN!"

    def step(
        self,
        dt: float,
        move_f: float,
        move_s: float,
        turn: float,
        pitch_delta: float = 0.0,
        sfx: Optional[HorrorSoundFX] = None,
    ) -> None:
        dt = min(0.05, max(0.001, dt))
        self.elapsed += dt
        if self.banner_timer > 0:
            self.banner_timer = max(0.0, self.banner_timer - dt)
        if self.hurt_flash > 0:
            self.hurt_flash = max(0.0, self.hurt_flash - dt * 1.4)
        if self._creak_cd > 0:
            self._creak_cd = max(0.0, self._creak_cd - dt)

        if self.status == "caught_pause":
            self.caught_timer -= dt
            if self.caught_timer <= 0:
                if self.day >= self.max_days:
                    self.status = "game_over"
                else:
                    self.day += 1
                    self.reset_player_for_new_day()
            return

        if self.status != "playing":
            return

        # Turning & pitch
        self.pdir = (self.pdir + turn) % (2.0 * math.pi)
        self.pitch = max(-65.0, min(65.0, self.pitch + pitch_delta))

        # Battery drain / gentle recharge when off
        if self.flashlight_on:
            self.battery = max(0.08, self.battery - dt * 0.0065)
        else:
            self.battery = min(1.0, self.battery + dt * 0.020)

        # Movement (disabled while hidden inside wardrobe/bed)
        if not self.hidden and (abs(move_f) > 0.01 or abs(move_s) > 0.01):
            spd = 1.85 if self.crouching else 3.25
            dx = (math.cos(self.pdir) * move_f - math.sin(self.pdir) * move_s)
            dy = (math.sin(self.pdir) * move_f + math.cos(self.pdir) * move_s)
            norm = math.hypot(dx, dy)
            if norm > 1.0:
                dx /= norm
                dy /= norm
            nx = self.px + dx * spd * dt
            ny = self.py + dy * spd * dt
            if self.is_walkable(nx, self.py):
                self.px = nx
            if self.is_walkable(self.px, ny):
                self.py = ny

            self._step_acc += spd * dt
            if self._step_acc >= 1.1:
                self._step_acc = 0.0
                if (int(self.px), int(self.py)) in self.creaky_tiles and not self.crouching:
                    if self._creak_cd <= 0:
                        self._creak_cd = 1.1
                        if sfx:
                            sfx.play("creak")
                        self.emit_noise(self.px, self.py, 9.0, "creaky plank")
                elif not self.crouching and sfx:
                    sfx.play("step")

        # Update Granny AI
        self._step_granny(dt, sfx)

    def _step_granny(self, dt: float, sfx: Optional[HorrorSoundFX]) -> None:
        cfg = DIFFICULTY_CFG[self.difficulty]
        if not cfg["enabled"]:
            self.terror_pulse = 0.0
            return

        dist = math.hypot(self.px - self.gx, self.py - self.gy)
        can_see = (not self.hidden) and dist <= cfg["sight_dist"] and self.has_line_of_sight(self.gx, self.gy, self.px, self.py)

        if can_see:
            self.ai_mode = "chase"
            self.target_pos = (self.px, self.py)
            self.search_timer = 4.0
        elif self.ai_mode == "chase":
            self.ai_mode = "investigate"
            self.search_timer = 4.0

        # Heartbeat & visual terror pulse
        if dist < 7.5:
            ratio = max(0.0, 1.0 - dist / 7.5)
            self.terror_pulse = ratio * (0.65 + 0.35 * math.sin(self.elapsed * 9.0))
            self._hb_cd -= dt
            if self._hb_cd <= 0:
                self._hb_cd = max(0.28, 0.95 - ratio * 0.65)
                if sfx:
                    sfx.play("heartbeat")
        else:
            self.terror_pulse = max(0.0, self.terror_pulse - dt * 1.5)

        # Catch check
        if not self.hidden and dist < 0.72:
            self.status = "caught_pause"
            self.caught_timer = 2.0
            self.hurt_flash = 1.0
            if sfx:
                sfx.play("scare")
            self._notify(
                "GRANNY CAUGHT YOU! GAME OVER." if self.day >= self.max_days else f"DAY {self.day} OVER...",
                2.5,
            )
            return

        # Open doors automatically when Granny touches a closed door cell (3)
        gcell_x, gcell_y = int(self.gx), int(self.gy)
        for ox, oy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = gcell_x + ox, gcell_y + oy
            if 0 <= nx < MAP_W and 0 <= ny < MAP_H and int(self.map[ny, nx]) == 3:
                if math.hypot((nx + 0.5) - self.gx, (ny + 0.5) - self.gy) < 1.15:
                    self.map[ny, nx] = 10

        # Pathfinding / target steering
        self._repath_cd -= dt
        if self._repath_cd <= 0 or not self._path:
            self._repath_cd = 0.45 if self.ai_mode == "chase" else 1.2
            tx, ty = self.target_pos
            if math.hypot(tx - self.gx, ty - self.gy) < 0.8:
                if self.ai_mode in ("investigate",):
                    self.search_timer -= 1.0
                    if self.search_timer <= 0:
                        self.ai_mode = "patrol"
                if self.ai_mode == "patrol":
                    self.wp_idx = (self.wp_idx + 1) % len(PATROL_WAYPOINTS)
                    if self.rng.random() < 0.35:
                        self.wp_idx = self.rng.randrange(len(PATROL_WAYPOINTS))
                    self.target_pos = PATROL_WAYPOINTS[self.wp_idx]
            self._path = self._compute_bfs_path(self.gx, self.gy, *self.target_pos)

        spd = cfg["granny_speed"] * (1.28 if self.ai_mode == "chase" else (1.05 if self.ai_mode == "investigate" else 0.72))
        if self._path:
            wx, wy = self._path[0]
            ddx, ddy = wx - self.gx, wy - self.gy
            d = math.hypot(ddx, ddy)
            if d < 0.25:
                self._path.pop(0)
            elif d > 0.001:
                self.gx += (ddx / d) * spd * dt
                self.gy += (ddy / d) * spd * dt


class GameViewport(QWidget):
    """High-speed QImage surface displaying the C-raycasted horror world + HUD overlay."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.pixmap_img: Optional[QImage] = None
        self.game: Optional[GrannyGameState] = None
        self.fps_val = 0.0
        self.show_minimap = True

    def update_frame(self, rgb_buf: np.ndarray, game: GrannyGameState, fps_val: float) -> None:
        self.game = game
        self.fps_val = fps_val
        self.pixmap_img = QImage(rgb_buf.data, RENDER_W, RENDER_H, RENDER_W * 3, QImage.Format.Format_RGB888).copy()
        self.update()

    def mouseMoveEvent(self, event) -> None:
        win = self.window()
        if hasattr(win, "_handle_mouse_move"):
            win._handle_mouse_move(event)
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        win = self.window()
        if hasattr(win, "_handle_mouse_press"):
            win._handle_mouse_press(event)
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(6, 5, 8))
        if self.pixmap_img is not None:
            p.drawImage(self.rect(), self.pixmap_img)

        g = self.game
        if g is None:
            p.end()
            return

        w, h = self.width(), self.height()

        # Hide slat overlay
        if g.hidden:
            p.fillRect(0, 0, w, h, QColor(0, 0, 0, 145))
            p.setPen(QColor(25, 22, 18, 220))
            for y in range(0, h, 26):
                p.fillRect(0, y, w, 10, QColor(12, 10, 8, 230))

        # Center crosshair + contextual prompt
        cx, cy = w // 2, h // 2
        p.setPen(QPen(QColor(235, 235, 235, 190), 2))
        p.drawLine(cx - 7, cy, cx + 7, cy)
        p.drawLine(cx, cy - 7, cx, cy + 7)

        # Top HUD bar
        p.fillRect(10, 10, 420, 56, QColor(8, 8, 12, 185))
        p.setPen(QColor(225, 65, 65))
        p.setFont(QFont("DejaVu Sans", 11, QFont.Weight.Bold))
        locks_left = sum(1 for v in g.locks.values() if v)
        p.drawText(20, 31, f"DAY {g.day}/{g.max_days}   |   LOCKS LEFT: {locks_left}/4   |   FPS: {int(self.fps_val)}")

        p.setPen(QColor(235, 205, 110))
        p.setFont(QFont("DejaVu Sans", 10))
        held = g.held_item or "Empty Hands"
        stance = "CROUCH" if g.crouching else ("HIDDEN" if g.hidden else "STAND")
        p.drawText(20, 53, f"Hand: {held}   |   {stance}   |   Torch: {int(g.battery * 100)}%")

        # Bottom banner
        if g.banner_timer > 0 and g.banner_msg:
            p.fillRect(w // 2 - 280, h - 54, 560, 38, QColor(10, 10, 14, 210))
            p.setPen(QColor(245, 240, 220))
            p.setFont(QFont("DejaVu Sans", 10, QFont.Weight.DemiBold))
            p.drawText(w // 2 - 270, h - 48, 540, 28, Qt.AlignmentFlag.AlignCenter, g.banner_msg)

        # Compact corner radar / house floorplan (toggle with Tab)
        if self.show_minimap:
            cell_px = 6
            mx0 = w - MAP_W * cell_px - 14
            my0 = 14
            p.fillRect(mx0 - 4, my0 - 4, MAP_W * cell_px + 8, MAP_H * cell_px + 8, QColor(8, 10, 14, 195))
            for r in range(MAP_H):
                for c in range(MAP_W):
                    val = int(g.map[r, c])
                    if val == 0:
                        continue
                    col = QColor(80, 78, 86)
                    if val == 3:
                        col = QColor(175, 115, 50)
                    elif val == 4:
                        col = QColor(235, 55, 55)
                    elif val == 6:
                        col = QColor(70, 190, 110)
                    elif val == 10:
                        col = QColor(45, 45, 48)
                    p.fillRect(mx0 + c * cell_px, my0 + r * cell_px, cell_px, cell_px, col)
            # Items on map
            for it in g.items:
                if not it["collected"]:
                    p.fillRect(int(mx0 + it["x"] * cell_px) - 2, int(my0 + it["y"] * cell_px) - 2, 4, 4, QColor(250, 210, 70))
            # Player & Granny dots
            p.setBrush(QColor(80, 200, 255))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(int(mx0 + g.px * cell_px) - 3, int(my0 + g.py * cell_px) - 3, 6, 6)
            if DIFFICULTY_CFG[g.difficulty]["enabled"]:
                p.setBrush(QColor(255, 55, 55))
                p.drawEllipse(int(mx0 + g.gx * cell_px) - 3, int(my0 + g.gy * cell_px) - 3, 6, 6)

        # Controls hint bottom-left
        p.fillRect(10, h - 34, 430, 24, QColor(8, 8, 12, 165))
        p.setPen(QColor(170, 180, 190))
        p.setFont(QFont("DejaVu Sans", 9))
        p.drawText(18, h - 18, "WASD Move | Mouse/Arrows Look | E Interact/Hide | C Crouch | F Light | Tab Map | Esc Menu")

        # Day over / Victory overlays
        if g.status == "caught_pause":
            p.fillRect(0, 0, w, h, QColor(145, 8, 8, 170))
            p.setPen(QColor(255, 240, 240))
            p.setFont(QFont("DejaVu Sans", 28, QFont.Weight.Bold))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, f"GRANNY CAUGHT YOU!\nDay {g.day} Over")
        elif g.status == "escaped":
            p.fillRect(0, 0, w, h, QColor(8, 28, 16, 205))
            p.setPen(QColor(135, 255, 175))
            p.setFont(QFont("DejaVu Sans", 26, QFont.Weight.Bold))
            p.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                f"YOU ESCAPED GRANNY'S HOUSE!\nSurvived in {g.day} Day(s) — Press [Esc] for Menu",
            )
        elif g.status == "game_over":
            p.fillRect(0, 0, w, h, QColor(32, 6, 6, 220))
            p.setPen(QColor(255, 95, 95))
            p.setFont(QFont("DejaVu Sans", 26, QFont.Weight.Bold))
            p.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "DAY 5 COMPLETE — YOU DID NOT ESCAPE\nPress [Esc] to Try Again",
            )

        p.end()


class GrannyMainWindow(QMainWindow):
    def __init__(self, *, headless_test: bool = False) -> None:
        super().__init__()
        self._headless_test = headless_test
        self.setWindowTitle("Granny: House Escape — Native Linux Edition")
        self.resize(1024, 620)
        icon = ensure_icon()
        if icon.exists():
            from PyQt5.QtGui import QIcon

            self.setWindowIcon(QIcon(str(icon)))

        self._c_lib = _load_c_renderer()
        self._rgb_buf = np.zeros((RENDER_H, RENDER_W, 3), dtype=np.uint8)
        self._sfx = HorrorSoundFX()
        self.game = GrannyGameState("Normal")

        self._keys: set[int] = set()
        self._mouse_captured = False
        self._mouse_sens = 0.0038
        self._last_time = time.monotonic()
        self._fps = 60.0

        self._stack = QStackedWidget()
        self.setCentralWidget(self._stack)
        self._menu_page = self._build_menu_page()
        self._viewport = GameViewport(self)
        self._stack.addWidget(self._menu_page)
        self._stack.addWidget(self._viewport)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def _build_menu_page(self) -> QWidget:
        w = QWidget()
        w.setStyleSheet("background: #0d0a0c; color: #f2ebe6;")
        lay = QVBoxLayout(w)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.setSpacing(14)

        card = QFrame()
        card.setFixedWidth(560)
        card.setStyleSheet(
            "QFrame { background: #171115; border: 1px solid #591c22; border-radius: 12px; padding: 18px; }"
        )
        cv = QVBoxLayout(card)
        cv.setSpacing(10)

        title = QLabel("GRANNY: HOUSE ESCAPE")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setFont(QFont("DejaVu Sans", 22, QFont.Weight.Bold))
        title.setStyleSheet("color: #ef4444; border: none;")
        cv.addWidget(title)

        sub = QLabel(
            "Native Linux C + PyQt5 Horror Survival (Core 2 Duo 60 FPS Optimized)\n"
            "Find the Hammer, Wire Cutters, Padlock Key & Master Key across 5 Days."
        )
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setWordWrap(True)
        sub.setStyleSheet("color: #c8bdb8; border: none; font-size: 12px;")
        cv.addWidget(sub)

        # Difficulty row
        row_d = QHBoxLayout()
        lbl_d = QLabel("Difficulty:")
        lbl_d.setStyleSheet("border: none; font-weight: bold;")
        self._diff_combo = QComboBox()
        self._diff_combo.addItems(list(DIFFICULTY_CFG.keys()))
        self._diff_combo.setCurrentText("Normal")
        self._diff_combo.setStyleSheet("background: #23191e; border: 1px solid #6b262d; padding: 5px; border-radius: 5px;")
        row_d.addWidget(lbl_d)
        row_d.addWidget(self._diff_combo, 1)
        cv.addLayout(row_d)

        # Sensitivity slider
        row_s = QHBoxLayout()
        lbl_s = QLabel("Mouse Speed:")
        lbl_s.setStyleSheet("border: none; font-weight: bold;")
        self._sens_slider = QSlider(Qt.Orientation.Horizontal)
        self._sens_slider.setRange(15, 90)
        self._sens_slider.setValue(38)
        self._sens_slider.valueChanged.connect(lambda v: setattr(self, "_mouse_sens", v / 10000.0))
        row_s.addWidget(lbl_s)
        row_s.addWidget(self._sens_slider, 1)
        cv.addLayout(row_s)

        # Primary Start button
        btn_play = QPushButton("▶  PLAY NOW (NEW 5-DAY RUN)")
        btn_play.setFixedHeight(44)
        btn_play.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_play.setStyleSheet(
            "QPushButton { background: #b91c1c; color: #fff; font-weight: bold; font-size: 14px; border-radius: 7px; border: none; }"
            "QPushButton:hover { background: #dc2626; }"
        )
        btn_play.clicked.connect(self.start_new_game)
        cv.addWidget(btn_play)

        self._btn_resume = QPushButton("⏯  RESUME CURRENT RUN")
        self._btn_resume.setFixedHeight(36)
        self._btn_resume.setStyleSheet(
            "QPushButton { background: #292025; color: #e5e7eb; font-weight: bold; border-radius: 6px; border: 1px solid #523a41; }"
            "QPushButton:hover { background: #3b2b33; }"
        )
        self._btn_resume.clicked.connect(self.resume_game)
        self._btn_resume.hide()
        cv.addWidget(self._btn_resume)

        # Secondary: Optional custom .exe / .apk launcher
        row_ext = QHBoxLayout()
        btn_exe = QPushButton("🍷 Launch Own Granny.exe (Wine)")
        btn_exe.setStyleSheet("background: #1f2430; color: #cbd5e1; padding: 7px; border-radius: 5px; border: 1px solid #334155;")
        btn_exe.clicked.connect(self._launch_own_exe)
        btn_apk = QPushButton("📱 Install Own Granny.apk (DroidBox)")
        btn_apk.setStyleSheet("background: #1f2430; color: #cbd5e1; padding: 7px; border-radius: 5px; border: 1px solid #334155;")
        btn_apk.clicked.connect(self._launch_own_apk)
        row_ext.addWidget(btn_exe)
        row_ext.addWidget(btn_apk)
        cv.addLayout(row_ext)

        controls_lbl = QLabel(
            "Controls: WASD Move • Mouse / Left-Right Turn • E Interact/Hide • C Crouch • F Torch • M Mute • Esc Pause"
        )
        controls_lbl.setWordWrap(True)
        controls_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        controls_lbl.setStyleSheet("color: #9ca3af; border: none; font-size: 11px;")
        cv.addWidget(controls_lbl)

        lay.addWidget(card)
        return w

    def _launch_own_exe(self) -> None:
        if not shutil.which("wine"):
            QMessageBox.information(self, "Wine Missing", "Wine is not installed on this machine.")
            return
        path, _ = QFileDialog.getOpenFileName(self, "Select Granny.exe", str(Path.home()), "Windows Executables (*.exe)")
        if not path:
            return
        env = dict(os.environ, WINEARCH="win32", WINEPREFIX=str(Path.home() / ".wine32"), WINEDEBUG="-all", LIBGL_ALWAYS_SOFTWARE="0")
        subprocess.Popen(["wine", path], cwd=str(Path(path).parent), env=env)

    def _launch_own_apk(self) -> None:
        if not shutil.which("adb"):
            QMessageBox.information(self, "ADB Missing", "ADB is not installed on this machine.")
            return
        path, _ = QFileDialog.getOpenFileName(self, "Select Granny.apk", str(Path.home() / "Downloads"), "Android Packages (*.apk)")
        if not path:
            return
        r = subprocess.run(["adb", "install", "-r", path], capture_output=True, text=True)
        QMessageBox.information(self, "ADB Install Result", r.stdout or r.stderr or "Done")

    def start_new_game(self) -> None:
        diff = self._diff_combo.currentText()
        self.game = GrannyGameState(difficulty=diff)
        self._btn_resume.show()
        self.resume_game()

    def resume_game(self) -> None:
        self._stack.setCurrentWidget(self._viewport)
        self._viewport.setFocus()
        self._last_time = time.monotonic()
        self._lock_mouse(True)
        if not self._headless_test:
            self._timer.start(16)
        self.render_once()

    def pause_to_menu(self) -> None:
        self._timer.stop()
        self._lock_mouse(False)
        self._stack.setCurrentWidget(self._menu_page)

    def _lock_mouse(self, lock: bool) -> None:
        self._mouse_captured = bool(lock) and not self._headless_test
        if self._mouse_captured:
            self._viewport.setCursor(Qt.CursorShape.BlankCursor)
            self._recenter_mouse()
        else:
            self._viewport.unsetCursor()

    def _recenter_mouse(self) -> None:
        if not self._mouse_captured or not self.isActiveWindow():
            return
        try:
            from PyQt5.QtGui import QCursor

            center = self._viewport.mapToGlobal(QPoint(self._viewport.width() // 2, self._viewport.height() // 2))
            QCursor.setPos(center)
        except Exception:
            pass

    def render_once(self) -> None:
        g = self.game
        sprites_list: list[CSprite] = []
        if DIFFICULTY_CFG[g.difficulty]["enabled"]:
            sprites_list.append(CSprite(g.gx, g.gy, 1.0, 1.0, 1.0, g.elapsed))
        for it in g.items:
            if not it["collected"]:
                sprites_list.append(CSprite(it["x"], it["y"], it["stype"], 0.45, 1.0, g.elapsed))
        for hx, hy in g.hide_spots:
            sprites_list.append(CSprite(hx, hy, 5.0, 0.35, 1.0 if math.hypot(g.px - hx, g.py - hy) < 4.5 else 0.0, g.elapsed))

        arr_type = CSprite * max(1, len(sprites_list))
        c_sprites = arr_type(*sprites_list) if sprites_list else arr_type()
        n_sp = len(sprites_list)

        map_flat = np.ascontiguousarray(g.map, dtype=np.int32)
        self._c_lib.render_frame(
            self._rgb_buf.ctypes.data,
            RENDER_W,
            RENDER_H,
            map_flat.ctypes.data,
            MAP_W,
            MAP_H,
            ctypes.c_float(g.px),
            ctypes.c_float(g.py),
            ctypes.c_float(g.pdir),
            ctypes.c_float(g.pitch),
            ctypes.c_float(1.0 if g.flashlight_on else 0.0),
            ctypes.c_float(g.battery),
            ctypes.c_float(g.terror_pulse),
            ctypes.c_float(g.hurt_flash),
            c_sprites,
            ctypes.c_int(n_sp),
        )
        self._viewport.update_frame(self._rgb_buf, g, self._fps)

    def _tick(self) -> None:
        now = time.monotonic()
        dt = now - self._last_time
        self._last_time = now
        if dt > 0:
            self._fps = self._fps * 0.85 + (1.0 / dt) * 0.15

        move_f = (1.0 if (Qt.Key.Key_W in self._keys or Qt.Key.Key_Up in self._keys) else 0.0) - (
            1.0 if (Qt.Key.Key_S in self._keys or Qt.Key.Key_Down in self._keys) else 0.0
        )
        move_s = (1.0 if Qt.Key.Key_D in self._keys else 0.0) - (1.0 if Qt.Key.Key_A in self._keys else 0.0)
        turn_k = (1.0 if (Qt.Key.Key_Right in self._keys or Qt.Key.Key_L in self._keys) else 0.0) - (
            1.0 if (Qt.Key.Key_Left in self._keys or Qt.Key.Key_Q in self._keys) else 0.0
        )
        self.game.step(dt, move_f, move_s, turn_k * 2.2 * dt, sfx=self._sfx)
        self.render_once()

    def _handle_mouse_move(self, event) -> None:
        if not self._mouse_captured or self._stack.currentWidget() is not self._viewport:
            return
        center_local = QPoint(self._viewport.width() // 2, self._viewport.height() // 2)
        pos = self._viewport.mapFromGlobal(event.globalPos())
        dx = pos.x() - center_local.x()
        dy = pos.y() - center_local.y()
        if abs(dx) > 1 or abs(dy) > 1:
            self.game.step(0.001, 0.0, 0.0, dx * self._mouse_sens, -dy * 0.35, sfx=None)
            self._recenter_mouse()

    def _handle_mouse_press(self, event) -> None:
        if self._stack.currentWidget() is self._viewport:
            if not self._mouse_captured:
                self._lock_mouse(True)
            elif event.button() == Qt.MouseButton.LeftButton:
                self.game.interact(sfx=self._sfx)

    def keyPressEvent(self, event) -> None:
        k = event.key()
        self._keys.add(k)
        if k == Qt.Key.Key_Escape or k == Qt.Key.Key_P:
            if self._stack.currentWidget() is self._viewport:
                self.pause_to_menu()
            return
        if self._stack.currentWidget() is not self._viewport:
            return
        if k == Qt.Key.Key_E:
            self.game.interact(sfx=self._sfx)
        elif k == Qt.Key.Key_C or k == Qt.Key.Key_Shift:
            self.game.crouching = not self.game.crouching
        elif k == Qt.Key.Key_F:
            self.game.flashlight_on = not self.game.flashlight_on
        elif k == Qt.Key.Key_M:
            self._sfx.muted = not self._sfx.muted
            self.game._notify("Sound Muted" if self._sfx.muted else "Sound Unmuted", 1.8)
        elif k == Qt.Key.Key_Tab:
            self._viewport.show_minimap = not self._viewport.show_minimap

    def keyReleaseEvent(self, event) -> None:
        self._keys.discard(event.key())


def main() -> None:
    app = QApplication(sys.argv)
    win = GrannyMainWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
