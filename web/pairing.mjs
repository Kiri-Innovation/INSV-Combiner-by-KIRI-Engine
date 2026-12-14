// File.name contains no parent directory. Treat names as a first check only.
export function lensOf(file) {
  const match = /^(.+)_(00|10)_([0-9]+)\.insv$/i.exec(file.name);
  if (!match || /^LRV_/i.test(file.name)) {
    throw new Error('Choose an original _00_ or _10_ INSV file. LRV previews are unsupported.');
  }
  if (file.size < 72) throw new Error('The file is empty or incomplete. Copy the original from your camera again.');
  const [, prefix, lens, number] = match;
  return { prefix, lens, number };
}

export function selectFiles(previous, incoming) {
  if (!incoming.length || incoming.length > 2) {
    throw new Error('Choose one pair of lens files at a time.');
  }
  // Two new files always constitute a new pair. A single file fills a vacancy.
  const files = previous.length === 1 && incoming.length === 1
    ? [...previous, ...incoming] : [...incoming];
  const [a, b] = files.map(lensOf);
  if (b) {
    if (a.lens === b.lens) throw new Error('Both files are from the same lens. Choose one _00_ and one _10_ file.');
    if (a.prefix !== b.prefix || a.number !== b.number) {
      throw new Error('The filenames do not match. Choose the _00_ and _10_ files from the same recording.');
    }
    if (a.lens === '10') files.reverse();
  }
  return files;
}

export function outputName(file, studio) {
  const { prefix, number } = lensOf(file);
  return `${prefix}_${number}_${studio ? 'Studio' : 'Combined'}.insv`;
}
