"""Read ISO BMFF timing tables and validate split Insta360 recordings."""

from itertools import chain, repeat, zip_longest
import struct


MISMATCH = "The lens files have different timing or camera settings. Check the recording pair."
INVALID = "A track has invalid timing data. Choose the original camera files."


def _header(data):
    """Return creation time, timescale and duration from mvhd or mdhd."""
    from combiner import require
    require(data[8] in (0, 1), INVALID)
    created, _, scale, duration = struct.unpack_from(">QQIQ" if data[8] else ">4I", data, 12)
    require(scale and duration, INVALID)
    return created, scale, duration


def _edits(track):
    # The final edit may extend to cover extra tail packets. All earlier
    # edits (including any initial silence), start offsets and rates must match.
    from combiner import children, get, require, u32
    if not any(k == b"edts" for k, _ in children(track)):
        return (), None
    elst = get(track, b"edts", b"elst")
    require(elst[8] in (0, 1), INVALID)
    fmt = ">QqI" if elst[8] else ">IiI"
    count = u32(elst, 12)
    require(0 < count <= 1024 and len(elst) == 16 + count * struct.calcsize(fmt), INVALID)
    rows = list(struct.iter_unpack(fmt, elst[16:]))
    require(rows[-1][1] >= 0 and all(rate == 65536 for _, _, rate in rows), INVALID)
    return (rows[:-1], rows[-1][1:]), rows[-1][0]


def _runs(table, count, composition=False):
    from combiner import require, u32
    if table is None:
        return [(count, 0)]
    require(table[8] == 0 or (composition and table[8] == 1), INVALID)
    require(len(table) == 16 + 8 * u32(table, 12), INVALID)
    rows = list(struct.iter_unpack(">Ii" if table[8] else ">II", table[16:]))
    require(sum(n for n, _ in rows) == count and
            all(n and (composition or delta) for n, delta in rows), INVALID)
    return rows


class _Timing:
    def __init__(self, track):
        from combiner import get, indexed, require, u32
        self.created, self.scale, self.duration = _header(get(track, b"mdia", b"mdhd"))
        table = indexed(track)
        self.count = u32(table[b"stsz"], 16)
        require(0 < self.count <= 10_000_000, INVALID)
        self.deltas = _runs(table[b"stts"], self.count)
        self.offsets = _runs(table.get(b"ctts"), self.count, True)
        require(sum(n * d for n, d in self.deltas) == self.duration, INVALID)
        self.edits, self.last_edit = _edits(track)
        tk = get(track, b"tkhd")
        require(tk[8] in (0, 1), INVALID)
        self.track_duration = struct.unpack_from(">Q", tk, 36)[0] if tk[8] else u32(tk, 28)
        self.display = tk[-8:]
        self.desc = table[b"stsd"]
        require(u32(self.desc, 12) == 1, INVALID)

    def timestamps(self):
        # Equal per-sample deltas and offsets imply equal DTS and PTS at
        # every shared sample, even with different run-length encodings.
        def expand(rows):
            return chain.from_iterable(repeat(value, n) for n, value in rows)
        return zip(expand(self.deltas), expand(self.offsets))


def track_info(track):
    """Return encoded width, height, mean FPS, seconds and video sample count."""
    from combiner import require
    t = _Timing(track)
    width, height = struct.unpack_from(">HH", t.desc, 48)
    require(width and height, INVALID)
    return width, height, t.count * t.scale / t.duration, t.duration / t.scale, t.count


def _compatible(x, y, movie_scale, video):
    from combiner import require
    require((x.created, x.scale, x.edits, x.display) ==
            (y.created, y.scale, y.edits, y.display), MISMATCH)
    if video:
        require(x.desc[20:24] == y.desc[20:24] and x.desc[48:52] == y.desc[48:52]
                and abs(x.count - y.count) <= 1, MISMATCH)
        # An extra final frame should be no longer than a normal frame.
        shorter = x if x.count <= y.count else y
        require(abs(x.duration - y.duration) <= max(d for _, d in shorter.deltas), MISMATCH)
    else:
        require(x.desc == y.desc and 10 * abs(x.duration - y.duration) <= x.scale, MISMATCH)
    # Track and edit durations are expressed in movie ticks. Accept one
    # tick of rounding in converting the media time to the movie timescale.
    delta = (x.duration - y.duration) * movie_scale
    for a, b in ((x.track_duration, y.track_duration), (x.last_edit, y.last_edit)):
        if a is not None:
            require(abs((a - b) * x.scale - delta) <= x.scale, MISMATCH)


def validate_pair(a, b, check):
    """Validate all sample ranges, selecting the longest copy of each shared track."""
    from combiner import get, require
    check()
    created, scale, duration = _header(get(a.moov, b"mvhd"))
    other_created, other_scale, other_duration = _header(get(b.moov, b"mvhd"))
    require(a.ftyp == b.ftyp and (created, scale) == (other_created, other_scale)
            and 10 * abs(duration - other_duration) <= scale, MISMATCH)
    choices = {}
    different_video = False
    for handler in dict.fromkeys((*a.tracks, *b.tracks)):
        video = handler == b"vide"
        left, right = a.tracks.get(handler), b.tracks.get(handler)
        if left is None or right is None:
            require(not video, MISMATCH)
            index = int(left is None)
            track = (left, right)[index]
            _Timing(track)
            for _ in (a, b)[index].sample_list(track):
                check()
            choices[handler] = index
            continue
        x, y = _Timing(left), _Timing(right)
        _compatible(x, y, scale, video)
        packets = zip_longest(a.sample_list(left), b.sample_list(right))
        times = zip_longest(x.timestamps(), y.timestamps())
        for (p, q), (tx, ty) in zip(packets, times, strict=True):
            check()
            if p is None or q is None:
                continue
            require(tx == ty, MISMATCH)
            if video and different_video:
                continue
            equal = p[1] == q[1] and a.buf[p[0]:sum(p)] == b.buf[q[0]:sum(q)]
            if video:
                different_video = not equal
            else:
                require(equal, "The audio or metadata tracks differ. Choose a matching lens pair.")
        if not video:
            choices[handler] = int(y.count > x.count)
    require(different_video, "Both files contain the same lens video.")
    return choices
