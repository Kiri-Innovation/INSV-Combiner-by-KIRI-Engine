// Sequential Insta360 v3 records. Keep every opaque byte, including any other
// occurrences of the camera name. Only ExtraMetadata.camera_type is editable.
const magic = new TextEncoder().encode('8db42d694ccc418790edff439fe026bf');
const x5 = new TextEncoder().encode('Insta360 X5');
const decode = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true });

export function canTag(camera) {
  return camera === 'Insta360 X3' || camera === 'Insta360 OneRS';
}

function check(ok) {
  if (!ok) throw new Error('The camera tag cannot be changed safely. Keep the original metadata.');
}

function locate(data) {
  check(data.length >= 72 && magic.every((byte, i) => data[data.length - 32 + i] === byte));
  const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
  check(view.getUint32(data.length - 40, true) === data.length &&
    view.getUint32(data.length - 36, true) === 3);

  let start, end;
  for (let cursor = data.length - 72; cursor > 0;) {
    check(cursor >= 6);
    const header = cursor - 6;
    const id = data[header + 1];
    cursor = header - view.getUint32(header + 2, true);
    check(id !== 0 && cursor >= 0);
    if (id === 1) {
      check(data[header] === 1 && start === undefined);
      [start, end] = [cursor, header];
    }
  }
  check(start !== undefined);
  let pos = start;
  function varint() {
    let value = 0n;
    for (let shift = 0n; shift <= 63n; shift += 7n) {
      check(pos < end && (shift < 63n || data[pos] <= 1));
      const byte = data[pos++];
      value |= BigInt(byte & 127) << shift;
      if (byte < 128) return value;
    }
    throw new Error('Invalid camera metadata.');
  }

  let field;
  while (pos < end) {
    const key = varint();
    const tag = key >> 3n;
    const wire = Number(key & 7n);
    check(tag > 0n && tag < (1n << 29n) && (tag !== 2n || wire === 2));
    if (wire === 0) varint();
    else if (wire === 1) pos += 8;
    else if (wire === 5) pos += 4;
    else {
      check(wire === 2);
      const first = pos;
      const length = Number(varint());
      check(length <= end - pos);
      if (tag === 2n) {
        check(!field && length > 0 && length <= 1024);
        field = { name: decode.decode(data.subarray(pos, pos + length)), first,
          last: pos + length, start, end };
      }
      pos += length;
    }
    check(pos <= end);
  }
  check(field);
  return field;
}

export function model(trailer) {
  try {
    return locate(trailer).name;
  } catch {
    // Unrecognized layouts may still be passed through byte-for-byte.
    return 'Unknown';
  }
}

export function asX5(trailer) {
  const { name, first, last, start, end } = locate(trailer);
  if (!canTag(name)) throw new Error('The X5 tag is available only for X3 and ONE RS recordings.');
  const delta = 1 + x5.length - (last - first);
  const out = new Uint8Array(trailer.length + delta);
  out.set(trailer.subarray(0, first));
  out[first] = x5.length;
  out.set(x5, first + 1);
  out.set(trailer.subarray(last), last + delta);
  const view = new DataView(out.buffer);
  view.setUint32(end + delta + 2, end - start + delta, true);
  view.setUint32(out.length - 40, out.length, true);
  return out;
}
