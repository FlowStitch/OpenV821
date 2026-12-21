"""Offline H.264 access-unit packetization for a future authenticated RTSP adapter."""

import re
import struct

START = re.compile(rb"\x00\x00(?:\x00)?\x01")
MAX_AU = 2 * 1024 * 1024
MAX_NALS = 256


def annex_b_access_unit(frame):
    """Split one already-delimited access unit, not an arbitrary Annex B stream."""
    if not isinstance(frame, bytes) or not 0 < len(frame) <= MAX_AU:
        raise ValueError("Invalid access-unit size.")
    units = START.split(frame, maxsplit=MAX_NALS+1)
    if not 2 <= len(units) <= MAX_NALS+1 or any(units[0]):
        raise ValueError("Expected a bounded Annex B access unit.")
    units = [unit.rstrip(b"\x00") for unit in units[1:]]
    if any(not unit or unit[0] & 0x80 or not 1 <= unit[0] & 31 <= 23 for unit in units):
        raise ValueError("Invalid H.264 NAL header.")
    return units


class Packetizer:
    def __init__(self, ssrc, sequence, timestamp_base, payload_limit=1200):
        if (not 0 <= ssrc <= 0xffffffff or not 0 <= sequence <= 0xffff
                or not 0 <= timestamp_base <= 0xffffffff or not 3 <= payload_limit <= 1400):
            raise ValueError("Invalid RTP bounds.")
        self.ssrc = ssrc
        self.sequence = sequence
        self.timestamp_base = timestamp_base
        self.payload_limit = payload_limit

    def parts(self, unit):
        if len(unit) <= self.payload_limit:
            yield unit
            return
        indicator = bytes([(unit[0] & 0x60) | 28])
        kind = unit[0] & 31
        step = self.payload_limit - 2
        for offset in range(1, len(unit), step):
            header = kind | (0x80 if offset == 1 else 0) | (0x40 if offset+step >= len(unit) else 0)
            yield indicator + bytes([header]) + unit[offset:offset+step]

    def packetize(self, frame, pts_nanoseconds):
        units = annex_b_access_unit(frame)
        if type(pts_nanoseconds) is not int or pts_nanoseconds < 0:
            raise ValueError("Expected a nonnegative presentation timestamp.")
        timestamp = (self.timestamp_base + pts_nanoseconds*90000//1000000000) & 0xffffffff
        for i, unit in enumerate(units):
            fragments = (1 if len(unit) <= self.payload_limit
                         else (len(unit)-2)//(self.payload_limit-2)+1)
            for f, payload in enumerate(self.parts(unit)):
                marker = (i == len(units)-1 and f == fragments-1)
                header = struct.pack("!BBHII", 0x80, 96 | (0x80 if marker else 0),
                                     self.sequence, timestamp, self.ssrc)
                self.sequence = (self.sequence + 1) & 0xffff
                yield header + payload
