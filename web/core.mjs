// Browser port of combiner.py. Media is represented by immutable Blob ranges
// throughout. Only the active movie index and camera trailer need rewriting.
import {
  MIB, MAX_INDEX, check, safePosition, view, equal, read, boxHeader,
  children, readSource, offsets, runIndex, samples, shift,
} from './bmff.mjs'
import {movieTiming, timing, videoInfo, compatible} from './timing.mjs'
import {model, asX5} from './camera.mjs'

const BLOCK = 4 * MIB

async function openPair(first, second) {
  const a = await readSource(first)
  check(a.end < first.size, 'The _00_ file is missing its Insta360 camera metadata.')
  const b = await readSource(second)
  check(first.size - a.end + a.moov.length + b.moov.length <= MAX_INDEX,
    'Camera metadata and recording indexes exceed 256 MiB in total. Use the desktop app.')
  const trailer = await read(first, a.end, first.size)
  if (b.end < second.size) {
    const conflict = 'The camera metadata differs between the two files. Check the lens pair.'
    check(second.size - b.end === trailer.length, conflict)
    for (let i = 0; i < trailer.length; i += BLOCK) {
      const copy = await read(second, b.end + i, Math.min(second.size, b.end + i + BLOCK))
      check(equal(trailer.subarray(i, i + BLOCK), copy), conflict)
    }
  }
  const left = timing(a.video)
  const right = timing(b.video)
  const x = videoInfo(left)
  const y = videoInfo(right)
  check(x.width === y.width && x.height === y.height && Math.abs(x.fps - y.fps) < 0.01,
    'The resolutions or frame rates differ. Check the lens pair.')
  const info = {...x, duration: Math.max(x.duration, y.duration), counts: [left.count, right.count]}
  return {a, b, trailer, left, right, info}
}

export async function inspectPair(a, b) {
  const {info, trailer} = await openPair(a, b)
  return {...info, camera: model(trailer)}
}

function runStarts(source) {
  const starts = [source.lo]
  for (const pos of offsets(source.video)) {
    check(pos >= source.lo && pos < source.hi, 'A video chunk points outside the media data.')
    if (pos - starts[starts.length - 1] >= MIB) {
      check(starts.length < 262_144, 'This recording has too many segments to interleave. Use the desktop app.')
      starts.push(pos)
    }
  }
  return starts
}

// Auxiliary packets may be tiny and scattered throughout mdat. Use read-ahead
// windows to avoid doing I/O per sample.
function windowReader(source) {
  let data, base
  return async (pos, length) => {
    if (!data || pos < base || pos + length > base + data.length) {
      data = await read(source.file, pos, Math.min(pos + BLOCK, source.hi))
      base = pos
    }
    return data.subarray(pos - base, pos - base + length)
  }
}

async function samePacket(a, b, x, y) {
  if (x.length !== y.length) return false
  for (let i = 0; i < x.length; i += BLOCK) {
    const n = Math.min(x.length - i, BLOCK)
    const [left, right] = await Promise.all([a(x.pos + i, n), b(y.pos + i, n)])
    if (!equal(left, right)) return false
  }
  return true
}

async function validate(pair, progress) {
  const {a, b, left, right} = pair
  check(equal(a.ftyp, b.ftyp), 'The lens files use different container formats.')
  const movie = movieTiming(a, b)
  const choices = new Map()
  const pending = []
  const kinds = new Set([...a.tracks.keys(), ...b.tracks.keys()])
  a.starts = runStarts(a)
  b.starts = runStarts(b)
  let total = 0
  for (const kind of kinds) {
    const x = a.tracks.get(kind)
    const y = b.tracks.get(kind)
    const video = kind === 'vide'
    const t = video ? left : x && timing(x)
    const u = video ? right : y && timing(y)
    if (x && y) compatible(t, u, movie.scale, video)
    if (!video) choices.set(kind, !x || (y && y.count > x.count) ? b : a)
    const xs = x && samples(a, x, a.starts)
    const ys = y && samples(b, y, b.starts)
    // Lens 10 may order its tracks differently from lens 00. A separate
    // window per track avoids repeatedly fetching alternating distant regions.
    pending.push({video, xs, ys, p: xs?.next().value, q: ys?.next().value, readB: windowReader(b)})
    total += Math.max(x?.count ?? 0, y?.count ?? 0)
  }

  const readA = windowReader(a)
  let different = false
  let done = 0
  while (pending.length) {
    // Walk the tracks together in lens 00 file order for sequential reads.
    let i = 0
    for (let j = 1; j < pending.length; j++) {
      if ((pending[j].p?.pos ?? Infinity) < (pending[i].p?.pos ?? Infinity)) i = j
    }
    const row = pending[i]
    if (row.p && row.q && !(row.video && different)) {
      const match = await samePacket(readA, row.readB, row.p, row.q)
      if (row.video) different = !match
      else check(match, 'The audio or auxiliary data differs. Check the lens pair.')
    }
    // Always exhaust both iterators, including unequal tails and single-sided
    // tracks, so every source sample range and chunk boundary is validated.
    if (row.p) row.p = row.xs.next().value
    if (row.q) row.q = row.ys.next().value
    if (!row.p && !row.q) pending.splice(i, 1)
    if (++done % 128 === 0 || done === total) progress(done / total)
  }
  check(different, 'Both files contain the same lens video. Choose one original from each lens.')
  return {movie, choices}
}

function interleave(a, b, start) {
  const media = []
  a.deltas = new Float64Array(a.starts.length)
  b.deltas = new Float64Array(b.starts.length)
  for (let i = 0; i < Math.max(a.starts.length, b.starts.length); i++) {
    for (const source of [a, b]) {
      if (i >= source.starts.length) continue
      const from = source.starts[i]
      const to = source.starts[i + 1] ?? source.hi
      source.deltas[i] = start - from
      media.push(source.file.slice(from, to))
      start = safePosition(start + (to - from))
    }
  }
  for (const s of [a, b]) {
    s.relocate = pos => pos + s.deltas[runIndex(s.starts, pos)]
  }
  return media
}

// Retain both cameras' original headers, indexes, private boxes and padding.
// Run lengths are grouped by lens, unlike the interleaved payload itself.
function archive(a, b) {
  const ranges = [a, b].flatMap(s => [s.file.slice(0, s.lo), s.file.slice(s.hi, s.end)])
  const info = new Uint8Array(48 + 8 * (a.starts.length + b.starts.length))
  const data = view(info)
  info.set(new TextEncoder().encode('KIRIrun1'))
  ranges.forEach((range, i) => data.setBigUint64(8 + 8 * i, BigInt(range.size)))
  data.setUint32(40, a.starts.length)
  data.setUint32(44, b.starts.length)
  let pos = 48
  for (const source of [a, b]) {
    source.starts.forEach((from, i) => {
      const to = source.starts[i + 1] ?? source.hi
      data.setBigUint64(pos, BigInt(to - from))
      pos += 8
    })
  }
  const size = ranges.reduce((total, range) => total + range.size, 16 + info.length)
  return [boxHeader('free', size, true), info, ...ranges]
}

function movieIndex(a, b, {movie, choices}) {
  const ids = a.ordered.map(t => t.id)
  let lastId = Math.max(...ids) + 1
  const mapping = [
    {source: a, track: a.video, id: a.video.id},
    {source: b, track: b.video, id: lastId},
  ]
  for (const [kind, source] of choices) {
    const id = a.tracks.get(kind)?.id ?? ++lastId
    mapping.push({source, track: source.tracks.get(kind), id})
  }
  check(lastId < 0xffffffff, 'No track IDs are available.')

  const parts = []
  let size = 8
  for (const [kind, box] of children(a.moov)) {
    if (kind === 'trak') continue
    const part = kind === 'mvhd' ? movie.longest.slice() : box
    if (kind === 'mvhd') view(part).setUint32(part.length - 4, lastId + 1)
    size += part.length
    parts.push(part)
  }
  for (const row of mapping) {
    const {track, source, id} = row
    size += track.raw.length + (8 - track.step) * track.chunks
    check(size < MAX_INDEX, 'The combined index is too large. Use the desktop app.')
    row.expected = shift(track, source.relocate, id)
    parts.push(row.expected)
  }
  return {mapping, index: [boxHeader('moov', size), ...parts]}
}

async function verify(file, mapping, trailer, media, progress) {
  const out = await readSource(file, true)
  check(out.ordered.length === mapping.length, 'The combined file has an unexpected number of tracks.')
  check(file.size - out.end === trailer.length &&
    equal(trailer, await read(file, out.end, file.size)), 'Camera metadata verification failed.')

  // Reparse every rewritten table and check each packet's new position and
  // length. Then compare the entire mdat sequentially, including gaps and
  // unused copies of shared tracks. This covers every encoded byte in one pass.
  for (const [i, {source, track, id, expected}] of mapping.entries()) {
    const saved = out.ordered[i]
    const error = 'The combined track index does not match the originals.'
    check(track.kind === saved.kind && id === saved.id && equal(expected, saved.raw), error)
    const packets = samples(out, saved)
    for (const {pos, length} of samples(source, track)) {
      const copy = packets.next().value
      check(copy && copy.pos === source.relocate(pos) && copy.length === length, error)
    }
    check(packets.next().done, error)
  }
  let pos = out.lo
  for (const part of media) {
    for (let i = 0; i < part.size; i += BLOCK) {
      const n = Math.min(BLOCK, part.size - i)
      const [original, copy] = await Promise.all([read(part, i, i + n), read(file, pos, pos + n)])
      check(equal(original, copy), 'Media verification failed. Select the original files again.')
      pos += n
      progress((pos - out.lo) / (out.hi - out.lo))
    }
  }
  check(pos === out.hi, 'The combined media data has an unexpected length.')
}

export async function combine(first, second, {studio = false, onProgress = () => {}} = {}) {
  let previous = -1
  function report(fraction, message) {
    if (fraction - previous >= 0.002 || fraction === 1) {
      onProgress(fraction, message)
      previous = fraction
    }
  }
  report(0, 'Reading lens information')
  const pair = await openPair(first, second)
  const {a, b} = pair
  const trailer = studio ? asX5(pair.trailer) : pair.trailer
  report(0.02, 'Checking tracks and timing')
  const validated = await validate(pair, f => report(0.02 + 0.33 * f, 'Checking tracks and timing'))
  report(0.36, 'Combining both lenses')
  const length = (a.hi - a.lo) + (b.hi - b.lo)
  const header = boxHeader('mdat', length + 16, true)
  const media = interleave(a, b, a.ftyp.length + header.length)
  const {mapping, index} = movieIndex(a, b, validated)
  const parts = [a.ftyp, header, ...media, ...archive(a, b), ...index, trailer]
  const size = safePosition(parts.reduce((sum, part) => sum + (part.size ?? part.length), 0))
  const file = new Blob(parts, {type: 'application/octet-stream'})
  check(file.size === size, 'The browser could not create the full file. Use the desktop app.')
  report(0.40, 'Verifying the index and media data')
  await verify(file, mapping, trailer, media, f => report(0.4 + 0.59 * f, 'Verifying the index and media data'))
  report(1, 'Verification complete')
  return file
}
