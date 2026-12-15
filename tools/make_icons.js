// SPDX-License-Identifier: AGPL-3.0-or-later
// Re-draws the app icon PNGs and icon.ico from the SVGs in assets/.
// Each size is drawn from the SVG made for it, so small icons stay sharp.
// Run from the repo root:  node tools/make_icons.js   (needs Playwright, and Python with Pillow)
const {chromium} = require('playwright');
const fs = require('fs'), path = require('path'), {execFileSync} = require('child_process');
const A = path.join(__dirname, '..', 'assets'), T = fs.mkdtempSync(path.join(require('os').tmpdir(), 'icons-'));
const SIZES = [16, 20, 24, 30, 32, 36, 40, 48, 64, 96, 128, 256];
const pick = s => s <= 16 ? 'icon-16.svg' : s <= 30 ? 'icon-24.svg' : s <= 40 ? 'icon-small.svg' : 'icon.svg';
(async () => {
  const b = await chromium.launch();
  for (const s of SIZES) {
    const svg = fs.readFileSync(path.join(A, pick(s)), 'utf8').replace(/<!--[\s\S]*?-->/g, '');
    const p = await b.newPage({viewport: {width: s, height: s}});
    await p.setContent(`<html><body style="margin:0">${svg.replace('<svg ', `<svg width="${s}" height="${s}" `)}</body></html>`);
    await p.screenshot({path: path.join(T, `${s}.png`), omitBackground: true});
    await p.close();
  }
  await b.close();
  for (const s of [16, 24, 32, 48, 256]) fs.copyFileSync(path.join(T, `${s}.png`), path.join(A, `icon-${s}.png`));
  // Pack every size into one .ico, each from its own drawing (not shrunk from the big one).
  execFileSync('python3', ['-c', `
import sys
from PIL import Image
t, out, sizes = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3:]]
imgs = [Image.open(f"{t}/{s}.png").convert("RGBA") for s in sizes]
imgs[-1].save(out, format="ICO", sizes=[(s, s) for s in sizes], append_images=imgs[:-1])
`, T, path.join(A, 'icon.ico'), ...SIZES.map(String)], {stdio: 'inherit'});
  console.log('icons written to assets/');
})();
