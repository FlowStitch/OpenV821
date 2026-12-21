import struct
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from h264_rtp_fixture import Packetizer, annex_b_access_unit


class H264PacketizerTest(unittest.TestCase):
    def test_parameter_sets_and_idr_fragmentation_round_trip(self):
        sps = bytes.fromhex("6742001eabcd")
        pps = bytes.fromhex("68caec")
        idr = b"\x65" + b"x" * 30
        frame = b"\x00\x00\x00\x01" + b"\x00\x00\x01".join([sps, pps, idr])
        tx = Packetizer(0x1234, 65534, 10, payload_limit=12)
        packets = list(tx.packetize(frame, 100000000))
        headers = [struct.unpack("!BBHII", packet[:12]) for packet in packets]
        self.assertEqual([h[2] for h in headers], [65534, 65535, 0, 1, 2])
        self.assertEqual([h[1] for h in headers], [96, 96, 96, 96, 224])
        self.assertEqual({h[3] for h in headers}, {9010})
        self.assertEqual([packet[12:] for packet in packets[:2]], [sps, pps])
        frags = [packet[12:] for packet in packets[2:]]
        self.assertEqual([p[1] for p in frags], [0x85, 5, 0x45])
        self.assertEqual(bytes([(frags[0][0] & 0x60) | (frags[0][1] & 31)])
                         + b"".join(fragment[2:] for fragment in frags), idr)

    def test_rejects_missing_empty_forbidden_reserved_and_excess_nals(self):
        for frame in (b"not-annex-b", b"\x00\x00\x01", b"\x00\x00\x01\x80z",
                      b"\x00\x00\x01\x1cz", b"\x00\x00\x01\x65z" * 257):
            with self.subTest(frame=frame[:8]), self.assertRaises(ValueError):
                annex_b_access_unit(frame)

    def test_marker_for_single_nal_and_wraparound(self):
        tx = Packetizer(1, 5, 0xffffffff)
        packet, = tx.packetize(b"\x00\x00\x01\x41x", 1000000000)
        self.assertEqual(struct.unpack("!BBHII", packet[:12]), (128, 224, 5, 89999, 1))
