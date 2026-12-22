"""Decoder CD+G (CDG): 24 byte per pacchetto, 300 pacchetti al secondo, schermo 300x216 a 16 colori."""
from __future__ import annotations

import numpy as np

PACKET = 24
PPS = 300
WIDTH, HEIGHT = 300, 216
TILE_W, TILE_H = 6, 12
COLS, ROWS = WIDTH // TILE_W, HEIGHT // TILE_H  # 50 x 18

_BITS = np.array([[(v >> (5 - b)) & 1 for b in range(6)] for v in range(64)], dtype=bool)

MEMORY_PRESET, BORDER_PRESET, TILE_NORMAL, SCROLL_PRESET, SCROLL_COPY = 1, 2, 6, 20, 24
COLORS_LOW, COLORS_HIGH, TILE_XOR = 30, 31, 38


class CdgDecoder:
    def __init__(self, data: bytes):
        self.data = data
        self.packets = len(data) // PACKET
        self.reset()

    @property
    def duration(self) -> float:
        return self.packets / PPS

    def reset(self) -> None:
        self.pix = np.zeros((HEIGHT, WIDTH), np.uint8)
        self.palette = np.zeros((16, 3), np.uint8)
        self.pos = 0
        self.changed = True  # c'è qualcosa di nuovo da mostrare: lo rimette a False chi disegna

    def render_to(self, t: float) -> np.ndarray:
        """Applica i pacchetti fino al tempo t (secondi). Tornare indietro riparte da zero."""
        target = min(self.packets, max(int(t * PPS), 0))
        if target < self.pos:
            self.reset()
        while self.pos < target:
            self._apply(self.pos)
            self.pos += 1
        return self.pix

    def frame_rgb(self) -> np.ndarray:
        return self.palette[self.pix]  # (216, 300, 3)

    def _apply(self, i: int) -> None:
        p = self.data[i * PACKET:(i + 1) * PACKET]
        if p[0] & 0x3F != 9:
            return
        self.changed = True
        inst, d = p[1] & 0x3F, p[4:20]
        if inst == MEMORY_PRESET:
            self.pix[:] = d[0] & 15
        elif inst == BORDER_PRESET:
            c = d[0] & 15
            self.pix[:TILE_H, :] = c
            self.pix[-TILE_H:, :] = c
            self.pix[:, :TILE_W] = c
            self.pix[:, -TILE_W:] = c
        elif inst in (TILE_NORMAL, TILE_XOR):
            self._tile(d, xor=inst == TILE_XOR)
        elif inst in (SCROLL_PRESET, SCROLL_COPY):
            self._scroll(d, preset=inst == SCROLL_PRESET)
        elif inst in (COLORS_LOW, COLORS_HIGH):
            base = 0 if inst == COLORS_LOW else 8
            for k in range(8):
                b0, b1 = d[2 * k] & 0x3F, d[2 * k + 1] & 0x3F
                r, g, b = (b0 >> 2) & 15, ((b0 & 3) << 2) | ((b1 >> 4) & 3), b1 & 15
                self.palette[base + k] = (r * 17, g * 17, b * 17)

    def _tile(self, d: bytes, xor: bool) -> None:
        c0, c1, row, col = d[0] & 15, d[1] & 15, d[2] & 31, d[3] & 63
        if row >= ROWS or col >= COLS:
            return
        bits = _BITS[np.frombuffer(d[4:16], np.uint8) & 63]  # (12, 6)
        vals = np.where(bits, c1, c0).astype(np.uint8)
        y, x = row * TILE_H, col * TILE_W
        region = self.pix[y:y + TILE_H, x:x + TILE_W]
        region[:] = region ^ vals if xor else vals

    def _scroll(self, d: bytes, preset: bool) -> None:
        c = d[0] & 15
        h, v = (d[1] >> 4) & 3, (d[2] >> 4) & 3
        if h == 1:
            self.pix[:] = np.roll(self.pix, TILE_W, axis=1)
            if preset:
                self.pix[:, :TILE_W] = c
        elif h == 2:
            self.pix[:] = np.roll(self.pix, -TILE_W, axis=1)
            if preset:
                self.pix[:, -TILE_W:] = c
        if v == 1:
            self.pix[:] = np.roll(self.pix, TILE_H, axis=0)
            if preset:
                self.pix[:TILE_H, :] = c
        elif v == 2:
            self.pix[:] = np.roll(self.pix, -TILE_H, axis=0)
            if preset:
                self.pix[-TILE_H:, :] = c
