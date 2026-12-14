import { combine, inspectPair } from './core.mjs';

// One operation per worker. Termination also releases any pending reads and
// partial results, including when cancellation interrupts a CPU-bound loop.
self.onmessage = async ({ data: { type, files: [a, b], studio } }) => {
  try {
    if (type === 'inspect') {
      self.postMessage({ type: 'info', info: await inspectPair(a, b) });
      return;
    }
    let last = -Infinity;
    let stage;
    const blob = await combine(a, b, {
      studio,
      onProgress(fraction, message) {
        const now = performance.now();
        if (stage !== message || now - last >= 100 || fraction === 1) {
          self.postMessage({ type: 'progress', fraction, message });
          stage = message;
          last = now;
        }
      },
    });
    self.postMessage({ type: 'result', blob });
  } catch (error) {
    let message = error.message;
    if (error instanceof DOMException) {
      message = 'Could not read the originals. Check whether the files moved or changed, then select them again.';
    } else if (error instanceof RangeError || error instanceof TypeError) {
      message = 'The files may be damaged or the browser may be low on memory. Check the originals or try the desktop app.';
    }
    self.postMessage({ type: 'error', message });
  }
};
