"""Lossless dual-file Insta360 remuxer. No codec or platform dependencies."""
import hashlib
import mmap
import os
from pathlib import Path
import re
import shutil
import struct
import tempfile
from bisect import bisect_right
from itertools import zip_longest
from contextlib import ExitStack

MAGIC = b"8db42d694ccc418790edff439fe026bf"
NAME = re.compile(r"(.+)_(00|10)_(\d+)\.insv", re.I)
BLOCK = 4 << 20


def require(ok, reason="Unsupported or damaged camera file. Choose the original INSV pair."):
    if not ok:
        raise ValueError(reason)


def pair(paths):
    paths = [Path(p) for p in paths]
    require(len(paths) in (1, 2), "Choose one recording at a time.")
    m = NAME.fullmatch(paths[0].name)
    require(m, "Choose an original _00_ or _10_ INSV file.")
    a, b = (paths[0].with_name(m[1] + "_" + lens + paths[0].name[m.end(2):])
            for lens in ("00", "10"))
    if len(paths) == 2:
        require(set(paths) == {a, b}, "Choose matching _00_ and _10_ files from the same folder.")
    for p in (a, b):
        require(p.is_file(), f"Missing {p.name}. Keep both lens files together.")
    require(not a.samefile(b), "Both paths point to the same file.")
    return a, b


def u32(buf, at):
    return struct.unpack_from(">I", buf, at)[0]


def box(kind, data):
    return struct.pack(">I4s", len(data)+8, kind) + data


def boxes(buf, start=8, end=None):
    end = len(buf) if end is None else end
    while start < end:
        require(start+8 <= end)
        size = u32(buf, start)
        head = 16 if size == 1 else 8
        if head == 16:
            require(start+16 <= end)
            size = struct.unpack_from(">Q", buf, start+8)[0]
        require(head <= size <= end-start)
        yield buf[start+4:start+8], start, start+head, start+size
        start += size


def children(data):
    for kind, start, payload, end in boxes(data):
        require(payload == start+8)
        yield kind, data[start:end]


def get(data, *keys):
    for key in keys:
        matches = [item for k, item in children(data) if k == key]
        require(len(matches) == 1)
        data = matches[0]
    return data


def indexed(track):
    return {k: v for k, v in children(get(track, b'mdia', b'minf', b'stbl'))}


def offsets(table):
    require((b'co64' in table) != (b'stco' in table))
    co = table.get(b'co64', table.get(b'stco'))
    fmt = '>Q' if co[4:8] == b'co64' else '>I'
    require(len(co) == 16 + u32(co,12)*struct.calcsize(fmt))
    return [x for x, in struct.iter_unpack(fmt, co[16:])]


def samples(track, bounds):
    t = indexed(track)
    chunks = offsets(t)
    sz, sc = t[b'stsz'], t[b'stsc']
    fixed, count = struct.unpack_from('>II', sz, 12)
    require(0 < count <= 10000000 and len(sz) == 20 + (0 if fixed else 4*count))
    require(len(sc) == 16 + 12*u32(sc,12) and u32(sc,16) == 1)
    rules = list(struct.iter_unpack('>III', sc[16:]))
    idx = r = 0
    for number, pos in enumerate(chunks, 1):
        if r+1 < len(rules) and number == rules[r+1][0]:
            r += 1
        n = rules[r][1]
        require(n and idx+n <= count and pos >= bounds[0])
        for _ in range(n):
            length = fixed or u32(sz,20+4*idx)
            require(length and pos+length <= bounds[1])
            yield pos, length
            pos += length
            idx += 1
    require(idx == count and r+1 == len(rules))


def shift(track, relocate, new_id=None):
    def rewrite(data):
        items = []
        for kind, value in children(data):
            if kind in (b'mdia', b'minf', b'stbl'):
                value = rewrite(value)
            elif kind == b'tkhd' and new_id:
                at = 28 if value[8] else 20
                value = value[:at] + struct.pack(">I", new_id) + value[at+4:]
            elif kind in (b'co64', b'stco'):
                nums = offsets({kind:value})
                value = box(b'co64', value[8:16] + b''.join(struct.pack('>Q', relocate(x)) for x in nums))
            items.append(value)
        return box(data[4:8], b''.join(items))
    return rewrite(track)


class Source:
    allowed_handlers = (b'vide', b'soun', b'text', b'sbtl', b'subt', b'meta')
    def __init__(self, buf, *, combined=False):
        self.buf = buf
        end = len(buf)
        if buf[-32:] == MAGIC:
            size = struct.unpack_from("<I", buf, end-40)[0]
            require(72 <= size < end)
            end -= size
        self.end = end
        parts = list(boxes(buf, 0, end))
        kinds = [x[0] for x in parts]
        require(kinds[0] == b'ftyp' and kinds.count(b'mdat') == kinds.count(b'moov') == 1
                and set(kinds) <= {b'ftyp', b'mdat', b'moov', b'free', b'skip', b'wide'},
                "Unsupported container layout. Use an unedited split camera recording.")
        self.ftyp = buf[:parts[0][3]]
        for k, start, payload, stop in parts:
            if k == b'mdat':
                self.lo, self.hi = payload, stop
            if k == b'moov':
                require(stop-start < 256 << 20 and payload == start+8)
                self.moov = buf[start:stop]
        self.tracks = {}
        self.ordered = []
        for k, item in children(self.moov):
            if k == b'trak':
                h = get(item,b'mdia',b'hdlr')[16:20]
                require(h in self.allowed_handlers,
                        f"Unsupported track type {h!r}. No tracks have been discarded.")
                require(not any(k==b'tref' for k,_ in children(item)),
                        "This recording links tracks by ID. It cannot be safely combined.")
                if h == b'vide' and not combined:
                    require(h not in self.tracks, "This file already contains both video tracks.")
                else:
                    require(h == b'vide' or h not in self.tracks,
                            f"Multiple {h.decode()} tracks in one file are unsupported.")
                self.ordered.append((h,item))
                self.tracks.setdefault(h,item)
        require(b'vide' in self.tracks, "A lens file is missing its video track.")
        self.video = self.tracks[b'vide']
        self.audio = self.tracks.get(b'soun')
        self.length = self.hi-self.lo

    def sample_list(self, track):
        return samples(track, (self.lo, self.hi))

    def runs(self):
        # Only cut between whole chunks, keeping all gaps and unreferenced bytes.
        starts = [self.lo]
        for pos in offsets(indexed(self.video)):
            if pos - starts[-1] >= 1024*1024:
                starts.append(pos)
        for track in self.tracks.values():
            chunks = set(offsets(indexed(track)))
            chunk = None
            for pos, length in self.sample_list(track):
                if pos in chunks:
                    chunk = bisect_right(starts, pos)
                require(bisect_right(starts, pos+length-1) == chunk,
                        "Overlapping media chunks are not supported.")
        return list(zip(starts, starts[1:]+[self.hi]))


def interleave(a, b, start):
    runs = [a.runs(), b.runs()]
    pieces, index = [], [[], []]
    for row in zip_longest(*runs):
        for lens, span in enumerate(row):
            if span:
                lo, hi = span
                index[lens].append((lo, start-lo))
                pieces.append(((a,b)[lens].buf, lo, hi))
                start += hi-lo

    def mapper(entries):
        keys, deltas = zip(*entries)
        return lambda pos: pos + deltas[bisect_right(keys,pos)-1]

    info = struct.pack('>II', len(runs[0]), len(runs[1]))
    info += b''.join(struct.pack('>Q', hi-lo) for group in runs for lo,hi in group)
    return pieces, mapper(index[0]), mapper(index[1]), info


def read_source(stack, path):
    f = stack.enter_context(path.open('rb'))
    require(os.fstat(f.fileno()).st_size >= 72, f"{path.name} is empty or truncated.")
    try:
        return Source(stack.enter_context(mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)))
    except (ValueError, IndexError, KeyError, struct.error, OverflowError) as e:
        raise ValueError(f"{path.name}\n{e}") from e


def inspect_pair(paths):
    """Fast header inspection for the UI. Full media validation happens on save."""
    from camera_info import model
    from timing import track_info
    with ExitStack() as stack:
        a,b = [read_source(stack,p) for p in pair(paths)]
        require(a.end < len(a.buf), "The _00_ file is missing its Insta360 camera data.")
        try:
            name = model(a.buf[a.end:])
            w,h,fps,duration,count = track_info(a.video)
            w2,h2,fps2,duration2,count2 = track_info(b.video)
            require((w,h)==(w2,h2) and abs(fps-fps2)<0.01,
                    "Resolution or frame rate differs between lenses. Check the recording pair.")
            return name,w,h,fps,max(duration,duration2),(count,count2)
        except (struct.error, IndexError, KeyError, ArithmeticError) as e:
            raise ValueError("Could not read the video settings. Check both original files.") from e


def track_id(t):
    h = get(t,b'tkhd')
    return u32(h,28 if h[8] else 20)


def movie_duration(header):
    return struct.unpack_from('>Q',header,32)[0] if header[8] else u32(header,24)


def layout(a, b, check, studio=False):
    from camera_info import as_x5
    from timing import validate_pair
    require(a.end < len(a.buf), "No Insta360 camera trailer found in the _00_ file.")
    require(b.end == len(b.buf) or b.buf[b.end:] == a.buf[a.end:],
            "Two different camera trailers found. This version cannot safely merge them.")
    trailer = as_x5(a.buf[a.end:]) if studio else (a.buf,a.end,len(a.buf))
    require(a.ftyp == b.ftyp, "The lens files have different container formats.")
    choices = validate_pair(a,b,check)
    check()
    header = a.ftyp + struct.pack('>I4sQ', 1,b'mdat',16+a.length+b.length)
    media, da, db, runs = interleave(a,b,len(header))
    ids = [track_id(t) for t in a.tracks.values()]
    require(len(set(ids))==len(ids) and min(ids)>0, "Invalid track identifiers in lens 00.")
    new_id = max(ids)+1
    # Keep original IDs on primary tracks and the full duration of the longer file.
    mapping = [(b'vide',a,a.video,da,track_id(a.video)), (b'vide',b,b.video,db,new_id)]
    for kind in dict.fromkeys([*a.tracks,*b.tracks]):
        if kind == b'vide':
            continue
        source,relocate = ((a,da),(b,db))[choices[kind]]
        if kind in a.tracks:
            tid = track_id(a.tracks[kind])
        else:
            new_id += 1
            tid = new_id
        mapping.append((kind,source,source.tracks[kind],relocate,tid))
    movie = []
    for k,v in children(a.moov):
        if k == b'mvhd':
            other = get(b.moov,b'mvhd')
            if movie_duration(other)>movie_duration(v):
                v = other
            v = v[:-4] + struct.pack('>I', new_id+1)
        if k != b'trak':
            movie.append(v)
    for _,_,track,relocate,tid in mapping:
        movie.append(shift(track,relocate,tid))
    # Keep both original container indexes, private fields and padding, even
    # when only one copy of a field is representable in the active movie.
    ranges = [(s.buf, i, j) for s in (a,b) for i,j in ((0,s.lo),(s.hi,s.end))]
    sizes = [j-i for _,i,j in ranges]
    info = struct.pack('>8s4Q',b'KIRIrun1',*sizes) + runs
    archive = struct.pack('>I4sQ',1,b'free',16+len(info)+sum(sizes)) + info
    parts = [header,*media,archive,*ranges,box(b'moov',b''.join(movie)),trailer]
    return parts,mapping


def verify_streams(buf, mapping, trailer, check, progress):
    """Read the written index afresh and compare every encoded packet to its source."""
    out = Source(buf,combined=True)
    expected = trailer if isinstance(trailer,bytes) else trailer[0][trailer[1]:trailer[2]]
    require(buf[out.end:]==expected,"Saved camera metadata failed verification.")
    require(len(out.ordered)==len(mapping),"The number of saved tracks changed.")
    for i,((handler,source,track,_,tid),(kind,saved)) in enumerate(zip(mapping,out.ordered)):
        name = ('Lens 00','Lens 10')[i] if i<2 else handler.decode()
        error = f"{name} did not match the original. No output was saved."
        require(handler==kind and track_id(saved)==tid,error)
        # Apart from relocated chunks and new IDs, all timing and codec data must match.
        require(shift(track,lambda x:0,tid)==shift(saved,lambda x:0,tid),error)
        total = u32(indexed(track)[b'stsz'],16)
        pairs = zip_longest(source.sample_list(track),out.sample_list(saved))
        for j,(x,y) in enumerate(pairs):
            check()
            require(x and y and x[1]==y[1],error)
            for z in range(0,x[1],BLOCK):
                check()
                n=min(BLOCK,x[1]-z)
                require(source.buf[x[0]+z:x[0]+z+n] == buf[y[0]+z:y[0]+z+n],error)
            if j%128==0 or j+1==total:
                progress(.74+.26*(i+(j+1)/total)/len(mapping),"Checking each encoded stream")


def combine(paths, destination, progress=lambda fraction,message:None, cancelled=lambda:False, *, studio=False):
    dest = Path(destination)
    a,b = pair(paths)
    require(dest.suffix.lower() == '.insv', "Save the recording with the .insv extension.")
    if dest.exists():
        raise FileExistsError("That file already exists. Choose another name or folder.")

    def check():
        if cancelled():
            raise InterruptedError("Cancelled")

    check()
    progress(0, "Checking the lens pair")
    with ExitStack() as stack:
        try:
            parts,mapping = layout(read_source(stack,a), read_source(stack,b), check, studio)
        except (struct.error, IndexError, KeyError, OverflowError) as e:
            raise ValueError("Invalid camera data. Use the original pair.") from e
        size = sum(len(p) if isinstance(p,bytes) else p[2]-p[1] for p in parts)
        dest.parent.mkdir(parents=True,exist_ok=True)
        if shutil.disk_usage(dest.parent).free < size:
            raise OSError(f"Choose a drive with at least {size/1e9:.2f} GB free.")
        tmp = tempfile.NamedTemporaryFile(prefix='.kiri-',suffix='.part',dir=dest.parent,delete=False)
        path = Path(tmp.name)
        try:
            expected = hashlib.sha256()
            with tmp:
                for part in parts:
                    data,i,j = (part,0,len(part)) if isinstance(part,bytes) else part
                    while i < j:
                        check()
                        chunk = data[i:min(i+BLOCK,j)]
                        expected.update(chunk)
                        tmp.write(chunk)
                        i += len(chunk)
                        progress(.48*tmp.tell()/size, "Copying both lenses")
                tmp.flush()
                os.fsync(tmp.fileno())
            actual = hashlib.sha256()
            with path.open('rb') as result:
                while chunk := result.read(BLOCK):
                    check()
                    actual.update(chunk)
                    progress(.48+.26*result.tell()/size, "Verifying the saved file")
            require(actual.digest() == expected.digest(), "Verification failed. Try another drive.")
            with path.open('rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as buf:
                verify_streams(buf,mapping,parts[-1],check,progress)
            check()
            if os.name == "nt":
                path.rename(dest)  # Windows refuses to replace existing files.
            else:
                os.link(path,dest)
            return dest
        finally:
            path.unlink(missing_ok=True)
