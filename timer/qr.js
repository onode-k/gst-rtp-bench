// Thin wrapper around the vendored qrcode-generator library
// (vendor/qrcode-generator/qrcode.js), so the rest of the timer does not
// depend on the library's API directly.
// Loaded as a classic <script> after vendor/qrcode-generator/qrcode.js
// (exposes globalThis.G2GQR) or via require() in tests.
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('./vendor/qrcode-generator/qrcode.js'));
  } else {
    root.G2GQR = factory(root.qrcode);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (qrcode) {
  'use strict';

  // The library's default byte conversion drops the upper 8 bits of each
  // character; use UTF-8 so that non-ASCII text is encoded correctly.
  qrcode.stringToBytes = qrcode.stringToBytesFuncs['UTF-8'];

  // Byte mode, error correction level L, smallest version that fits.
  // Returns { version, size, modules } where modules[y * size + x] is 1 for dark.
  function encode(text) {
    const qr = qrcode(0, 'L');
    qr.addData(text, 'Byte');
    qr.make();
    const size = qr.getModuleCount();
    const modules = new Uint8Array(size * size);
    for (let y = 0; y < size; y++)
      for (let x = 0; x < size; x++)
        modules[y * size + x] = qr.isDark(y, x) ? 1 : 0;
    return { version: (size - 17) / 4, size, modules };
  }

  return { encode };
});
