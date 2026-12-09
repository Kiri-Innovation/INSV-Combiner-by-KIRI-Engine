"""Synthetic camera metadata tests."""

import struct
import unittest


from camera_info import as_x5, model



MAGIC = b"8db42d694ccc418790edff439fe026bf"
X3 = b"\x12\x0bInsta360 X3"
ONE_RS = b"\x12\x0eInsta360 OneRS"
X5 = b"\x12\x0bInsta360 X5"


def record(payload, fmt=1, rid=1):
    return payload + struct.pack("<BBI", fmt, rid, len(payload))


def trailer(records, version=3):
    return records + bytes(range(32)) + struct.pack("<II", len(records) + 72, version) + MAGIC


class CameraInfoTests(unittest.TestCase):
    def test_preserves_other_records_and_fields(self):
        # Include the same camera name in nested and opaque data, plus fixed
        # fields, a multi-byte varint and a multi-byte length and field number.
        before = b"\x08\xac\x02\x1a\x10" + ONE_RS + b"\x21" + bytes(8)
        after = b"\x2dABCD\x82\x08\x80\x01" + bytes(128)

        def make(field):
            return trailer(record(ONE_RS, 0, 9) + record(before + field + after)
                           + record(b"", 0, 11))

        for field, name in [(X3, "Insta360 X3"), (ONE_RS, "Insta360 OneRS")]:
            with self.subTest(name=name):
                source = make(field)
                self.assertEqual(model(source), name)
                self.assertEqual(as_x5(source), make(X5))
                self.assertEqual(model(source), name)

    def test_other_models_are_read_only(self):
        for name in ("Insta360 X5", "Insta360 X2", "Other camera"):
            source = trailer(record(b"\x12" + bytes([len(name)]) + name.encode()))
            self.assertEqual(model(source), name)
            with self.assertRaises(ValueError):
                as_x5(source)

    def test_malformed_or_unsupported(self):
        valid = trailer(record(X3))
        invalid = [
            b"", valid[:-1], valid[:-1] + b"!", b"!" + valid,
            trailer(record(X3), 2), trailer(b""), trailer(b"x" + record(X3)),
            trailer(record(X3) + record(b"", 0, 0)), trailer(record(X3, 0)),
            trailer(record(X3) * 2), trailer(record(X3, 0, 2)),
            trailer(struct.pack("<BBI", 0, 9, 2**32-1) + record(X3)),
        ]
        for bad in (b"", X3 * 2, b"\x12\x00", b"\x12\x01\xff", b"\x12\x08ab",
                    b"\x10\x01", X3 + b"\x00", X3 + b"\x19abc", X3 + b"\x1dabc",
                    X3 + b"\x1b", X3 + b"\x80", X3 + b"\x08" + b"\xff" * 9 + b"\x02"):
            invalid.append(trailer(record(bad)))
        for i, source in enumerate(invalid):
            with self.subTest(case=i):
                self.assertEqual(model(source), "Unknown")
                with self.assertRaises(ValueError):
                    as_x5(source)
