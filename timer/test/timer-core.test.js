'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const {
  buildPayload, parsePayload, frameEpochMs, formatTime, qrLayout, qrRects,
  QR_SIZE, clampQrSize, textSizes, keyAction, FrameStats, formatStats, TimerSession,
} = require('../timer-core.js');

test('buildPayload and parsePayload round-trip', () => {
  const text = buildPayload(4043, 1793462457809);
  assert.equal(text, 'G2G,4043,1793462457809');
  assert.deepEqual(parsePayload(text), { frame: 4043, epochMs: 1793462457809 });
});

test('parsePayload rejects foreign or malformed text', () => {
  for (const text of ['', 'G2G', 'G2G,1', 'G2G,a,1', 'XYZ,1,2', 'G2G,1,2,3', ' G2G,1,2']) {
    assert.equal(parsePayload(text), null, JSON.stringify(text));
  }
});

test('frameEpochMs rounds timeOrigin + rAF timestamp', () => {
  assert.equal(frameEpochMs(1793462400000.25, 57809.2), 1793462457809);
  assert.equal(frameEpochMs(1000, 0.5), 1001);
});

test('formatTime zero-pads local time', () => {
  assert.equal(formatTime(new Date(2026, 10, 3, 17, 0, 57, 809).getTime()), '17:00:57.809');
  assert.equal(formatTime(new Date(2026, 10, 3, 1, 2, 3, 4).getTime()), '01:02:03.004');
});

test('formatTime handles the start and end of a day', () => {
  assert.equal(formatTime(new Date(2026, 10, 3, 0, 0, 0, 0).getTime()), '00:00:00.000');
  assert.equal(formatTime(new Date(2026, 10, 3, 23, 59, 59, 999).getTime()), '23:59:59.999');
});

test('qrLayout uses integer device pixels per module', () => {
  // 25 modules + 2 * 4 quiet = 33; 360 / 33 = 10.9 -> 10
  assert.deepEqual(qrLayout(25, 360, 1), { quiet: 4, modulePx: 10, devicePx: 330, cssPx: 330 });
  // Retina: 720 / 33 = 21.8 -> 21
  assert.deepEqual(qrLayout(25, 360, 2), { quiet: 4, modulePx: 21, devicePx: 693, cssPx: 346.5 });
  assert.equal(qrLayout(25, 10, 1).modulePx, 1);
});

test('qrLayout stays on whole device pixels for fractional scaling', () => {
  // Windows display scaling 125% / 150% / 175%
  for (const dpr of [1.25, 1.5, 1.75]) {
    for (const cssSize of [120, 360, 900]) {
      const { modulePx, devicePx, cssPx } = qrLayout(25, cssSize, dpr);
      assert.ok(Number.isInteger(modulePx) && modulePx >= 1, `dpr ${dpr}`);
      assert.equal(devicePx, modulePx * 33);
      assert.ok(Math.abs(cssPx * dpr - devicePx) < 1e-9, `dpr ${dpr}: css ${cssPx}`);
      assert.ok(cssPx <= cssSize, `dpr ${dpr}: does not exceed the requested size`);
    }
  }
});

test('qrRects places one module-sized rectangle per dark module inside the quiet zone', () => {
  // 3x3 test pattern: diagonal + top-right corner
  const qr = { size: 3, modules: Uint8Array.from([1, 0, 1, 0, 1, 0, 0, 0, 1]) };
  const layout = { quiet: 4, modulePx: 5, devicePx: 55 };
  assert.deepEqual(qrRects(qr, layout), [
    [20, 20, 5, 5], [30, 20, 5, 5], [25, 25, 5, 5], [30, 30, 5, 5],
  ]);
  assert.deepEqual(qrRects({ size: 2, modules: new Uint8Array(4) }, layout), []);
});

test('clampQrSize falls back for missing or invalid stored values', () => {
  for (const raw of [null, undefined, '', 'abc', 'NaN', 'Infinity']) {
    assert.equal(clampQrSize(raw), QR_SIZE.fallback, JSON.stringify(raw));
  }
});

test('clampQrSize clamps to the slider range and rounds', () => {
  assert.equal(clampQrSize('500'), 500);
  assert.equal(clampQrSize(500), 500);
  assert.equal(clampQrSize('50'), QR_SIZE.min);
  assert.equal(clampQrSize('5000'), QR_SIZE.max);
  assert.equal(clampQrSize('361.6'), 362);
  assert.equal(clampQrSize('7', { min: 1, max: 5, fallback: 3 }), 5);
});

test('textSizes scales readouts with the QR size and keeps a minimum', () => {
  assert.deepEqual(textSizes(400), { timePx: 60, framePx: 40 });
  assert.deepEqual(textSizes(100), { timePx: 20, framePx: 16 });
});

test('keyAction maps F/H/R and ignores modified or other keys', () => {
  assert.equal(keyAction({ key: 'f' }), 'fullscreen');
  assert.equal(keyAction({ key: 'F' }), 'fullscreen');
  assert.equal(keyAction({ key: 'h' }), 'panel');
  assert.equal(keyAction({ key: 'r' }), 'reset');
  for (const mod of ['ctrlKey', 'metaKey', 'altKey']) {
    assert.equal(keyAction({ key: 'r', [mod]: true }), null, mod);
  }
  for (const key of ['a', 'Enter', 'ArrowLeft', ' ', 'Escape']) assert.equal(keyAction({ key }), null, key);
});

function feed(stats, intervals, start = 0) {
  let ts = start;
  stats.push(ts);
  for (const dt of intervals) stats.push((ts += dt));
  return ts;
}

test('FrameStats has no summary before the second frame', () => {
  const stats = new FrameStats();
  assert.equal(stats.summary(), null);
  stats.push(0);
  assert.equal(stats.summary(), null);
});

test('FrameStats estimates refresh rate from the median interval', () => {
  const stats = new FrameStats();
  feed(stats, Array(100).fill(1000 / 60));
  const s = stats.summary();
  assert.ok(Math.abs(s.hz - 60) < 1e-6);
  assert.equal(s.missed, 0);
  assert.match(formatStats(s), /^refresh ≈ 60\.0 Hz \(median 16\.67 ms\) \/ max 16\.67 ms \/ missed 0$/);
});

test('FrameStats counts missed vsyncs only after warmup', () => {
  const stats = new FrameStats({ warmup: 30 });
  feed(stats, [...Array(10).fill(16), 40, ...Array(30).fill(16), 33, 16]);
  const s = stats.summary();
  assert.equal(s.missed, 1);
  assert.equal(s.maxMs, 40);
});

test('FrameStats does not count an interval exactly at the threshold', () => {
  const stats = new FrameStats({ warmup: 0, missRatio: 1.5 });
  feed(stats, [...Array(10).fill(20), 30]);
  assert.equal(stats.missed, 0);
  stats.push(stats.lastTs + 30.001);
  assert.equal(stats.missed, 1);
});

test('FrameStats uses the upper median for an even number of intervals', () => {
  const stats = new FrameStats();
  feed(stats, [10, 20, 30, 40]);
  assert.equal(stats.median(), 30);
});

test('FrameStats keeps a sliding window and can be reset', () => {
  const stats = new FrameStats({ window: 10 });
  feed(stats, [...Array(10).fill(50), ...Array(10).fill(10)]);
  assert.equal(stats.intervals.length, 10);
  assert.equal(stats.summary().maxMs, 10);

  stats.reset();
  assert.equal(stats.summary(), null);
  assert.equal(stats.missed, 0);
});

test('TimerSession produces consecutive frames with a consistent payload and readout', () => {
  const session = new TimerSession();
  const origin = 1793462400000;
  const frames = [0, 16.7, 33.3].map((ts) => session.frame(ts, origin));
  assert.deepEqual(frames.map((f) => f.frameNo), [0, 1, 2]);
  for (const f of frames) {
    assert.deepEqual(parsePayload(f.payload), { frame: f.frameNo, epochMs: f.epochMs });
    assert.equal(f.timeText, formatTime(f.epochMs));
    assert.equal(f.frameText, `frame #${f.frameNo}`);
  }
  assert.equal(frames[1].epochMs, frameEpochMs(origin, 16.7));
});

test('TimerSession updates the statistics readout at most every interval', () => {
  const session = new TimerSession({ statsIntervalMs: 500 });
  const texts = [];
  for (let k = 0; k <= 90; k++) texts.push(session.frame(k * 16, 0).statsText);
  assert.equal(texts[0], null, 'no statistics on the first frame');
  assert.match(texts[1], /^refresh ≈ 62\.5 Hz/, 'shown as soon as available');
  const updates = texts.map((t, k) => (t === null ? null : k)).filter((k) => k !== null);
  // Shown at frame 1 (16 ms), then each time more than 500 ms have passed.
  assert.deepEqual(updates, [1, 33, 65]);
});

test('TimerSession.reset restarts the frame counter and statistics', () => {
  const session = new TimerSession();
  for (let k = 0; k < 50; k++) session.frame(k * 16, 0);
  session.reset();
  const f = session.frame(10000, 0);
  assert.equal(f.frameNo, 0);
  assert.equal(f.statsText, null);
  assert.equal(session.stats.summary(), null);
  assert.ok(session.frame(10016, 0).statsText, 'statistics resume right after reset');
});
