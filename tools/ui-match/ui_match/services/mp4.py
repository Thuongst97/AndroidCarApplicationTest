"""Packs the H.264 of a device into fragmented MP4, one fragment for each picture, without encoding it again.

A browser plays that with Media Source Extensions, and it needs only the WebSocket of the page. So it also works where
WebRTC does not: in a container or behind a firewall that lets no UDP through."""
from __future__ import annotations

import re
import struct
import time

SCALE = 1000  # units of time in a second
STEP, PAUSE = 5, 50  # ms: pictures are at least this far apart, and at most, because a browser stops at a gap
SPS, PPS, DELIMITER = 7, 8, 9
START = re.compile(rb"\x00\x00\x01")


def nals(data: bytes) -> list[bytes]:
    """The parts of an H.264 stream, which start codes separate."""
    marks = [(m.start(), m.end()) for m in START.finditer(data)]
    return [part for (_, a), (b, _) in zip(marks, [*marks[1:], (len(data), 0)]) if (part := data[a:b].rstrip(b"\x00"))]


def box(kind: bytes, *content: bytes) -> bytes:
    body = b"".join(content)
    return struct.pack(">I", 8 + len(body)) + kind + body


def full(kind: bytes, flags: int, *content: bytes, version: int = 0) -> bytes:
    return box(kind, struct.pack(">I", version << 24 | flags), *content)


MATRIX = struct.pack(">9i", 0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)


def header(sps: bytes, pps: bytes, width: int, height: int) -> bytes:
    """What a browser needs before the first picture. It has no length, which makes it a live video."""
    config = box(b"avcC", b"\x01", sps[1:4], b"\xff\xe1", struct.pack(">H", len(sps)), sps, b"\x01", struct.pack(">H", len(pps)), pps)
    entry = box(b"avc1", bytes(6), struct.pack(">H", 1), bytes(16), struct.pack(">HHIII", width, height, 0x480000, 0x480000, 0), struct.pack(">H", 1), bytes(32), struct.pack(">Hh", 24, -1), config)
    table = box(b"stbl", full(b"stsd", 0, struct.pack(">I", 1), entry), full(b"stts", 0, bytes(4)), full(b"stsc", 0, bytes(4)), full(b"stsz", 0, bytes(8)), full(b"stco", 0, bytes(4)))
    media = box(b"mdia", full(b"mdhd", 0, struct.pack(">IIIIHH", 0, 0, SCALE, 0, 0x55C4, 0)), full(b"hdlr", 0, bytes(4), b"vide", bytes(12), b"video\0"),
                box(b"minf", full(b"vmhd", 1, bytes(8)), box(b"dinf", full(b"dref", 0, struct.pack(">I", 1), full(b"url ", 1))), table))
    track = box(b"trak", full(b"tkhd", 3, struct.pack(">IIIII", 0, 0, 1, 0, 0), bytes(8), struct.pack(">4H", 0, 0, 0, 0), MATRIX, struct.pack(">II", width << 16, height << 16)), media)
    movie = box(b"moov", full(b"mvhd", 0, struct.pack(">IIIIIH", 0, 0, SCALE, 0, 0x10000, 0x100), bytes(10), MATRIX, bytes(24), struct.pack(">I", 2)), track,
                box(b"mvex", full(b"trex", 0, struct.pack(">IIIII", 1, 1, 0, 0, 0))))
    return box(b"ftyp", b"iso5", struct.pack(">I", 512), b"iso5iso6mp41") + movie


def fragment(number: int, at: int, length: int, key: bool, data: bytes) -> bytes:
    def moof(offset: int) -> bytes:
        return box(b"moof", full(b"mfhd", 0, struct.pack(">I", number)),
                   box(b"traf", full(b"tfhd", 0x20000, struct.pack(">I", 1)), full(b"tfdt", 0, struct.pack(">Q", at), version=1),
                       full(b"trun", 0x701, struct.pack(">IiIII", 1, offset, length, len(data), 0x02000000 if key else 0x01010000))))
    return moof(len(moof(0)) + 8) + box(b"mdat", data)


class Movie:
    """Feed it what the device sends; it returns what the browser gets."""

    def __init__(self):
        self.codec: str | None = None
        self._sets, self._number, self._at, self._last = (b"", b""), 0, 0, 0.0

    def feed(self, data: bytes, key: bool, size: tuple[int, int], now: float | None = None) -> list[bytes]:
        parts, out = nals(data), []
        sets = tuple(next((p for p in parts if p[0] & 31 == kind), old) for kind, old in zip((SPS, PPS), self._sets))
        if key and all(sets) and (sets, size) != (self._sets, getattr(self, "_size", None)):
            self._sets, self._size, self.codec = sets, size, f"avc1.{sets[0][1:4].hex()}"
            out.append(header(*sets, *size))
        picture = b"".join(struct.pack(">I", len(p)) + p for p in parts if p[0] & 31 not in (SPS, PPS, DELIMITER))
        if not self.codec or not picture:
            return out
        now = time.monotonic() if now is None else now
        # The time between pictures as they came, but nothing for a screen that did not change for a while.
        self._at += min(PAUSE, max(STEP, round((now - self._last) * SCALE))) if self._number else 0
        self._last, self._number = now, self._number + 1
        return [*out, fragment(self._number, self._at, PAUSE, key, picture)]
