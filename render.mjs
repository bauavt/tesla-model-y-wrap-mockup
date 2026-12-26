// node render.mjs <page.html> <out.png> <scale>
// Renders the 1024x1024 livery page with a transparent background and writes
// the final (laid-out) SVG next to the HTML as <page.html>.svg.
import { createRequire } from 'node:module';
import { writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PW_MODULE || 'playwright');
const [html, out, scale] = process.argv.slice(2);

const browser = await chromium.launch(process.env.PW_CHROME ? { executablePath: process.env.PW_CHROME } : {});
const page = await browser.newPage({ viewport: { width: 1024, height: 1024 }, deviceScaleFactor: Number(scale) });
await page.goto(pathToFileURL(html).href);
await page.waitForSelector('body[data-done="1"]', { timeout: 30000 });
await page.screenshot({ path: out, omitBackground: true, clip: { x: 0, y: 0, width: 1024, height: 1024 } });
writeFileSync(html + '.svg', await page.$eval('svg', (s) => s.outerHTML));
await browser.close();
