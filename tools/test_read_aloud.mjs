/**
 * Headless checks for the site-wide read-aloud bar.
 *
 * Usage (from the repo root, with puppeteer-core installed and Chrome available):
 *   node tools/test_read_aloud.mjs
 *
 * speechSynthesis is mocked. The test fails if controls are missing, if speech
 * is not called, if a spoken piece is long enough for Chrome to cut it off,
 * or if navigation is read as page text.
 */
import http from 'http';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const CHROME = process.env.CHROME_PATH || '/usr/bin/google-chrome-stable';
const MAX_CHARS = 120;

const loaded = await import(process.env.PUPPETEER_CORE || 'puppeteer-core');
const puppeteer = loaded.default && loaded.default.launch ? loaded.default : loaded;

function contentType(file) {
  if (file.endsWith('.html')) return 'text/html; charset=utf-8';
  if (file.endsWith('.css')) return 'text/css; charset=utf-8';
  if (file.endsWith('.js')) return 'text/javascript; charset=utf-8';
  if (file.endsWith('.json')) return 'application/json';
  return 'application/octet-stream';
}

const extraRoutes = new Map();

function startServer() {
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    let rel = decodeURIComponent(url.pathname);
    if (extraRoutes.has(rel)) {
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      res.end(extraRoutes.get(rel));
      return;
    }
    if (rel === '/') rel = '/index.html';
    const file = path.normalize(path.join(ROOT, rel));
    if (!file.startsWith(ROOT) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) {
      res.writeHead(404);
      res.end('not found');
      return;
    }
    res.writeHead(200, { 'Content-Type': contentType(file) });
    fs.createReadStream(file).pipe(res);
  });
  return new Promise((resolve) => {
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      resolve({ server, port, origin: `http://127.0.0.1:${port}` });
    });
  });
}

const MOCK = `
(() => {
  const calls = [];
  window.__speechCalls = calls;
  function Utterance(text) {
    this.text = text;
    this.rate = 1;
    this.lang = '';
    this.voice = null;
    this.onend = null;
    this.onerror = null;
  }
  const synth = {
    speaking: false,
    pending: false,
    paused: false,
    _u: null,
    getVoices() {
      return [
        { name: 'Google US English', lang: 'en-US', localService: true },
        { name: 'Google português do Brasil', lang: 'pt-BR', localService: true }
      ];
    },
    speak(u) {
      calls.push({
        text: u.text,
        rate: u.rate,
        lang: u.lang,
        voiceLang: u.voice && u.voice.lang || ''
      });
      this._u = u;
      this.speaking = true;
      this.pending = false;
    },
    cancel() {
      const u = this._u;
      this._u = null;
      this.speaking = false;
      this.paused = false;
      if (u && u.onerror) u.onerror({ error: 'interrupted' });
    },
    pause() { this.paused = true; },
    resume() { this.paused = false; this.speaking = true; },
    addEventListener(type, fn) {
      if (type === 'voiceschanged') setTimeout(fn, 0);
    },
    _end() {
      const u = this._u;
      this._u = null;
      this.speaking = false;
      if (u && u.onend) u.onend();
    }
  };
  Object.defineProperty(window, 'SpeechSynthesisUtterance', {
    configurable: true,
    get() { return Utterance; }
  });
  Object.defineProperty(window, 'speechSynthesis', {
    configurable: true,
    get() { return synth; }
  });
})();
`;

const DISABLE = `
(() => {
  Object.defineProperty(window, 'speechSynthesis', { configurable: true, get() { return undefined; } });
  Object.defineProperty(window, 'SpeechSynthesisUtterance', { configurable: true, get() { return undefined; } });
})();
`;

function fixture(origin) {
  const long = ('word '.repeat(80)).trim() + '.';
  return `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<base href="${origin}/">
<link rel="stylesheet" href="read-aloud.css">
<script src="read-aloud.js" defer></script>
</head><body>
<nav><p><a href="index.html">↑ Grok index</a> · <a href="archive-grok-2.html">Part 2 →</a></p></nav>
<h1>Fixture title for the listener</h1>
<p id="first">Alpha sentence one. Alpha sentence two stays in English.</p>
<p id="second">Beta starts here and should be the tap target for reading.</p>
<p id="pt">Silêncio é estranho. Permite que entrem as mais estranhas coisas em nossas cabeças. Por exemplo, medo de assombração que todos sabemos que não existe.</p>
<p id="long">${long}</p>
<pre id="convo">Alex

Hello from Alex, this is the message he typed.

++

Grok

Hello from Grok, glad to be here.
</pre>
</body></html>`;
}

function lateFixture(origin) {
  return `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<base href="${origin}/">
<link rel="stylesheet" href="read-aloud.css">
<script src="read-aloud.js" defer></script>
</head><body>
<div id="text" class="convo-text"><div class="loading">Loading conversation…</div></div>
<script>
setTimeout(function () {
  document.getElementById('text').textContent = 'Claude\\n\\nLate content arrived for the listener.\\n\\nAlex\\n\\nI waited for the page to finish loading.';
}, 350);
</script>
</body></html>`;
}

function assert(cond, message) {
  if (!cond) throw new Error(message);
}

async function newPage(context, script) {
  const page = await context.newPage();
  await page.evaluateOnNewDocument((source) => {
    (0, eval)(source);
  }, script);
  return page;
}

async function drain(page, limit = 400) {
  for (let i = 0; i < limit; i++) {
    const speaking = await page.evaluate(() => {
      if (!window.speechSynthesis.speaking) return false;
      window.speechSynthesis._end();
      return true;
    });
    if (!speaking) break;
  }
  return page.evaluate(() => window.__speechCalls.slice());
}

async function waitForCall(page) {
  await page.waitForFunction(() => window.__speechCalls && window.__speechCalls.length > 0, { timeout: 5000 });
}

async function stepUntilText(page, needle, limit = 40) {
  const want = String(needle).toLowerCase();
  for (let i = 0; i < limit; i++) {
    try {
      await page.waitForFunction(() => window.speechSynthesis && window.speechSynthesis.speaking, { timeout: 2000 });
    } catch (e) {
      return page.evaluate((w) => (window.__speechCalls || []).map((c) => c.text).join(' ').toLowerCase().includes(w), want);
    }
    const found = await page.evaluate((w) => {
      const blob = (window.__speechCalls || []).map((c) => c.text).join(' ').toLowerCase();
      if (blob.includes(w)) return true;
      if (window.speechSynthesis.speaking) window.speechSynthesis._end();
      return false;
    }, want);
    if (found) return true;
  }
  return false;
}

async function main() {
  const failures = [];
  function check(name, fn) {
    return fn().then(
      () => console.log('ok  ' + name),
      (err) => {
        console.error('FAIL ' + name + '\n     ' + err.message);
        failures.push(name + ': ' + err.message);
      }
    );
  }

  const { server, origin } = await startServer();
  const browser = await puppeteer.launch({
    executablePath: CHROME,
    headless: 'new',
    args: ['--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage']
  });

  try {
    const context = await browser.createBrowserContext();

    extraRoutes.set('/__fixture.html', fixture(origin));
    extraRoutes.set('/__late.html', lateFixture(origin));

    await check('fixture controls, chunking, speakers, portuguese, tap, speed', async () => {
      const page = await newPage(context, MOCK);
      await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
      await page.goto(origin + '/__fixture.html', { waitUntil: 'load' });
      await page.waitForSelector('#read-aloud-bar');
      const ui = await page.evaluate(() => {
        const bar = document.getElementById('read-aloud-bar');
        const play = document.getElementById('read-aloud-play');
        const pause = document.getElementById('read-aloud-pause');
        const stop = document.getElementById('read-aloud-stop');
        const style = getComputedStyle(bar);
        const playStyle = getComputedStyle(play);
        const rect = bar.getBoundingClientRect();
        const buttons = [...bar.querySelectorAll('button')].map((b) => ({
          text: b.textContent,
          h: b.getBoundingClientRect().height,
          w: b.getBoundingClientRect().width,
          size: parseFloat(getComputedStyle(b).fontSize)
        }));
        return {
          labels: [play.textContent, pause.textContent, stop.textContent],
          position: style.position,
          bottom: rect.bottom,
          inner: window.innerHeight,
          font: parseFloat(playStyle.fontWeight),
          size: parseFloat(playStyle.fontSize),
          buttons,
          speeds: [...bar.querySelectorAll('button.speed')].map((b) => b.textContent),
          spacer: document.getElementById('read-aloud-spacer').style.height,
          barH: bar.offsetHeight,
          inSource: document.documentElement.outerHTML.includes('>Play<')
        };
      });
      assert(ui.labels.join(',') === 'Play,Pause,Stop', 'labels ' + ui.labels.join(','));
      assert(ui.position === 'fixed', 'bar is not fixed');
      assert(Math.abs(ui.bottom - ui.inner) < 2, 'bar is not on the bottom edge');
      assert(ui.size >= 20, 'play font ' + ui.size + 'px is under 20px');
      assert(ui.font >= 700, 'play is not bold');
      for (const b of ui.buttons) {
        assert(b.h >= 48 && b.w >= 48, b.text + ' target ' + b.w + 'x' + b.h);
        assert(b.size >= 17, b.text + ' font ' + b.size);
      }
      assert(ui.speeds.join(' ') === '0.75× 1× 1.25× 1.5×', 'speeds ' + ui.speeds.join(' '));
      assert(parseFloat(ui.spacer) >= ui.barH - 1, 'spacer does not clear the bar');
      // The buttons exist in the live DOM. The static fixture source has no Play label;
      // outerHTML after boot does, which is expected. Checked against the file below.

      await page.click('#read-aloud-play');
      await waitForCall(page);
      const calls = await drain(page);
      const texts = calls.map((c) => c.text);
      const joined = texts.join(' | ');
      assert(calls.length > 5, 'too few utterances: ' + calls.length);
      for (const c of calls) {
        assert(c.text.length <= MAX_CHARS, 'chunk longer than ' + MAX_CHARS + ': ' + c.text.length + ' ' + c.text.slice(0, 80));
      }
      assert(!/Grok index/.test(joined), 'navigation was spoken: ' + joined.slice(0, 200));
      assert(!texts.some((t) => t.trim() === '++'), 'separator was spoken');
      assert(texts.some((t) => t === 'Alex.'), 'Alex was not announced: ' + texts.slice(0, 12).join(' / '));
      assert(texts.some((t) => t.includes('Hello from Alex')), 'Alex message missing');
      assert(texts.some((t) => t === 'Grok.'), 'Grok was not announced');
      assert(texts.some((t) => t.includes('Hello from Grok')), 'Grok message missing');
      assert(texts.indexOf('Alex.') < texts.findIndex((t) => t.includes('Hello from Alex')), 'Alex announced after his text');
      const pt = calls.filter((c) => /[Ss]il[eê]ncio|estranh|cabeças|nao existe|não existe/i.test(c.text));
      assert(pt.length > 0, 'portuguese passage was not spoken');
      for (const c of pt) {
        assert(c.lang === 'pt-BR', 'portuguese chunk lang ' + c.lang + ' for ' + c.text);
        assert(c.voiceLang === 'pt-BR', 'portuguese voice ' + c.voiceLang);
      }
      const en = calls.find((c) => c.text.includes('Alpha sentence'));
      assert(en && en.lang === 'en-US' && en.voiceLang === 'en-US', 'english voice was not selected');
      const longBits = calls.filter((c) => c.text.startsWith('word word'));
      assert(longBits.length >= 3, 'long paragraph was not split, pieces ' + longBits.length);

      await page.evaluate(() => { window.__speechCalls.length = 0; });
      await page.click('#second');
      await waitForCall(page);
      const tapped = await page.evaluate(() => window.__speechCalls[0].text);
      assert(tapped.includes('Beta starts here'), 'tap did not start at the paragraph: ' + tapped);
      assert(!tapped.includes('Alpha'), 'tap included earlier text: ' + tapped);
      const highlighted = await page.evaluate(() => {
        const el = document.getElementById('second');
        return el.classList.contains('read-aloud-current') ||
          !!(window.CSS && CSS.highlights && CSS.highlights.has('read-aloud'));
      });
      assert(highlighted, 'the paragraph being read is not highlighted');

      await page.click('#read-aloud-stop');
      await page.evaluate(() => { window.__speechCalls.length = 0; });
      await page.click('button.speed[data-rate="1.5"]');
      await page.click('#read-aloud-play');
      await waitForCall(page);
      const rated = await page.evaluate(() => window.__speechCalls[0]);
      assert(Math.abs(rated.rate - 1.5) < 0.001, 'rate was ' + rated.rate);

      await page.evaluate(() => { window.__speechCalls.length = 0; });
      await page.click('#read-aloud-pause');
      await page.waitForFunction(() => document.getElementById('read-aloud-pause').textContent === 'Resume');
      await new Promise((r) => setTimeout(r, 150));
      const duringPause = await page.evaluate(() => window.__speechCalls.length);
      assert(duringPause === 0, 'speech continued while paused');
      await page.click('#read-aloud-pause');
      await waitForCall(page);
      const resumed = await page.evaluate(() => window.__speechCalls[0].text);
      assert(resumed === rated.text, 'resume did not continue the same piece');

      await page.click('#read-aloud-stop');
      const stopped = await page.evaluate(() => ({
        state: document.getElementById('read-aloud-bar').dataset.state,
        pause: document.getElementById('read-aloud-pause').textContent,
        lit: document.querySelectorAll('.read-aloud-current').length,
        highlight: !!(window.CSS && CSS.highlights && CSS.highlights.has('read-aloud'))
      }));
      assert(stopped.state === 'stopped', 'state ' + stopped.state);
      assert(stopped.pause === 'Pause', 'pause label ' + stopped.pause);
      assert(stopped.lit === 0 && !stopped.highlight, 'highlight remained after stop');

      // Late-loading conversation text: press Play while it still says Loading.
      const late = await newPage(context, MOCK);
      await late.setViewport({ width: 1280, height: 800 });
      await late.goto(origin + '/__late.html', { waitUntil: 'domcontentloaded' });
      await late.waitForSelector('#read-aloud-play');
      await late.evaluate(() => document.getElementById('read-aloud-play').click());
      const heardLateLoad = await stepUntilText(late, 'Late content arrived', 12);
      if (!heardLateLoad) {
        const dump = await late.evaluate(() => ({
          calls: (window.__speechCalls || []).map((c) => c.text),
          state: document.getElementById('read-aloud-bar').dataset.state,
          text: document.getElementById('text').textContent.slice(0, 180)
        }));
        throw new Error('late text was not read ' + JSON.stringify(dump));
      }
      const lateCalls = await drain(late);
      const lateText = lateCalls.map((c) => c.text).join(' | ');
      assert(lateText.includes('Claude.'), 'late speaker missing: ' + lateText.slice(0, 300));
      assert(lateText.includes('Late content arrived for the listener.'), 'late body missing');
      assert(!lateText.includes('Loading'), 'placeholder was spoken: ' + lateText.slice(0, 200));
      await late.close();
      await page.close();
    });

    const pages = [
      ['introduction', '/introduction-by-ai.html', 'Introduction: An AI'],
      ['archive part', '/archive-grok-1.html', 'Personal Growth'],
      ['conversation shell', '/conversation.html', null],
      ['model list', '/grok.html', null],
      ['full-text index', '/full-text/index.html', 'Complete verbatim'],
      ['full-text alex', '/full-text/alex.html', 'his own words'],
      ['home', '/index.html', 'Titanium'],
      ['idea map', '/idea-map.html', null],
      ['reader questions', '/reader-questions.html', null],
      ['search', '/search.html', null],
      ['subject map', '/subject-map.html', 'Subject map']
    ];

    for (const [name, url, needle] of pages) {
      await check('bar on ' + name, async () => {
        const page = await newPage(context, MOCK);
        await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
        await page.goto(origin + url, { waitUntil: 'domcontentloaded', timeout: 120000 });
        await page.waitForSelector('#read-aloud-bar', { timeout: 15000 });
        const info = await page.evaluate(() => {
          const bar = document.getElementById('read-aloud-bar');
          const play = document.getElementById('read-aloud-play');
          const r = bar.getBoundingClientRect();
          return {
            play: play.textContent,
            pause: document.getElementById('read-aloud-pause').textContent,
            stop: document.getElementById('read-aloud-stop').textContent,
            fixed: getComputedStyle(bar).position,
            font: parseFloat(getComputedStyle(play).fontSize),
            height: play.getBoundingClientRect().height,
            onBottom: Math.abs(r.bottom - window.innerHeight) < 2,
            scripts: document.querySelector('script[src$="read-aloud.js"]') !== null
          };
        });
        assert(info.play === 'Play' && info.pause === 'Pause' && info.stop === 'Stop', JSON.stringify(info));
        assert(info.fixed === 'fixed' && info.onBottom, 'bar placement');
        assert(info.font >= 20 && info.height >= 48, 'tap size ' + info.font + '/' + info.height);
        assert(info.scripts, 'script tag missing');
        if (needle) {
          await page.evaluate(() => { window.__speechCalls.length = 0; });
          await page.evaluate(() => document.getElementById('read-aloud-play').click());
          await waitForCall(page);
          if (name === 'introduction') {
            await page.screenshot({ path: '/opt/cursor/artifacts/read-aloud-mobile.png' });
          }
          const heard = await stepUntilText(page, needle, 12);
          assert(heard, name + ' did not reach "' + needle + '"');
          const blob = await page.evaluate((want) => {
            const calls = window.__speechCalls || [];
            return {
              text: calls.map((c) => c.text).join(' '),
              tooLong: calls.filter((c) => c.text.length > 120).map((c) => c.text.slice(0, 40))
            };
          }, needle);
          void heard;
          assert(blob.tooLong.length === 0, 'long chunk on ' + name + ': ' + blob.tooLong.join(' | '));
          assert(blob.text.toLowerCase().includes(needle.toLowerCase()), name + ' did not read page text: ' + blob.text.slice(0, 240));
          // Archive nav must not be the thing we read first.
          if (name === 'archive part') {
            assert(!/Grok index/.test(blob.text), 'archive nav spoken: ' + blob.text.slice(0, 240));
          }
        }
        await page.close();
      });
    }

    await check('archive announces the speaker before the message', async () => {
      const page = await newPage(context, MOCK);
      await page.goto(origin + '/archive-grok-1.html', { waitUntil: 'domcontentloaded', timeout: 60000 });
      await page.waitForSelector('#read-aloud-play');
      await page.click('#read-aloud-play');
      await waitForCall(page);
      const calls = [];
      for (let i = 0; i < 25; i++) {
        const row = await page.evaluate(() => {
          const c = window.__speechCalls[window.__speechCalls.length - 1];
          const speaking = window.speechSynthesis.speaking;
          if (speaking) window.speechSynthesis._end();
          return c;
        });
        calls.push(row);
        if (calls.some((c) => c && c.text && c.text.includes('feeling better'))) break;
      }
      const texts = calls.filter(Boolean).map((c) => c.text);
      const alex = texts.indexOf('Alex.');
      const body = texts.findIndex((t) => t.includes('feeling better'));
      assert(alex !== -1 && body !== -1 && alex < body, 'speaker order ' + texts.join(' / '));
      await page.close();
    });

    await check('conversation page reads text that arrives after load', async () => {
      const page = await newPage(context, MOCK);
      await page.setRequestInterception(true);
      page.on('request', (req) => {
        const url = req.url();
        if (/firestore|googleapis|gstatic|firebase/.test(url)) req.abort();
        else req.continue();
      });
      await page.goto(origin + '/conversation.html', { waitUntil: 'domcontentloaded', timeout: 30000 });
      await page.waitForSelector('#read-aloud-bar');
      await page.evaluate(() => {
        document.getElementById('text').textContent = 'Grok\n\nThe answer loaded from the archive store.\n\nAlex\n\nThank you, that was the part I wanted to hear.';
      });
      await page.evaluate(() => document.getElementById('read-aloud-play').click());
      const heardLate = await stepUntilText(page, 'loaded from the archive store', 20);
      if (!heardLate) {
        const dump = await page.evaluate(() => ({
          calls: (window.__speechCalls || []).map((c) => c.text),
          state: document.getElementById('read-aloud-bar').dataset.state,
          text: (document.getElementById('text').textContent || '').slice(0, 200)
        }));
        throw new Error('conversation text that arrived after load was not read ' + JSON.stringify(dump));
      }
      const texts = (await drain(page)).map((c) => c.text);
      assert(texts.includes('Grok.'), 'Grok label missing ' + texts.slice(0, 8).join(' / '));
      assert(texts.includes('Alex.'), 'Alex label missing ' + texts.join(' / '));
      const g = texts.indexOf('Grok.');
      const body = texts.findIndex((t) => t.includes('loaded from the archive store'));
      assert(g !== -1 && g < body, 'order ' + texts.join(' / '));
      await page.close();
    });

    await check('speed is remembered', async () => {
      const page = await newPage(context, MOCK);
      await page.goto(origin + '/introduction-by-ai.html', { waitUntil: 'domcontentloaded' });
      await page.waitForSelector('button.speed[data-rate="0.75"]');
      await page.click('button.speed[data-rate="0.75"]');
      await page.reload({ waitUntil: 'domcontentloaded' });
      await page.waitForSelector('button.speed[data-rate="0.75"]');
      const pressed = await page.$eval('button.speed[data-rate="0.75"]', (el) => el.getAttribute('aria-pressed'));
      assert(pressed === 'true', '0.75 was not restored');
      await page.close();
    });

    await check('static pages do not contain the control labels', async () => {
      for (const rel of ['introduction-by-ai.html', 'archive-grok-1.html', 'full-text/alex.html', 'conversation.html', 'subject-map.html']) {
        const text = fs.readFileSync(path.join(ROOT, rel), 'utf8');
        assert(!text.includes('>Play<') && !text.includes('>Pause<') && !text.includes('id="read-aloud-bar"'), rel + ' has control markup in the file');
        assert(text.includes('read-aloud.js') && text.includes('read-aloud.css'), rel + ' missing include');
      }
      const full = fs.readFileSync(path.join(ROOT, 'full-text/index.html'), 'utf8');
      assert(full.includes('src="../read-aloud.js"'), 'full-text script path');
      const rootPage = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
      assert(rootPage.includes('src="read-aloud.js"') && !rootPage.includes('src="../read-aloud.js"'), 'home script path');
    });

    await check('tapping a later paragraph scrolls it toward the bar', async () => {
      const page = await newPage(context, MOCK);
      await page.setViewport({ width: 390, height: 700, isMobile: true });
      await page.goto(origin + '/introduction-by-ai.html', { waitUntil: 'domcontentloaded' });
      await page.waitForSelector('#read-aloud-bar');
      const before = await page.evaluate(() => window.scrollY);
      await page.evaluate(() => {
        const nodes = [...document.querySelectorAll('main p')];
        nodes[nodes.length - 1].click();
      });
      await page.waitForFunction(() => window.__speechCalls.length > 0);
      await new Promise((r) => setTimeout(r, 400));
      const after = await page.evaluate(() => window.scrollY);
      assert(after > before + 50, 'did not scroll (before ' + before + ' after ' + after + ')');
      await page.close();
    });

    await context.close();

    await check('controls stay hidden when speechSynthesis is missing', async () => {
      const quiet = await browser.createBrowserContext();
      const page = await newPage(quiet, DISABLE);
      await page.goto(origin + '/introduction-by-ai.html', { waitUntil: 'domcontentloaded' });
      await new Promise((r) => setTimeout(r, 300));
      const present = await page.evaluate(() => !!document.getElementById('read-aloud-bar'));
      assert(!present, 'bar was shown without speechSynthesis');
      const untouched = await page.evaluate(() => !document.body.classList.contains('read-aloud-ready'));
      assert(untouched, 'body was marked ready without speech');
      await quiet.close();
    });
  } finally {
    await browser.close();
    server.close();
  }

  if (failures.length) {
    console.error('\n' + failures.length + ' failed');
    process.exit(1);
  }
  console.log('\nAll read-aloud checks passed.');
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
