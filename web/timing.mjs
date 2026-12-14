// Match the camera's recording clock and shared DTS/PTS as in timing.py.
// Clock products can exceed 2^53 even when all samples fit in a browser File.
import {check, child, equal, u32, view} from './bmff.mjs'

const INVALID = 'A track has invalid timing data. Choose the original camera files.'
const MISMATCH = 'The recording times or camera settings differ. Check the lens pair.'
const abs = n => n < 0n ? -n : n

function header(box) {
  const v = box[8]
  check((v === 0 || v === 1) && box.length >= (v ? 40 : 28), INVALID)
  const data = view(box)
  const created = v ? data.getBigUint64(12) : BigInt(data.getUint32(12))
  const scale = BigInt(data.getUint32(v ? 28 : 20))
  const duration = v ? data.getBigUint64(32) : BigInt(data.getUint32(24))
  check(scale && duration, INVALID)
  return {created, scale, duration}
}

export function movieTiming(a, b) {
  const left = child(a.moov, 'mvhd')
  const right = child(b.moov, 'mvhd')
  const x = header(left)
  const y = header(right)
  check(x.created === y.created && x.scale === y.scale &&
        10n * abs(x.duration - y.duration) <= x.scale, MISMATCH)
  const longest = y.duration > x.duration ? right : left
  check(longest.length >= (longest[8] ? 44 : 32), INVALID)
  return {longest, scale: x.scale}
}

// The final edit can extend to include extra tail packets. Earlier durations,
// all starting offsets (including initial silence), and rates must match.
function edits(raw) {
  const timeline = []
  const edts = child(raw, 'edts', true)
  if (!edts) return {timeline}
  const elst = child(edts, 'elst')
  const v = elst[8]
  const count = u32(elst, 12)
  const stride = v ? 20 : 12
  check((v === 0 || v === 1) && count > 0 && count <= 1024 &&
        elst.length === 16 + count * stride, INVALID)
  const data = view(elst)
  for (let pos = 16; pos < elst.length; pos += stride) {
    const length = v ? data.getBigUint64(pos) : BigInt(data.getUint32(pos))
    const start = v ? data.getBigInt64(pos + 8) : BigInt(data.getInt32(pos + 4))
    check(data.getUint32(pos + stride - 4) === 65536, INVALID)
    timeline.push(start)
    if (pos + stride === elst.length) {
      check(start >= 0n, INVALID)
      return {timeline, last: length}
    }
    timeline.push(length)
  }
}

function* runs(box, count, composition) {
  if (!box) {
    yield {n: count, value: 0}
    return
  }
  const version = box[8]
  check(version === 0 || (composition && version === 1), INVALID)
  check(box.length === 16 + 8 * u32(box, 12), INVALID)
  const data = view(box)
  let total = 0
  for (let at = 16; at < box.length; at += 8) {
    const n = data.getUint32(at)
    const value = version ? data.getInt32(at + 4) : data.getUint32(at + 4)
    total += n
    check(n && (composition || value) && total <= count, INVALID)
    yield {n, value}
  }
  check(total === count, INVALID)
}

export function timing(track) {
  const {count, tkhd, table, raw, mdia} = track
  const clock = header(child(mdia, 'mdhd'))
  const stts = table.get('stts')
  const ctts = table.get('ctts')
  let duration = 0n
  let longest = 0
  for (const {n, value} of runs(stts, count, false)) {
    duration += BigInt(n) * BigInt(value)
    longest = Math.max(longest, value)
  }
  check(duration === clock.duration, INVALID)
  // Consume the whole table, including timestamps beyond the shared prefix.
  for (const _ of runs(ctts, count, true)) { /* validates each run */ }
  const desc = table.get('stsd')
  // One sample description must fill the box, with at least a size and type.
  check(desc.length >= 24 && u32(desc, 12) === 1 && u32(desc, 16) === desc.length - 16,
    'A track has an invalid sample description. Choose the original camera files.')
  const trackDuration = tkhd[8] ? view(tkhd).getBigUint64(36) : BigInt(u32(tkhd, 28))
  const display = tkhd.subarray(-8)
  return {...clock, ...edits(raw), count, longest, stts, ctts, desc, trackDuration, display}
}

export function videoInfo(t) {
  check(t.desc.length >= 52, INVALID)
  const width = view(t.desc).getUint16(48)
  const height = view(t.desc).getUint16(50)
  check(width && height, INVALID)
  const duration = Number(t.duration) / Number(t.scale)
  return {width, height, fps: t.count / duration, duration}
}

// Compare encoded runs directly, even if identical timestamps were grouped
// differently. A missing ctts table represents zero offsets for every sample.
function sharedTimes(x, y, key) {
  const left = runs(x[key], x.count, key === 'ctts')
  const right = runs(y[key], y.count, key === 'ctts')
  let a, b
  let remaining = Math.min(x.count, y.count)
  while (remaining > 0) {
    if (!a?.n) a = left.next().value
    if (!b?.n) b = right.next().value
    check(a.value === b.value, MISMATCH)
    const n = Math.min(a.n, b.n)
    a.n -= n
    b.n -= n
    remaining -= n
  }
}

export function compatible(x, y, movieScale, video) {
  check(x.created === y.created && x.scale === y.scale && equal(x.display, y.display)
    && x.timeline.length === y.timeline.length
    && x.timeline.every((value, i) => value === y.timeline[i]), MISMATCH)

  if (video) {
    const shorter = x.count <= y.count ? x : y
    check(u32(x.desc, 20) === u32(y.desc, 20) && u32(x.desc, 48) === u32(y.desc, 48)
      && Math.abs(x.count - y.count) <= 1
      && abs(x.duration - y.duration) <= BigInt(shorter.longest), MISMATCH)
  } else {
    check(equal(x.desc, y.desc) && 10n * abs(x.duration - y.duration) <= x.scale, MISMATCH)
  }

  // Allow at most one movie tick of rounding for the media time conversion.
  const delta = (x.duration - y.duration) * movieScale
  for (const key of ['trackDuration', 'last']) {
    if (x[key] !== undefined) check(abs((x[key] - y[key]) * x.scale - delta) <= x.scale, MISMATCH)
  }
  sharedTimes(x, y, 'stts')
  sharedTimes(x, y, 'ctts')
}
