// Screenshots of the live site for review (desktop + phone). Usage: node shots.js BASE_URL OUT_DIR
const { chromium } = require('playwright');
const [base, out] = process.argv.slice(2);
(async () => {
  const b = await chromium.launch();
  const pages = [['home', '/'], ['rec', '/r/157-10011-10121/'], ['rec2', '/r/104-10012-10024/'], ['browse', '/browse/'], ['search', '/search/?q=mexico%20city'], ['hidden', '/hidden/']];
  for (const [vw, w, h] of [['d', 1440, 900], ['m', 390, 844]]) {
    const p = await b.newPage({ viewport: { width: w, height: h } });
    p.on('pageerror', e => console.log('PAGE ERROR', e.message));
    p.on('requestfailed', r => console.log('FAILED', r.url()));
    for (const [n, u] of pages) {
      await p.goto(base + u, { waitUntil: 'networkidle' }).catch(e => console.log('nav', e.message));
      await p.waitForTimeout(2500);
      if (n.startsWith('rec')) {
        const s = await p.$('.slider');
        if (s) { const bb = await s.boundingBox(); await p.mouse.click(bb.x + bb.width * 0.3, bb.y + bb.height * 0.3); }
        await p.waitForTimeout(800);
      }
      if (n.startsWith('rec')) { const w = await p.$('#work'); if (w) await w.screenshot({ path: `${out}/${vw}-${n}-viewer.png` }); }
      await p.screenshot({ path: `${out}/${vw}-${n}.png`, fullPage: !n.startsWith('rec') && vw === 'd' ? true : n.startsWith('rec') && vw === 'm' });
    }
  }
  await b.close();
})();
