'use strict';

// The QR encoding itself is done by the vendored qrcode-generator library.
// These tests check our wrapper and drawing path: the matrix is laid out as
// expected, and what the timer actually draws can be read by an independent
// QR decoder (jsQR).

const test = require('node:test');
const assert = require('node:assert/strict');
const jsQR = require('jsqr');
const qrcode = require('../vendor/qrcode-generator/qrcode.js');
const QR = require('../qr.js');
const { buildPayload, qrLayout, qrRects } = require('../timer-core.js');

const cell = (qr, row, col) => qr.modules[row * qr.size + col];

// Renders the QR the same way index.html does (white canvas, black qrRects)
// into an RGBA buffer and decodes it.
function drawAndDecode(qr, cssSize = 200, dpr = 1) {
  const layout = qrLayout(qr.size, cssSize, dpr);
  const w = layout.devicePx;
  const rgba = new Uint8ClampedArray(w * w * 4).fill(255);
  for (const [x, y, rw, rh] of qrRects(qr, layout)) {
    for (let yy = y; yy < y + rh; yy++) {
      for (let xx = x; xx < x + rw; xx++) {
        const i = (yy * w + xx) * 4;
        rgba[i] = rgba[i + 1] = rgba[i + 2] = 0;
      }
    }
  }
  const result = jsQR(rgba, w, w, { inversionAttempts: 'dontInvert' });
  return result ? result.data : null;
}

test('encode picks the smallest version that fits (byte mode, level L)', () => {
  // Byte capacity at level L: version 1 = 17, 2 = 32, 3 = 53, 4 = 78 bytes
  const cases = [[1, 1], [17, 1], [18, 2], [32, 2], [33, 3], [53, 3], [54, 4], [78, 4]];
  for (const [len, version] of cases) {
    const qr = QR.encode('x'.repeat(len));
    assert.equal(qr.version, version, `${len} bytes`);
    assert.equal(qr.size, 17 + 4 * version);
    assert.equal(qr.modules.length, qr.size * qr.size);
  }
  // Capacity counts UTF-8 bytes, not characters: 6 x 3 bytes = 18 bytes
  assert.equal(QR.encode('あ'.repeat(6)).version, 2);
});

test('timer payloads fit in version 2', () => {
  assert.equal(QR.encode(buildPayload(0, 1793462457809)).version, 2);
  assert.equal(QR.encode(buildPayload(99999999, 1793462457809)).version, 2);
});

// jsQR also reads mirrored (transposed) codes, so the decode tests below
// cannot catch a row/column mix-up. Compare with the library directly.
test('modules copy the library matrix as modules[row * size + col]', () => {
  for (const text of [buildPayload(4043, 1793462457809), 'x'.repeat(60)]) {
    const qr = QR.encode(text);
    const lib = qrcode(0, 'L');
    lib.addData(text, 'Byte');
    lib.make();
    assert.equal(qr.size, lib.getModuleCount());
    for (let r = 0; r < qr.size; r++)
      for (let c = 0; c < qr.size; c++)
        assert.equal(cell(qr, r, c), lib.isDark(r, c) ? 1 : 0, `(${r},${c})`);
  }
});

test('finder patterns are in the top-left, top-right and bottom-left corners', () => {
  const qr = QR.encode(buildPayload(4043, 1793462457809));
  const n = qr.size;
  for (const [r, c] of [[0, 0], [0, n - 7], [n - 7, 0]]) {
    for (let i = 0; i < 7; i++) {
      assert.equal(cell(qr, r, c + i), 1);
      assert.equal(cell(qr, r + 6, c + i), 1);
    }
    assert.equal(cell(qr, r + 1, c + 1), 0);
    assert.equal(cell(qr, r + 3, c + 3), 1);
  }
});

test('drawn QR codes decode back to the payload', () => {
  const payloads = ['G2G,0,0', 'x'.repeat(78), 'タイマー'];
  for (let k = 0; k < 100; k++) payloads.push(buildPayload(k * 37, 1793462457809 + k * 16));
  for (const text of payloads) {
    assert.equal(drawAndDecode(QR.encode(text)), text);
  }
});

test('drawn QR codes decode at different sizes and pixel ratios', () => {
  const qr = QR.encode(buildPayload(4043, 1793462457809));
  for (const [cssSize, dpr] of [[120, 1], [360, 1], [360, 1.25], [360, 2]]) {
    assert.equal(drawAndDecode(qr, cssSize, dpr), 'G2G,4043,1793462457809', `${cssSize}px @ ${dpr}x`);
  }
});

test('encode is fast enough for every display refresh', () => {
  // Budget: well under one frame at 120 Hz (8.3 ms), leaving room for drawing.
  const count = 1000;
  const start = process.hrtime.bigint();
  for (let k = 0; k < count; k++) QR.encode(buildPayload(k, 1793462457809 + k * 8));
  const avgMs = Number(process.hrtime.bigint() - start) / 1e6 / count;
  assert.ok(avgMs < 2, `average ${avgMs.toFixed(3)} ms per encode`);
});
