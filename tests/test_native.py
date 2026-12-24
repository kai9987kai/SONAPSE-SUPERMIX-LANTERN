"""Bitwise parity plus malformed input and bounded-buffer checks."""
import ctypes as ct
from pathlib import Path
import unittest
from unittest.mock import patch

from lantern.abi import frame
from lantern.model import pack, Policy
from lantern.runtime import Native
from native.vectors import fixtures, all_frames, vectors


class NativeTests(unittest.TestCase):
    def test_pinned_vectors_predictions_and_snapshot_resume(self):
        frames = all_frames()[:32]
        models = list(fixtures())
        expected = (Path(__file__).resolve().parents[1]/"native/reference.bin").read_bytes()
        self.assertEqual(vectors(models, frames[:16]), expected)
        for blob in models:
            ref, native = Policy(blob), Native(blob)
            size = native.size_info()
            self.assertEqual(size["model"], len(blob))
            self.assertEqual(size["state"], len(ref.state()))
            self.assertLessEqual(size["total"], 6144)
            records = bytearray()
            for i, f in enumerate(frames):
                action = ref.step(f)
                records.append(action)
                records.extend(ref.state())
                self.assertEqual(action, native.step(f))
                self.assertEqual(ref.state(), native.state())
                self.assertEqual(ref.prediction, native.prediction)
                if i == 9:
                    snapshot = native.save()
                    native.reset()
                    native.load(snapshot)
                    self.assertEqual(ref.state(), native.save())
            self.assertEqual(native.trace(b"".join(frames)), bytes(records))
            self.assertEqual(native.state(), ref.state())
            self.assertEqual(native.trace(b""), b"")
            self.assertEqual(native.state(), Policy(blob).state())

    def test_malformed_models(self):
        bad = [b"", bytes(6145), pack(9), pack(0, bytes(4)), pack(1, b"\0"),
               pack(2, bytes(53)), pack(3, flags=2), pack(4, b"\x01"),
               pack(5, bytes(52), flags=1), pack(6, bytes(58), flags=8),
               pack(7, b"\x21"+bytes(5+33*51)), pack(8, b"\x09"+bytes(5+9*27))]
        blob = pack(6, bytes(58))
        for i in range(len(blob)):
            bad += [blob[:i], blob[:i]+bytes([blob[i]^128])+blob[i+1:]]
        for malformed in bad:
            for engine in (Native, Policy):
                with self.assertRaises(ValueError):
                    engine(malformed)
        with patch("lantern.runtime.CAP", 50):
            with self.assertRaisesRegex(ValueError, "cap exceeded"):
                Native(blob)

    def test_invalid_tick_is_atomic(self):
        valid = frame(1, (1, -1, 1), 6, 2, -1)
        bad = [valid[:-1], valid+b"\0", b""]
        for i, value in enumerate([4, 2, 254, 2, 6, 2, 3, 2]):
            bad.append(valid[:i]+bytes([value])+valid[i+1:])
        native = Native(pack(6, bytes(58)))
        native.step(valid)
        before = native.save()
        for x in bad:
            with self.assertRaises(ValueError):
                native.step(x)
            if x:
                with self.assertRaises(ValueError):
                    native.trace(valid+x)
            self.assertEqual(before, native.save())
        for x in (before[:-1], before+b"\0", b"\x01\x08"+bytes(10),
                  bytes(1)+b"\x01"+bytes(10), b"\x01\0\0\0\x01"+bytes(7)):
            with self.assertRaises(ValueError):
                native.load(x)
            self.assertEqual(before, native.save())

    def test_canaries_and_trace_isolation(self):
        frames = b"".join(all_frames()[:40])
        for blob in fixtures():
            p = Native(blob)
            k, n = p.k, p.n
            size = (k+1)*40
            # Sentinel bytes surround both caller-owned writable regions.
            state = (ct.c_uint8*(k+2))()
            dst = (ct.c_uint8*(size+2))()
            state[0] = state[-1] = dst[0] = dst[-1] = 0xa5
            args = (blob,n,ct.byref(state,1),k,frames,len(frames),ct.byref(dst,1))
            self.assertEqual(p.lib.trace(*args, size-1), -1)
            self.assertEqual(p.lib.trace(*args, size), 0)
            self.assertEqual(bytes(dst[1:-1]), p.trace(frames))
            self.assertEqual(bytes(state[1:-1]), p.state())
            self.assertEqual((state[0], state[-1], dst[0], dst[-1]), (0xa5,)*4)
            independent = Native(blob)
            self.assertEqual(independent.state(), Policy(blob).state())

    def test_long_run_saturation_and_reset(self):
        blob = pack(6, bytes([127])*58)
        p = Native(blob)
        positive = frame(0, (1, 1, 1), 6, 0, 0)
        silent = frame(1, (0, 0, 0), 1, 0, 0)
        conflict = frame(0, (-1, 0, 0), 6, 0, 0)
        p.trace(positive*500 + silent*50000)
        self.assertEqual(p.state(), bytes((1, 7, 255, 31))+bytes(8))
        p.step(conflict)
        self.assertEqual(p.state()[1], 255)
        p.reset()
        self.assertEqual(p.state(), bytes(12))
        p.trace(positive + frame(1,(1,0,0),6,0,0) + frame(2,(1,0,0),6,0,0))
        p.step(frame(3,(1,0,0),6,0,0))
        self.assertIn(4, p.state()[::4])

    def test_ties_and_command_range(self):
        p = Native(pack(2, bytes(52)))
        self.assertEqual(p.step(frame(0, (0,0,0), 6, 1, 0)), 2)
        p = Native(pack(3))
        seen = {p.step(f) for f in all_frames()}
        self.assertEqual(seen, {0,1,2})


if __name__ == "__main__":
    unittest.main()
