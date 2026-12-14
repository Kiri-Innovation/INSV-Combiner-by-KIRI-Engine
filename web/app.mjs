import { canTag } from './camera.mjs';
import { lensOf, outputName, selectFiles } from './pairing.mjs';

const $ = id => document.getElementById(id);
const input = $('input');
const drop = $('drop');
const download = $('download');
const studio = $('studio');
const guide = $('guide');
const icons = document.querySelector('.icons');
const svgNS = icons.namespaceURI;

let files = [];
let info = null;
let active = null;
let result = null;
let preferred = 'studio';

function formatSize(bytes) {
  for (const [unit, scale] of [['GB', 1e9], ['MB', 1e6], ['KB', 1e3]]) {
    if (bytes >= scale) return (bytes / scale).toFixed(scale === 1e9 ? 2 : 1) + ' ' + unit;
  }
  return bytes + ' B';
}

function clearResult() {
  if (result) URL.revokeObjectURL(result.url);
  result = null;
  download.removeAttribute('href');
  download.removeAttribute('download');
  download.hidden = true;
}

function error(message = '') {
  $('error').textContent = message;
  $('error').hidden = !message;
}

function textSpan(text, className = '') {
  const span = document.createElement('span');
  span.className = className;
  span.textContent = text;
  return span;
}

function rowFor(lens) {
  const index = files.findIndex(file => lensOf(file).lens === lens);
  if (index < 0) {
    const add = document.createElement('button');
    add.className = 'row missing';
    add.textContent = 'Choose the _' + lens + '_ file';
    add.onclick = () => input.click();
    return add;
  }
  const file = files[index];
  const row = document.createElement('div');
  row.className = 'row';
  const count = info?.counts[index];
  const stats = count ? count.toLocaleString('en-US') + (count === 1 ? ' frame · ' : ' frames · ') : '';
  const remove = document.createElement('button');
  remove.setAttribute('aria-label', 'Remove lens ' + lens);
  remove.className = 'quiet remove';
  remove.disabled = !!active;
  const icon = document.createElementNS(svgNS, 'svg');
  const use = document.createElementNS(svgNS, 'use');
  use.setAttribute('href', '#i-close');
  icon.append(use);
  remove.append(icon);
  remove.onclick = () => setFiles(files.filter(f => f !== file));
  row.append(textSpan(lens, 'lens'), textSpan(file.name, 'name'),
    textSpan(stats + formatSize(file.size), 'stats'), remove);
  return row;
}

function renderRows() {
  const hasFiles = files.length > 0;
  $('empty').hidden = hasFiles;
  $('loaded').hidden = !hasFiles;
  drop.classList.toggle('loaded', hasFiles);
  const details = $('details');
  if (!hasFiles) {
    // The remove handlers in the old rows retain references to the files.
    $('rows').replaceChildren();
    $('camera').textContent = '';
    details.textContent = '';
    return;
  }
  const name = info?.camera === 'Unknown' ? 'Unrecognized camera' : info?.camera.replace('OneRS', 'ONE RS');
  $('camera').textContent = info ? name : (files.length === 1 ? 'Waiting for the other lens' : 'Lens files');
  $('rows').replaceChildren(rowFor('00'), rowFor('10'));
  if (info) {
    const metrics = [
      `${info.width} × ${info.height} per lens`, info.fps.toFixed(2) + ' fps',
      info.duration.toFixed(2) + ' s', formatSize(files[0].size + files[1].size) + ' total',
    ];
    details.replaceChildren(...metrics.map(item => textSpan(item)));
  } else {
    details.textContent = files.length === 1 ? 'You can also drop the other file here.' : '';
  }
}

function render(status) {
  const eligible = !info || canTag(info.camera);
  const busy = !!active;
  input.disabled = $('clear').disabled = busy;
  $('modes').disabled = busy;
  studio.disabled = !eligible;
  $('unsupported').hidden = eligible;
  $(eligible ? preferred : 'original').checked = true;
  $('merge').disabled = !info;
  $('merge').hidden = !!result || busy;
  $('cancel').hidden = !busy;
  $('progress').hidden = !busy;
  $('percent').textContent = '';
  $('status-icon').hidden = busy;
  $('status-icon').querySelector('use').setAttribute('href', result ? '#i-ok' : info ? '#i-merge' : '#i-camera');
  $('status').closest('.feedback').classList.toggle('success', !!result);
  drop.classList.toggle('busy', busy);
  renderRows();
  download.hidden = !result;
  $('output').hidden = !info || busy;
  $('output').textContent = info ? outputName(files[0], studio.checked) : '';
  if (result) {
    download.href = result.url;
    download.download = $('output').textContent;
    status = 'Combined and verified · ' + formatSize(result.size);
  } else if (!status) {
    if (info) status = 'Output file';
    else if (files.length === 1) status = 'Add the other lens file from the same recording';
    else if (files.length === 2) status = 'Choose a matching pair of original files';
    else status = 'Supports dual-file recordings from Insta360 X3 and ONE RS';
  }
  $('status').textContent = status;
}

// Each worker owns exactly one job. Ignore late events from cancelled workers.
function run(type) {
  error();
  const checking = type === 'inspect';
  const fail = message => {
    active?.terminate();
    active = null;
    render();
    error(message);
  };
  try {
    const worker = new Worker(new URL('./worker.mjs', import.meta.url), { type: 'module' });
    active = worker;
    $('progress').removeAttribute('value');
    render(checking ? 'Reading recording details' : 'Preparing to combine');
    worker.onmessage = ({ data }) => {
      if (active !== worker) return;
      if (data.type === 'progress') {
        $('progress').value = data.fraction;
        $('percent').textContent = Math.floor(100 * data.fraction) + '%';
        $('status').textContent = data.message;
        return;
      }
      if (data.type === 'error') return fail(data.message);
      if (data.type === 'info') info = data.info;
      else if (data.type === 'result') {
        try {
          result = { url: URL.createObjectURL(data.blob), size: data.blob.size };
        } catch {
          return fail('Could not create a download link. Close other tabs or try the desktop app.');
        }
      } else return fail('Unexpected result. Please try again.');
      worker.terminate();
      active = null;
      render();
      if (result) download.focus({ preventScroll: true });
    };
    worker.onmessageerror = worker.onerror = () => {
      if (active === worker) fail('Your browser could not process these files. Reload the page or try an up-to-date desktop browser.');
    };
    worker.postMessage({ type, files, studio: studio.checked });
  } catch {
    fail('Could not start processing. Open this page from a web server in an up-to-date browser.');
  }
}

function setFiles(next) {
  if (active) return;
  files = next;
  info = null;
  error();
  clearResult();
  if (files.length === 2) run('inspect');
  else render();
}

function select(incoming) {
  if (active || !incoming.length) return;
  let next;
  try {
    next = selectFiles(files, incoming);
  } catch (e) {
    if (result) return error(e.message + ' Your previous combined file is still available to download.');
    if (files.length === 1) {
      return error(e.message + ' Your _' + lensOf(files[0]).lens + '_ file is still selected.');
    }
    setFiles([]);
    return error(e.message);
  }
  setFiles(next);
}

function cancel() {
  if (!active) return;
  active.terminate();
  active = null;
  if (!info) setFiles([]);
  render('Canceled. No file was created.');
}

input.onchange = () => {
  select(Array.from(input.files));
  input.value = '';
};
drop.onclick = event => {
  if (!files.length && !active && !event.target.closest('button')) input.click();
};
$('browse').onclick = () => input.click();
$('clear').onclick = () => setFiles([]);
$('modes').onchange = event => {
  preferred = event.target.value;
  clearResult();
  error();
  render();
};
$('merge').onclick = () => {
  if (info && !active && !result) run('combine');
};
$('cancel').onclick = cancel;
$('guide-open').onclick = () => guide.showModal();
$('guide-close').onclick = () => guide.close();
guide.onclick = event => {
  if (event.target !== guide) return;
  const r = guide.getBoundingClientRect();
  if (event.clientX < r.left || event.clientX > r.right ||
      event.clientY < r.top || event.clientY > r.bottom) guide.close();
};
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !event.repeat && !guide.open) cancel();
});
document.addEventListener('dragover', event => {
  if (!event.dataTransfer.types.includes('Files')) return;
  event.preventDefault();
  event.dataTransfer.dropEffect = active || guide.open ? 'none' : 'copy';
  drop.classList.toggle('drag', !active && !guide.open);
});
document.addEventListener('dragleave', event => {
  if (!event.relatedTarget) drop.classList.remove('drag');
});
document.addEventListener('drop', event => {
  event.preventDefault();
  drop.classList.remove('drag');
  if (!guide.open) select(Array.from(event.dataTransfer.files));
});
window.addEventListener('pagehide', event => {
  if (!event.persisted) {
    active?.terminate();
    clearResult();
  }
});
render();
