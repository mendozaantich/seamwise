// Rasterize SVG files to PNG with the pre-installed Chromium (document figures at print resolution).
// usage: node tools/svg2png.js <scale> <in.svg> [<in2.svg> ...]   -> writes <in>.png next to each file
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const scale = parseFloat(process.argv[2]);
  const files = process.argv.slice(3);
  const browser = await chromium.launch();
  const page = await browser.newPage({ deviceScaleFactor: scale });
  for (const f of files) {
    const svg = fs.readFileSync(f, 'utf8');
    const m = svg.match(/viewBox="0 0 ([\d.]+) ([\d.]+)"/);
    const w = Math.ceil(parseFloat(m[1])), h = Math.ceil(parseFloat(m[2]));
    await page.setViewportSize({ width: w, height: h });
    const sized = svg.replace(/<svg ([^>]*?)width="[^"]*" height="[^"]*"/, `<svg $1width="${w}" height="${h}"`);
    await page.setContent(`<html><body style="margin:0">${sized}</body></html>`);
    await page.screenshot({ path: f.replace(/\.svg$/, '.png'), clip: { x: 0, y: 0, width: w, height: h } });
  }
  await browser.close();
})();
