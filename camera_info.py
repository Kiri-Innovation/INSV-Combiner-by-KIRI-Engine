"""Read and narrowly edit the camera model in sequential Insta360 v3 trailers."""

import struct


_MAGIC = b"8db42d694ccc418790edff439fe026bf"
_X5 = b"Insta360 X5"
_SUPPORTED = {"Insta360 X3", "Insta360 OneRS"}


def _varint(data, pos, end):
    value = 0
    for shift in range(0, 70, 7):
        if pos >= end or (shift == 63 and data[pos] > 1):
            raise ValueError("Invalid camera metadata varint.")
        byte = data[pos]
        pos += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, pos
    raise ValueError("Invalid camera metadata varint.")


def _model_field(data, start, end):
    """Locate ExtraMetadata.camera_type (field 2), skipping all opaque values."""
    found = None
    pos = start
    while pos < end:
        key, pos = _varint(data, pos, end)
        tag, wire = divmod(key, 8)
        if not 0 < tag < (1 << 29) or (tag == 2 and wire != 2):
            raise ValueError("Invalid camera metadata field.")
        if wire == 0:
            _, pos = _varint(data, pos, end)
        elif wire in (1, 5):
            pos += 8 if wire == 1 else 4
        elif wire == 2:
            length_pos = pos
            size, pos = _varint(data, pos, end)
            if size > end - pos:
                raise ValueError("Truncated camera metadata field.")
            if tag == 2:
                if found is not None or not size:
                    raise ValueError("Ambiguous or empty camera model.")
                found = data[pos:pos+size].decode("utf-8"), length_pos, pos + size
            pos += size
        else:
            raise ValueError("Unsupported camera metadata wire type.")
        if pos > end:
            raise ValueError("Truncated camera metadata field.")
    if found is None:
        raise ValueError("Missing camera model.")
    return found


def _locate(trailer):
    if len(trailer) < 72 or trailer[-32:] != _MAGIC:
        raise ValueError("Invalid Insta360 camera trailer.")
    size, version = struct.unpack_from("<II", trailer, len(trailer) - 40)
    if size != len(trailer) or version != 3:
        raise ValueError("Expected an intact version 3 camera trailer.")
    # Each sequential record ends with its format, ID and payload size.
    end = len(trailer) - 72
    metadata = None
    while end:
        if end < 6:
            raise ValueError("Truncated camera record header.")
        fmt, rid, n = struct.unpack_from("<BBI", trailer, end - 6)
        start = end - 6 - n
        if rid == 0 or start < 0:
            raise ValueError("Expected sequential camera records with valid sizes.")
        if rid == 1:
            if fmt != 1 or metadata is not None:
                raise ValueError("Unsupported or duplicate camera metadata record.")
            metadata = start, end - 6
        end = start
    if metadata is None:
        raise ValueError("Missing camera metadata record.")
    return _model_field(trailer, *metadata), metadata


def model(trailer: bytes) -> str:
    """Best-effort identification. Unknown layouts can still be copied unchanged."""
    try:
        field, _ = _locate(trailer)
        return field[0]
    except ValueError:
        return "Unknown"


def as_x5(trailer: bytes) -> bytes:
    """Return a Studio compatibility copy with only the model and lengths updated."""
    (name, first, last), (start, end) = _locate(trailer)
    if name not in _SUPPORTED:
        raise ValueError("Studio compatibility only supports Insta360 X3 and ONE RS.")
    # The new string length fits in one protobuf varint byte. Keep the original
    # field key, surrounding fields, all other records and footer bytes intact.
    replacement = bytes([len(_X5)]) + _X5
    delta = len(replacement) - (last - first)
    result = bytearray(trailer)
    result[first:last] = replacement
    struct.pack_into("<I", result, end + delta + 2, end - start + delta)
    struct.pack_into("<I", result, len(result) - 40, len(result))
    return bytes(result)
