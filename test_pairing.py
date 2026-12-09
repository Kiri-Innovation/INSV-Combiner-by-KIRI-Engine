"""Pairing and output safety checks using disposable files."""
import tempfile
import unittest
from pathlib import Path

from combiner import combine, pair


class PairTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.lenses = tuple(self.folder / f"VID_20240101_120000_{n}_001.insv"
                            for n in ("00", "10"))
        for lens in self.lenses:
            lens.write_bytes(b"invalid recording")

    def test_either_lens_and_reverse_order(self):
        a, b = self.lenses
        for inputs in ([a], [b], [b, a], [a, b]):
            self.assertEqual(pair(inputs), self.lenses)

    def test_missing_lens(self):
        a, b = self.lenses
        b.unlink()
        with self.assertRaisesRegex(ValueError, "Missing"):
            pair([a])

    def test_reject_mismatch_and_proxy(self):
        a, b = self.lenses
        for inputs in ([a, a], [a, b.with_suffix(".lrv")], [a, b.with_name("other.insv")]):
            with self.assertRaises(ValueError):
                pair(inputs)

    def test_no_overwrite(self):
        out = self.folder / "saved.insv"
        out.write_bytes(b"original")
        with self.assertRaises(FileExistsError):
            combine(self.lenses, out)
        self.assertEqual(out.read_bytes(), b"original")

    def test_invalid_inputs_leave_no_partial_file(self):
        with self.assertRaises(ValueError):
            combine(self.lenses, self.folder / "saved.insv")
        self.assertEqual(set(self.folder.iterdir()), set(self.lenses))
