#!/usr/bin/env node
// Does every slide fit the phone? Opens recaps in a real browser at several screen sizes and reports slides whose content runs under the
// buttons, off an edge or into the player, or that had to shrink until the text is hard to read.
// Usage: PW=/path/to/playwright node scripts/check_slides.js chromium|firefox|webkit page.html...   (exit code 1 if anything doesn't fit)
const pw = require(process.env.PW || 'playwright'), path = require('path');
const SIZES = [[320, 568], [360, 640], [375, 667], [390, 844], [430, 932], [844, 390], [1280, 800]];
const [, , engine, ...pages] = process.argv;
const check = () => [...document.querySelectorAll('section')].flatMap(s => {
  const d = s.querySelector(':scope>div'), b = d.getBoundingClientRect(), o = s.getBoundingClientRect(), bad = [], name = s.className.split(' ')[0], zoom = +(d.style.zoom || 1);
  const np = s.querySelector('.np'), floor = np && getComputedStyle(np).display !== 'none' ? np.offsetTop : o.height;
  if (b.top - o.top < (innerHeight > 480 ? 68 : 14)) bad.push(`top ${Math.round(b.top - o.top)}px`);
  if (b.bottom - o.top > floor + 1) bad.push(`${Math.round(b.bottom - o.top - floor)}px too tall`);
  for (const e of d.querySelectorAll('h1,p,button,.pic,.rec,.sig,.guess,.versus,.dial,.rl,.podium,.tiles,.spines,.chart,.card,.emb,.achs')) {
    const r = e.getBoundingClientRect();
    if (r.width && !e.closest('[aria-hidden=true]') && (r.left < -1 || r.right > innerWidth + 1 || e.matches('h1') && r.left + e.scrollWidth * zoom > innerWidth + 1)) bad.push(`${e.tagName}.${e.className} off the side`);
  }
  if (zoom < (innerHeight > 600 ? .7 : .5) && name !== 'summary') bad.push(`shrunk to ${zoom}`);
  return bad.length ? [`${name}: ${[...new Set(bad)].join(', ')}`] : [];
});
(async () => {
  const b = await pw[engine].launch(process.env.BROWSER ? { executablePath: process.env.BROWSER } : {});
  let fails = 0, slides = 0;
  const jobs = pages.flatMap(p => SIZES.map(z => [p, z]));
  await Promise.all([0, 1, 2, 3].map(async () => {
    for (let j; (j = jobs.shift());) {
      const [p, [width, height]] = j, page = await b.newPage({ viewport: { width, height }, reducedMotion: 'reduce' });
      page.on('pageerror', err => { fails++; console.log(`${engine} ${p}: ${err.message}`); });
      await page.goto('file://' + path.resolve(p));
      await page.waitForSelector('#load.ready', { timeout: 12000 });
      const bad = await page.evaluate(check);
      const n = await page.evaluate(() => document.querySelectorAll('section').length);
      slides += n;
      fails += bad.length;
      bad.forEach(x => console.log(`${engine} ${width}x${height} ${p.split('/').slice(-2)[0]} ${x}`));
      await page.close();
    }
  }));
  await b.close();
  console.log(`${engine}: ${slides} slides checked, ${fails} problems`);
  process.exit(fails ? 1 : 0);
})();
