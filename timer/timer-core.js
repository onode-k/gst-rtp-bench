// DOM-independent timer logic: QR payload, time formatting, frame statistics, layout.
// Loaded as a classic <script> (exposes globalThis.G2GTimer) or via require() in tests.
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.G2GTimer = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  // QR payload: "G2G,<frame number>,<epoch milliseconds>"
  const PAYLOAD_PREFIX = 'G2G';

  function buildPayload(frameNo, epochMs) {
    return `${PAYLOAD_PREFIX},${frameNo},${epochMs}`;
  }

  // Returns { frame, epochMs } or null if the text is not a timer payload.
  function parsePayload(text) {
    const m = /^G2G,(\d+),(\d+)$/.exec(text);
    return m ? { frame: Number(m[1]), epochMs: Number(m[2]) } : null;
  }

  // The timestamp the browser passes to rAF callbacks is relative to
  // performance.timeOrigin; convert it to integer epoch ms.
  function frameEpochMs(timeOrigin, rafTs) {
    return Math.round(timeOrigin + rafTs);
  }

  const pad = (n, w) => String(n).padStart(w, '0');

  // Local time as HH:MM:SS.mmm
  function formatTime(epochMs) {
    const d = new Date(epochMs);
    return `${pad(d.getHours(), 2)}:${pad(d.getMinutes(), 2)}:${pad(d.getSeconds(), 2)}.${pad(d.getMilliseconds(), 3)}`;
  }

  // Integer device pixels per module so that module edges stay sharp.
  function qrLayout(qrSize, cssSize, dpr = 1, quiet = 4) {
    const total = qrSize + quiet * 2;
    const modulePx = Math.max(1, Math.floor((cssSize * dpr) / total));
    const devicePx = modulePx * total;
    return { quiet, modulePx, devicePx, cssPx: devicePx / dpr };
  }

  // Device-pixel rectangles [x, y, w, h] to fill black for the dark modules.
  // The caller clears the whole canvas (including the quiet zone) to white first.
  function qrRects(qr, layout) {
    const { quiet, modulePx } = layout;
    const rects = [];
    for (let y = 0; y < qr.size; y++)
      for (let x = 0; x < qr.size; x++)
        if (qr.modules[y * qr.size + x])
          rects.push([(x + quiet) * modulePx, (y + quiet) * modulePx, modulePx, modulePx]);
    return rects;
  }

  // QR size slider settings; the stored value may be missing or stale.
  const QR_SIZE = { min: 120, max: 900, fallback: 360 };

  function clampQrSize(raw, { min, max, fallback } = QR_SIZE) {
    if (raw === null || raw === undefined || raw === '') return fallback;
    const n = Number(raw);
    if (!Number.isFinite(n)) return fallback;
    return Math.min(max, Math.max(min, Math.round(n)));
  }

  // Font sizes of the time / frame readouts, scaled with the QR size.
  function textSizes(qrCssSize) {
    return { timePx: Math.max(20, qrCssSize * 0.15), framePx: Math.max(16, qrCssSize * 0.1) };
  }

  // Maps a keydown event to an action. Shortcuts with modifiers (e.g. Ctrl+F, Ctrl+R)
  // are left to the browser.
  function keyAction(e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return null;
    return { f: 'fullscreen', h: 'panel', r: 'reset' }[String(e.key).toLowerCase()] || null;
  }

  // Tracks frame intervals to estimate refresh rate and frames that missed a vsync.
  class FrameStats {
    constructor({ window = 240, warmup = 30, missRatio = 1.5 } = {}) {
      this.windowSize = window;
      this.warmup = warmup;
      this.missRatio = missRatio;
      this.reset();
    }

    reset() {
      this.intervals = [];
      this.lastTs = null;
      this.missed = 0;
    }

    push(ts) {
      if (this.lastTs !== null) {
        const dt = ts - this.lastTs;
        this.intervals.push(dt);
        if (this.intervals.length > this.windowSize) this.intervals.shift();
        if (this.intervals.length > this.warmup && dt > this.median() * this.missRatio) this.missed++;
      }
      this.lastTs = ts;
    }

    // Upper median for an even number of intervals.
    median() {
      if (!this.intervals.length) return NaN;
      const sorted = this.intervals.slice().sort((a, b) => a - b);
      return sorted[sorted.length >> 1];
    }

    // Returns null until at least one interval has been observed.
    summary() {
      if (!this.intervals.length) return null;
      const median = this.median();
      return {
        hz: 1000 / median,
        medianMs: median,
        maxMs: Math.max(...this.intervals),
        missed: this.missed,
      };
    }
  }

  function formatStats(s) {
    return `refresh ≈ ${s.hz.toFixed(1)} Hz (median ${s.medianMs.toFixed(2)} ms) / ` +
      `max ${s.maxMs.toFixed(2)} ms / missed ${s.missed}`;
  }

  // Per-frame state of the timer page: frame counter and statistics.
  class TimerSession {
    constructor({ statsIntervalMs = 500, stats = new FrameStats() } = {}) {
      this.statsIntervalMs = statsIntervalMs;
      this.stats = stats;
      this.reset();
    }

    reset() {
      this.frameNo = 0;
      this.lastStatsTs = -Infinity;
      this.stats.reset();
    }

    // Called from each rAF callback with its timestamp. statsText is null when the
    // statistics readout should be left unchanged.
    frame(rafTs, timeOrigin) {
      const frameNo = this.frameNo++;
      const epochMs = frameEpochMs(timeOrigin, rafTs);
      this.stats.push(rafTs);
      let statsText = null;
      if (rafTs - this.lastStatsTs > this.statsIntervalMs) {
        const s = this.stats.summary();
        if (s) {
          statsText = formatStats(s);
          this.lastStatsTs = rafTs;
        }
      }
      return {
        frameNo,
        epochMs,
        payload: buildPayload(frameNo, epochMs),
        timeText: formatTime(epochMs),
        frameText: `frame #${frameNo}`,
        statsText,
      };
    }
  }

  return {
    buildPayload, parsePayload, frameEpochMs, formatTime, qrLayout, qrRects,
    QR_SIZE, clampQrSize, textSizes, keyAction, FrameStats, formatStats, TimerSession,
  };
});
