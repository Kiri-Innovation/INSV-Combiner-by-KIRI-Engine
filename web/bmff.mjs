// ISO BMFF helpers. Keep only indexes in memory. File positions are Numbers
// only after a safe-integer check, and 64-bit time fields stay as BigInts.
const MAGIC = new TextEncoder().encode('8db42d694ccc418790edff439fe026bf')
const HANDLERS = new Set(['vide', 'soun', 'text', 'sbtl', 'subt', 'meta'])
const PADDING = new Set(['free', 'skip', 'wide'])
export const MIB = 1024 * 1024
export const MAX_INDEX = 256 * MIB
const MAX_SAMPLES = 10_000_000

export function check(condition, message = 'The file is damaged or unsupported. Choose the original, unedited INSV files.') {
  if (!condition) throw new Error(message)
}

export function safePosition(value) {
  const n = Number(value)
  check(Number.isSafeInteger(n) && n >= 0, 'A file offset exceeds the safe range for this browser.')
  return n
}

export function view(data) {
  return new DataView(data.buffer, data.byteOffset, data.byteLength)
}

export function u32(data, at) {
  check(data.length >= at + 4)
  return view(data).getUint32(at)
}

function fourcc(data, at) {
  check(data.length >= at + 4)
  return String.fromCharCode(data[at], data[at + 1], data[at + 2], data[at + 3])
}

export function equal(a, b) {
  if (a.length !== b.length) return false
  let i = 0
  if (a.length >= 64 && (a.byteOffset | b.byteOffset) % 4 === 0) {
    const words = Math.floor(a.length / 4)
    const x = new Uint32Array(a.buffer, a.byteOffset, words)
    const y = new Uint32Array(b.buffer, b.byteOffset, words)
    for (let j = 0; j < words; j++) if (x[j] !== y[j]) return false
    i = words * 4
  }
  for (; i < a.length; i++) if (a[i] !== b[i]) return false
  return true
}

export async function read(file, from, to) {
  check(0 <= from && from <= to && to <= file.size && to - from <= MAX_INDEX)
  let data
  try {
    data = new Uint8Array(await file.slice(from, to).arrayBuffer())
  } catch {
    throw new Error('Could not read the file. Check that it has not moved and that the browser has enough memory.')
  }
  check(data.length === to - from, 'The file read was incomplete. Select the originals again.')
  return data
}

export function boxHeader(type, size, extended = false) {
  const header = new Uint8Array(extended ? 16 : 8)
  const dest = view(header)
  check(safePosition(size) >= header.length && (extended || size <= 0xffffffff))
  dest.setUint32(0, extended ? 1 : size)
  header.set(new TextEncoder().encode(type), 4)
  if (extended) dest.setBigUint64(8, BigInt(size))
  return header
}

// Nested boxes use 32-bit headers in supported camera recordings. Retain
// subarray views so shift() can relocate a track without re-encoding fields.
export function* children(parent) {
  let count = 0
  for (let pos = 8; pos < parent.length;) {
    const size = u32(parent, pos)
    check(++count <= 65_536 && size >= 8 && size <= parent.length - pos)
    yield [fourcc(parent, pos + 4), parent.subarray(pos, pos + size)]
    pos += size
  }
}

export function child(parent, name, optional = false) {
  let found
  for (const [kind, box] of children(parent)) {
    if (kind === name) {
      check(!found, 'The file contains duplicate ' + name + ' boxes.')
      found = box
    }
  }
  check(found || optional, 'The file is missing the ' + name + ' box.')
  return found
}

function parseTrack(raw) {
  check(!child(raw, 'tref', true), 'This recording links tracks by ID and cannot be combined safely.')
  const mdia = child(raw, 'mdia')
  const kind = fourcc(child(mdia, 'hdlr'), 16)
  check(HANDLERS.has(kind), 'This recording contains an unsupported track type.')
  const tkhd = child(raw, 'tkhd')
  check((tkhd[8] === 0 || tkhd[8] === 1) && tkhd.length >= (tkhd[8] ? 44 : 32))
  const id = u32(tkhd, tkhd[8] ? 28 : 20)
  const minf = child(mdia, 'minf')
  const stbl = child(minf, 'stbl')
  const table = new Map()
  for (const [name, box] of children(stbl)) {
    // There can be multiple sample grouping boxes. Only the tables that
    // affect sample lookup or timing must be unambiguous.
    if (!['stco', 'co64', 'stsz', 'stsc', 'stsd', 'stts', 'ctts'].includes(name)) continue
    check(!table.has(name), 'The file contains duplicate ' + name + ' sample tables.')
    check(box[8] === 0 || (name === 'ctts' && box[8] === 1),
      'This version of the ' + name + ' sample table is unsupported.')
    table.set(name, box)
  }
  check(table.has('stco') !== table.has('co64'), 'The media chunk offsets are missing or conflicting.')
  const co = table.get('co64') || table.get('stco')
  const step = table.has('co64') ? 8 : 4
  const stsz = table.get('stsz')
  const stsc = table.get('stsc')
  check(stsz && stsc && table.has('stsd') && table.has('stts'), 'The file is missing a required sample table.')
  const fixed = u32(stsz, 12)
  const count = u32(stsz, 16)
  const chunks = u32(co, 12)
  const rules = u32(stsc, 12)
  check(count > 0 && count <= MAX_SAMPLES && stsz.length === 20 + (fixed ? 0 : 4 * count))
  check(chunks > 0 && chunks <= count && co.length === 16 + step * chunks)
  check(rules > 0 && rules <= chunks && stsc.length === 16 + 12 * rules && u32(stsc, 16) === 1)
  return {raw, kind, tkhd, id, mdia, minf, stbl, table, co, step, stsz, stsc, fixed, count, chunks}
}

export async function readSource(file, combined = false) {
  check(safePosition(file.size) >= 72, 'The file is empty or incomplete. Choose an original INSV file.')
  const footer = await read(file, file.size - 40, file.size)
  let end = file.size
  if (equal(footer.subarray(8), MAGIC)) {
    const size = view(footer).getUint32(0, true)
    check(size >= 72 && size < end, 'The Insta360 camera trailer has an invalid length.')
    check(size <= MAX_INDEX, 'Camera metadata exceeds 256 MiB. Use the desktop app.')
    end -= size
  }

  let ftyp, moov, lo, hi
  const unsupported = 'Unsupported container layout. Choose both unedited files from one recording.'
  let parts = 0
  for (let pos = 0; pos < end;) {
    check(++parts <= 4096 && end - pos >= 8, unsupported)
    const header = await read(file, pos, Math.min(end, pos + 16))
    const kind = fourcc(header, 4)
    const size32 = u32(header, 0)
    const head = size32 === 1 ? 16 : 8
    check(header.length >= head, unsupported)
    const size = head === 16 ? safePosition(view(header).getBigUint64(8)) : size32
    check(size >= head && size <= end - pos, unsupported)
    if (!pos) {
      check(kind === 'ftyp' && size <= MIB, unsupported)
      ftyp = await read(file, pos, pos + size)
    } else if (kind === 'mdat') {
      check(lo === undefined, unsupported)
      lo = pos + head
      hi = pos + size
    } else if (kind === 'moov') {
      check(!moov && head === 8, unsupported)
      check(size < MAX_INDEX, 'The recording index is too large. Use the desktop app.')
      moov = await read(file, pos, pos + size)
    } else {
      check(PADDING.has(kind), unsupported)
    }
    pos += size
  }
  check(ftyp && moov && lo < hi, unsupported)
  const ordered = []
  const tracks = new Map()
  const ids = new Set()
  let videoCount = 0
  for (const [kind, box] of children(moov)) {
    if (kind !== 'trak') continue
    const track = parseTrack(box)
    check(track.id > 0 && !ids.has(track.id), 'The recording contains duplicate or invalid track IDs.')
    ids.add(track.id)
    if (track.kind === 'vide') {
      check(++videoCount <= (combined ? 2 : 1), 'This file already contains multiple video tracks. Choose the uncombined originals.')
    } else {
      check(!tracks.has(track.kind), 'Duplicate auxiliary tracks prevent a safe merge.')
    }
    ordered.push(track)
    if (!tracks.has(track.kind)) tracks.set(track.kind, track)
  }
  check(videoCount === (combined ? 2 : 1), 'The recording is missing a video track.')
  return {file, end, ftyp, moov, lo, hi, tracks, ordered, video: tracks.get('vide')}
}

export function* offsets({co, step}) {
  const data = view(co)
  for (let pos = 16; pos < co.length; pos += step) {
    yield step === 8 ? safePosition(data.getBigUint64(pos)) : data.getUint32(pos)
  }
}

// Locate the last run whose start does not exceed pos (bisect_right - 1).
export function runIndex(starts, pos) {
  let low = 0, high = starts.length
  while (low < high) {
    const mid = Math.floor((low + high) / 2)
    if (starts[mid] <= pos) low = mid + 1
    else high = mid
  }
  return low - 1
}

export function* samples(source, track, starts) {
  const {stsc, stsz, fixed, count} = track
  const rules = view(stsc)
  const sizes = view(stsz)
  let rule = 16, index = 0, number = 0
  let previousEnd = source.lo
  for (let pos of offsets(track)) {
    number++
    if (rule + 12 < stsc.length && rules.getUint32(rule + 12) === number) rule += 12
    const n = rules.getUint32(rule + 4)
    check(n && index + n <= count && rules.getUint32(rule + 8) === 1)
    check(pos >= source.lo && pos < source.hi, 'A chunk points outside the media data.')
    check(pos >= previousEnd, 'Chunks in a track overlap or are out of order. Choose the original camera files.')
    const boundary = starts ? starts[runIndex(starts, pos) + 1] ?? source.hi : source.hi
    for (let j = 0; j < n; j++) {
      const length = fixed || sizes.getUint32(20 + index * 4)
      check(length > 0 && length <= source.hi - pos, 'A sample is incomplete or extends past the media data.')
      check(length <= boundary - pos, 'A media chunk crosses an interleave boundary and cannot be combined safely.')
      yield {pos, length}
      pos += length
      index++
    }
    previousEnd = pos
  }
  check(index === count && rule + 12 === stsc.length, 'The sample count does not match the chunk index.')
}

// Replace just the offset table, its enclosing sizes and the track ID. All
// codec, timing and unknown boxes (including their original order) survive.
export function shift(track, relocate, id) {
  const {raw, mdia, minf, stbl, tkhd, co, chunks} = track
  const at = co.byteOffset - raw.byteOffset
  const length = 16 + 8 * chunks
  const growth = length - co.length
  check(raw.length + growth < MAX_INDEX && id > 0 && id <= 0xffffffff)
  const out = new Uint8Array(raw.length + growth)
  const dest = view(out)
  out.set(raw.subarray(0, at), 0)
  out.set(boxHeader('co64', length), at)
  out.set(co.subarray(8, 16), at + 8)
  let pos = at + 16
  for (const original of offsets(track)) {
    dest.setBigUint64(pos, BigInt(safePosition(relocate(original))))
    pos += 8
  }
  out.set(raw.subarray(at + co.length), pos)
  for (const parent of [raw, mdia, minf, stbl]) {
    dest.setUint32(parent.byteOffset - raw.byteOffset, parent.length + growth)
  }
  const tk = tkhd.byteOffset - raw.byteOffset
  dest.setUint32(tk + (tk > at ? growth : 0) + (tkhd[8] ? 28 : 20), id)
  return out
}
