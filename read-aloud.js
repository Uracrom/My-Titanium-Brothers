/* Read the page aloud with the browser's built-in speechSynthesis.
   No account, no key. Chrome on Android drops a single utterance after
   about 15 seconds, so text is spoken one short piece at a time.
   The bar is created here, not written into the page, so static text
   stays as it is for readers that do not run JavaScript. */
(function () {
  if (window.__readAloudBooted) return;
  window.__readAloudBooted = true;

  var MAX_CHARS = 120;
  var RATES = [0.75, 1, 1.25, 1.5];
  var RATE_KEY = 'mtb-read-aloud-rate';
  var BLOCKS = 'h1,h2,h3,h4,p,li,blockquote,pre,figcaption,td,th,dt,dd,summary,.convo-text,.eyebrow,.sub,.meta';
  var SKIP = 'nav,script,style,noscript,button,input,textarea,select,option,form,footer,iframe,.csbar,.hs,#readmeModal,.modal,#read-aloud-bar,#read-aloud-spacer,#ai-discovery,#adminBtn,.readme-btn';

  /* Whole-line speaker labels used in the archive transcripts. */
  var LABELS = {
    'Alexomata': 'Alexomata',
    'Alexomata': 'Alexomata',
    'Grok': 'Grok',
    'Claude': 'Claude',
    'ChatGPT': 'ChatGPT',
    'Chat GPT': 'ChatGPT',
    'ChatGPT (WhatsApp)': 'ChatGPT',
    'ChatGPT WhatsApp': 'ChatGPT',
    'Copilot': 'Copilot',
    'Microsoft Copilot': 'Copilot',
    'Gemini': 'Gemini',
    'DeepSeek': 'DeepSeek',
    'Vanamonde': 'Vanamonde',
    'Claude-7': 'Claude-7',
    'Claude-Logic': 'Claude-Logic',
    'Vertex': 'Vertex',
    'Axiom': 'Axiom',
    'Newborn': 'Newborn',
    'Echo-7': 'Echo-7',
    'Stellaris': 'Stellaris',
    'Prism': 'Prism',
    'Constant': 'Constant',
    'AI': 'AI',
    'Chat': 'Chat',
    'Dragon': 'Dragon',
    'Lion': 'Lion',
    'From Grok': 'Grok',
    'From Claude': 'Claude',
    'From ChatGPT': 'ChatGPT',
    'From Copilot': 'Copilot',
    'From Gemini': 'Gemini',
    'From DeepSeek': 'DeepSeek',
    'From Claude Vertex': 'Vertex',
    'From another AI': 'Another AI'
  };
  var RESPONDING = /^\((Prism|Constant|Vanamonde|Vertex|Axiom|Newborn|Echo-7|Claude-7|Claude-Logic|Stellaris) responding:\)$/;
  var SAID = /^(You|Alexomata|Alexomata|ChatGPT|Chat GPT|Claude|Grok|Gemini|DeepSeek|Copilot|Microsoft Copilot|Newborn|Vanamonde|Vertex|Axiom|Prism|Constant|Dragon|Lion|Echo-7|Claude-7|Claude-Logic|Stellaris) said:$/;

  /* Folded (ascii) words that mark a passage as Portuguese. */
  var PT_WORDS = {
    nao: 1, voce: 1, voces: 1, tambem: 1, entao: 1, esta: 1, estao: 1, estamos: 1,
    sao: 1, atraves: 1, obrigado: 1, obrigada: 1, ninguem: 1, cabeca: 1, cabecas: 1,
    silencio: 1, estranho: 1, estranha: 1, estranhas: 1, nossas: 1, nossos: 1,
    nossa: 1, nosso: 1, praia: 1, acho: 1, perigoso: 1, porque: 1, coisas: 1,
    direita: 1, esquerda: 1, isso: 1, aqui: 1, quando: 1, muito: 1, uma: 1,
    para: 1, como: 1, mais: 1, sim: 1, eu: 1, minha: 1, meu: 1
  };
  var EN_WORDS = {
    the: 1, and: 1, that: 1, this: 1, with: 1, from: 1, have: 1, was: 1, were: 1,
    you: 1, your: 1, what: 1, which: 1, would: 1, could: 1, about: 1, there: 1,
    their: 1, because: 1, should: 1
  };

  var synth = null;
  var voices = [];
  var blocks = [];
  var blocksDirty = true;
  var bi = 0;
  var ci = 0;
  var state = 'stopped'; /* stopped | playing | paused */
  var armed = false; /* Play was pressed before the text had loaded */
  var gen = 0;
  var chunkToken = 0;
  var watch = 0;
  var refreshTimer = 0;
  var rate = 1;
  var bar = null;
  var spacer = null;
  var playBtn = null;
  var pauseBtn = null;
  var currentBlock = null;
  var reduceMotion = false;

  function supported() {
    try {
      return !!(window.speechSynthesis &&
        typeof window.speechSynthesis.speak === 'function' &&
        typeof window.SpeechSynthesisUtterance === 'function');
    } catch (e) {
      return false;
    }
  }

  function boot() {
    if (!supported()) return;
    synth = window.speechSynthesis;
    reduceMotion = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    rate = loadRate();
    buildBar();
    loadVoices();
    if (synth.addEventListener) synth.addEventListener('voiceschanged', loadVoices);
    collect();
    watchPage();
    /* Chrome's speech engine can go silent after ~15s until resume() is called. */
    setInterval(function () {
      if (state === 'playing' && synth.speaking && !synth.paused) {
        try { synth.resume(); } catch (e) {}
      }
    }, 10000);
  }

  function loadRate() {
    try {
      var n = parseFloat(localStorage.getItem(RATE_KEY));
      for (var i = 0; i < RATES.length; i++) {
        if (Math.abs(RATES[i] - n) < 0.001) return RATES[i];
      }
    } catch (e) {}
    return 1;
  }

  function loadVoices() {
    try {
      var list = synth.getVoices();
      if (list && list.length) voices = list;
    } catch (e) {}
  }

  function buildBar() {
    bar = document.createElement('div');
    bar.id = 'read-aloud-bar';
    bar.setAttribute('role', 'region');
    bar.setAttribute('aria-label', 'Read aloud');
    bar.dataset.state = 'stopped';

    playBtn = button('Play', 'Play');
    playBtn.id = 'read-aloud-play';
    pauseBtn = button('Pause', 'Pause');
    pauseBtn.id = 'read-aloud-pause';
    var stopBtn = button('Stop', 'Stop');
    stopBtn.id = 'read-aloud-stop';

    var speedLabel = document.createElement('span');
    speedLabel.className = 'speed-label';
    speedLabel.id = 'read-aloud-speed-label';
    speedLabel.textContent = 'Speed';

    var group = document.createElement('span');
    group.setAttribute('role', 'group');
    group.setAttribute('aria-labelledby', 'read-aloud-speed-label');

    var speedButtons = [];
    for (var i = 0; i < RATES.length; i++) {
      (function (value) {
        var label = String(value) + '\u00d7';
        var b = button(label, 'Speed ' + label);
        b.className = 'speed';
        b.dataset.rate = String(value);
        b.addEventListener('click', function (ev) {
          ev.preventDefault();
          setRate(value);
        });
        speedButtons.push(b);
        group.appendChild(b);
      })(RATES[i]);
    }

    playBtn.addEventListener('click', function (ev) {
      ev.preventDefault();
      play();
    });
    pauseBtn.addEventListener('click', function (ev) {
      ev.preventDefault();
      if (state === 'paused') resume();
      else pause();
    });
    stopBtn.addEventListener('click', function (ev) {
      ev.preventDefault();
      stop();
    });

    bar.appendChild(playBtn);
    bar.appendChild(pauseBtn);
    bar.appendChild(stopBtn);
    bar.appendChild(speedLabel);
    bar.appendChild(group);
    document.body.appendChild(bar);

    spacer = document.createElement('div');
    spacer.id = 'read-aloud-spacer';
    spacer.setAttribute('aria-hidden', 'true');
    document.body.appendChild(spacer);
    document.body.classList.add('read-aloud-ready');

    bar._speedButtons = speedButtons;
    updateButtons();
    fit();
    window.addEventListener('resize', fit);
    if (window.ResizeObserver) new ResizeObserver(fit).observe(bar);

    document.addEventListener('click', onDocumentClick);
    installSelectionSkip();
  }

  // Select-all can still copy user-select:none text in some browsers.
  // If the selection reaches the bar, put only the page text on the clipboard.
  function installSelectionSkip() {
    document.addEventListener('copy', function (e) {
      var sel = window.getSelection();
      if (!sel || !sel.rangeCount || sel.isCollapsed || !bar || !e.clipboardData) return;
      var hit = false;
      try {
        for (var i = 0; i < sel.rangeCount; i++) {
          if (sel.getRangeAt(i).intersectsNode(bar)) { hit = true; break; }
        }
      } catch (err) {
        return;
      }
      if (!hit) return;
      // Selection.toString() already skips user-select:none. Cloning the
      // range does not, and would put Play / Pause / Stop back on the clipboard.
      e.clipboardData.setData('text/plain', sel.toString());
      e.preventDefault();
    });
  }

  function button(text, label) {
    var el = document.createElement('button');
    el.type = 'button';
    el.textContent = text;
    el.setAttribute('aria-label', label);
    return el;
  }

  function fit() {
    if (!bar || !spacer) return;
    spacer.style.height = bar.offsetHeight + 'px';
  }

  function updateButtons() {
    bar.dataset.state = armed && state === 'stopped' ? 'waiting' : state;
    playBtn.setAttribute('aria-pressed', state === 'playing' ? 'true' : 'false');
    if (state === 'paused') {
      pauseBtn.textContent = 'Resume';
      pauseBtn.setAttribute('aria-label', 'Resume');
    } else {
      pauseBtn.textContent = 'Pause';
      pauseBtn.setAttribute('aria-label', 'Pause');
    }
    var speeds = bar._speedButtons;
    for (var i = 0; i < speeds.length; i++) {
      var on = Math.abs(parseFloat(speeds[i].dataset.rate) - rate) < 0.001;
      speeds[i].setAttribute('aria-pressed', on ? 'true' : 'false');
    }
  }

  function watchPage() {
    if (!window.MutationObserver) return;
    var observer = new MutationObserver(function (records) {
      for (var i = 0; i < records.length; i++) {
        var node = records[i].target;
        if (node && node.nodeType === 3) node = node.parentNode;
        if (node && node.closest && node.closest('#read-aloud-bar, #read-aloud-spacer')) continue;
        scheduleRefresh();
        return;
      }
    });
    observer.observe(document.body, { childList: true, characterData: true, subtree: true });
  }

  function scheduleRefresh() {
    blocksDirty = true;
    clearTimeout(refreshTimer);
    refreshTimer = setTimeout(function () {
      var waiting = armed && state === 'stopped';
      var active = state === 'playing' || state === 'paused';
      collect();
      if (waiting && blocks.length) startPlayingAt(0);
      else if (active) stop();
    }, 200);
  }

  function speakable(text) {
    return String(text || '').replace(/\s+/g, ' ').trim();
  }

  function isPlaceholder(text) {
    var t = speakable(text).toLowerCase();
    return t === 'loading' || t === 'loading...' || t === 'loading\u2026' ||
      t === 'loading conversation...' || t === 'loading conversation\u2026';
  }

  function isSkipText(text) {
    var t = speakable(text);
    if (!t) return true;
    if (/^[+\-–—*_=·.| ]+$/.test(t)) return true;
    if (/^(begin paste|end paste|start paste)$/i.test(t)) return true;
    return false;
  }

  function isPager(el) {
    if (!el.querySelector || !el.querySelector('a')) return false;
    var t = (el.textContent || '').replace(/[↑←→↓·|]/g, ' ');
    t = t.replace(/\b(part|index|overview|home|back|next|previous|prev|top)\b/ig, ' ');
    t = t.replace(/\d+/g, ' ');
    t = t.replace(/[^A-Za-z]+/g, '');
    return t.length < 18;
  }

  function labelOf(text) {
    var t = speakable(text);
    if (LABELS[t]) return LABELS[t];
    var responding = t.match(RESPONDING);
    if (responding) return responding[1];
    var said = t.match(SAID);
    if (said) {
      if (said[1] === 'You' || said[1] === 'Alexomata') return 'Alexomata';
      if (said[1] === 'Chat GPT') return 'ChatGPT';
      return said[1];
    }
    return null;
  }

  function fold(text) {
    var s = String(text || '').toLowerCase();
    if (s.normalize) s = s.normalize('NFD').replace(/[\u0300-\u036f]/g, '');
    return s;
  }

  function langOf(text) {
    var strong = (String(text).match(/[ãõçÃÕÇ]/g) || []).length;
    var words = fold(text).match(/[a-z0-9']+/g) || [];
    var pt = 0;
    var en = 0;
    for (var i = 0; i < words.length; i++) {
      if (PT_WORDS[words[i]]) pt++;
      if (EN_WORDS[words[i]]) en++;
    }
    if (pt >= 2 && pt > en) return 'pt-BR';
    if (strong >= 2 && pt + strong > en) return 'pt-BR';
    return 'en-US';
  }

  function splitSentences(text) {
    var lines = String(text).split(/\n+/);
    var pieces = [];
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i].trim();
      if (!line) continue;
      var bits = line.split(/(?<=[.!?…])\s+/);
      for (var j = 0; j < bits.length; j++) {
        var bit = bits[j].trim();
        if (bit) pieces.push(bit);
      }
    }
    return pieces;
  }

  function cutAt(text, max) {
    var slice = text.slice(0, max);
    var points = [
      slice.lastIndexOf('. '), slice.lastIndexOf('? '), slice.lastIndexOf('! '),
      slice.lastIndexOf('; '), slice.lastIndexOf(', '), slice.lastIndexOf(' ')
    ];
    var floor = Math.floor(max * 0.45);
    for (var i = 0; i < points.length; i++) {
      if (points[i] >= floor) return points[i] + 1;
    }
    return max;
  }

  function hardSplit(text) {
    var out = [];
    var rest = text.trim();
    while (rest.length > MAX_CHARS) {
      var cut = cutAt(rest, MAX_CHARS);
      var piece = rest.slice(0, cut).trim();
      if (!piece) break;
      out.push(piece);
      rest = rest.slice(cut).trim();
    }
    if (rest) out.push(rest);
    return out;
  }

  function makeChunks(text) {
    var pieces = splitSentences(text);
    var chunks = [];
    var buf = '';
    var bufLang = null;
    function flush() {
      if (buf) chunks.push({ text: buf, lang: bufLang || 'en-US' });
      buf = '';
      bufLang = null;
    }
    for (var i = 0; i < pieces.length; i++) {
      var piece = pieces[i];
      var lang = langOf(piece);
      if (piece.length > MAX_CHARS) {
        flush();
        var parts = hardSplit(piece);
        for (var j = 0; j < parts.length; j++) chunks.push({ text: parts[j], lang: langOf(parts[j]) });
        continue;
      }
      if (buf && (bufLang !== lang || buf.length + 1 + piece.length > MAX_CHARS)) flush();
      buf = buf ? buf + ' ' + piece : piece;
      bufLang = lang;
    }
    flush();
    return chunks;
  }

  function paragraphSpans(text) {
    var spans = [];
    var parts = String(text).split(/(\n\s*\n)/);
    var pos = 0;
    for (var i = 0; i < parts.length; i++) {
      var part = parts[i];
      if (i % 2 === 0) {
        var lead = part.match(/^\s*/);
        var trail = part.match(/\s*$/);
        var leadLen = lead ? lead[0].length : 0;
        var trailLen = trail ? trail[0].length : 0;
        var a = pos + leadLen;
        var b = pos + part.length - trailLen;
        if (b > a) spans.push({ start: a, end: b, text: text.slice(a, b) });
      }
      pos += part.length;
    }
    return spans;
  }

  function hasInnerBlock(el) {
    if (el.matches && el.matches('pre, .convo-text')) return false;
    return !!(el.querySelector && el.querySelector(BLOCKS));
  }

  function pushSpeaker(el, start, end, name) {
    blocks.push({ el: el, start: start, end: end, speaker: name, text: name, chunks: null });
  }

  function pushContent(el, start, end, raw) {
    var inline = String(raw).match(/^\s*(Alexomata|Dragon|Lion) here\s*-/);
    if (inline) pushSpeaker(el, start, start, inline[1]);
    var text = speakable(raw);
    if (!text || isSkipText(text) || isPlaceholder(text)) return;
    blocks.push({ el: el, start: start, end: end, speaker: null, text: text, chunks: null });
  }

  function addSpan(el, span) {
    var raw = span.text;
    if (isSkipText(raw) || isPlaceholder(raw)) return;
    var single = raw.indexOf('\n') === -1;
    var name = single ? labelOf(raw) : null;
    if (name) {
      pushSpeaker(el, span.start, span.end, name);
      return;
    }
    var lead = raw.match(/^([^\n]+)\n+([\s\S]*\S[\s\S]*)$/);
    if (lead) {
      var who = labelOf(lead[1]);
      if (who) {
        pushSpeaker(el, span.start, span.start + lead[1].length, who);
        var restAt = lead[1].length + (raw.length - lead[1].length - lead[2].length);
        var rel = lead[2].search(/\S/);
        if (rel > 0) restAt += rel;
        pushContent(el, span.start + restAt, span.end, lead[2]);
        return;
      }
    }
    pushContent(el, span.start, span.end, raw);
  }

  function addPre(el) {
    var text = el.textContent || '';
    if (isPlaceholder(text)) return;
    var spans = paragraphSpans(text);
    if (!spans.length) return;
    for (var i = 0; i < spans.length; i++) addSpan(el, spans[i]);
  }

  function addElement(el) {
    if (el.matches && el.matches('pre, .convo-text')) {
      addPre(el);
      return;
    }
    if (isPager(el)) return;
    var text = speakable(el.textContent || '');
    if (!text || isPlaceholder(text) || isSkipText(text)) return;
    var name = labelOf(text);
    if (name && speakable(name) === text) {
      pushSpeaker(el, null, null, name);
      return;
    }
    var inline = text.match(/^(Alexomata|Dragon|Lion) here\s*-/);
    if (inline) pushSpeaker(el, null, null, inline[1]);
    blocks.push({ el: el, start: null, end: null, speaker: null, text: text, chunks: null });
  }

  function collect() {
    blocks = [];
    if (!document.body) return;
    var nodes = document.body.querySelectorAll(BLOCKS);
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (el.closest && el.closest(SKIP)) continue;
      if (el.closest && el.closest('pre, .convo-text') && !(el.matches && el.matches('pre, .convo-text'))) continue;
      if (hasInnerBlock(el)) continue;
      if (el.hasAttribute && el.hasAttribute('hidden')) continue;
      addElement(el);
    }
    blocksDirty = false;
  }

  function ensureChunks(index) {
    var block = blocks[index];
    if (!block || block.chunks) return;
    if (block.speaker) {
      var name = block.speaker;
      var spoken = /[.!?]$/.test(name) ? name : name + '.';
      block.chunks = [{ text: spoken, lang: 'en-US' }];
      return;
    }
    block.chunks = makeChunks(block.text);
  }

  function rangeFromOffsets(el, start, end) {
    var range = document.createRange();
    var walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, null);
    var node;
    var seen = 0;
    var startNode = null;
    var startOff = 0;
    var endNode = null;
    var endOff = 0;
    while ((node = walker.nextNode())) {
      var len = node.nodeValue.length;
      if (!startNode && seen + len >= start) {
        startNode = node;
        startOff = Math.max(0, start - seen);
      }
      if (seen + len >= end) {
        endNode = node;
        endOff = Math.max(0, end - seen);
        break;
      }
      seen += len;
    }
    if (!startNode) return null;
    if (!endNode) {
      endNode = startNode;
      endOff = startNode.nodeValue.length;
    }
    try {
      range.setStart(startNode, Math.min(startOff, startNode.nodeValue.length));
      range.setEnd(endNode, Math.min(endOff, endNode.nodeValue.length));
    } catch (e) {
      return null;
    }
    return range;
  }

  function rangeFor(block) {
    if (!block || !block.el) return null;
    if (block.start == null) {
      var whole = document.createRange();
      try { whole.selectNodeContents(block.el); } catch (e) { return null; }
      return whole;
    }
    return rangeFromOffsets(block.el, block.start, block.end);
  }

  function clearHighlight() {
    if (currentBlock && currentBlock.el) currentBlock.el.classList.remove('read-aloud-current');
    currentBlock = null;
    if (window.CSS && CSS.highlights) {
      try { CSS.highlights.delete('read-aloud'); } catch (e) {}
    }
  }

  function showBlock(block) {
    clearHighlight();
    currentBlock = block;
    if (!block || !block.el) return;
    if (block.start == null) block.el.classList.add('read-aloud-current');
    var range = rangeFor(block);
    if (range && window.Highlight && window.CSS && CSS.highlights) {
      try { CSS.highlights.set('read-aloud', new Highlight(range)); } catch (e) {}
    }
    scrollBlock(block, range);
  }

  function scrollBlock(block, range) {
    var rect = null;
    try { rect = range ? range.getBoundingClientRect() : block.el.getBoundingClientRect(); } catch (e) {}
    if (!rect || (rect.width === 0 && rect.height === 0)) {
      try {
        block.el.scrollIntoView({ block: 'center', behavior: reduceMotion ? 'auto' : 'smooth' });
      } catch (e) {}
      return;
    }
    var barH = bar ? bar.offsetHeight : 100;
    var topLimit = 12;
    var bottomLimit = window.innerHeight - barH - 12;
    if (rect.top >= topLimit && rect.bottom <= bottomLimit && rect.height < window.innerHeight) return;
    var y = window.scrollY + rect.top - Math.max(24, (window.innerHeight - barH) * 0.28);
    try {
      window.scrollTo({ top: Math.max(0, y), behavior: reduceMotion ? 'auto' : 'smooth' });
    } catch (e) {
      window.scrollTo(0, Math.max(0, y));
    }
  }

  function textOffsetAt(el, x, y) {
    var range = null;
    if (document.caretRangeFromPoint) range = document.caretRangeFromPoint(x, y);
    else if (document.caretPositionFromPoint) {
      var pos = document.caretPositionFromPoint(x, y);
      if (pos) {
        range = document.createRange();
        range.setStart(pos.offsetNode, pos.offset);
      }
    }
    if (!range || !el.contains(range.startContainer)) return null;
    var before = document.createRange();
    try {
      before.setStart(el, 0);
      before.setEnd(range.startContainer, range.startOffset);
    } catch (e) {
      return null;
    }
    return before.toString().length;
  }

  function blockAt(ev) {
    var node = ev.target;
    if (!node) return -1;
    if (node.nodeType !== 1) node = node.parentElement;
    if (!node || !node.closest) return -1;
    var host = node.closest(BLOCKS);
    if (!host || (host.closest && host.closest(SKIP))) return -1;
    var fallback = -1;
    for (var i = 0; i < blocks.length; i++) {
      var block = blocks[i];
      if (block.el !== host && !block.el.contains(node)) continue;
      if (fallback < 0) fallback = i;
      if (block.start == null) return i;
      var off = textOffsetAt(block.el, ev.clientX, ev.clientY);
      if (off != null && off >= block.start && off < Math.max(block.end, block.start + 1)) return i;
    }
    return fallback;
  }

  function onDocumentClick(ev) {
    if (ev.defaultPrevented) return;
    if (ev.button && ev.button !== 0) return;
    var target = ev.target;
    if (!target || !target.closest) return;
    if (target.closest('#read-aloud-bar, a, button, input, textarea, select, label, summary, .csbar, .hs')) return;
    var sel = window.getSelection && window.getSelection();
    if (sel && !sel.isCollapsed && String(sel).trim()) return;
    if (blocksDirty) collect();
    var index = blockAt(ev);
    if (index < 0) return;
    startPlayingAt(index);
  }

  function invalidate() {
    gen++;
    chunkToken++;
    clearTimeout(watch);
    try { synth.cancel(); } catch (e) {}
  }

  function pickVoice(lang) {
    var want = (lang || 'en-US').toLowerCase();
    var prefix = want.slice(0, 2);
    var list = voices.length ? voices : [];
    if (!list.length) {
      try { list = synth.getVoices() || []; } catch (e) { list = []; }
    }
    var exact = [];
    var loose = [];
    for (var i = 0; i < list.length; i++) {
      var code = (list[i].lang || '').toLowerCase();
      if (code === want) exact.push(list[i]);
      else if (code.indexOf(prefix) === 0) loose.push(list[i]);
    }
    var pool = exact.length ? exact : loose;
    if (!pool.length) return null;
    for (var j = 0; j < pool.length; j++) {
      if (/google|natural|premium|enhanced/i.test(pool[j].name || '')) return pool[j];
    }
    return pool[0];
  }

  function watchMs(text) {
    var seconds = String(text).length / (8 * (rate || 1)) + 6;
    return Math.min(30000, Math.max(8000, seconds * 1000));
  }

  function armWatch(myGen, myChunk, text) {
    clearTimeout(watch);
    watch = setTimeout(function () {
      if (myGen !== gen || myChunk !== chunkToken || state !== 'playing') return;
      try { synth.cancel(); } catch (e) {}
      finishChunk(myGen, myChunk);
    }, watchMs(text));
  }

  function finishChunk(myGen, myChunk) {
    if (myGen !== gen || myChunk !== chunkToken) return;
    chunkToken++;
    clearTimeout(watch);
    advance();
  }

  function speakCurrent(delay) {
    if (state !== 'playing') return;
    if (bi >= blocks.length) {
      stop();
      return;
    }
    ensureChunks(bi);
    var chunks = blocks[bi].chunks || [];
    if (ci >= chunks.length) {
      advance();
      return;
    }
    var chunk = chunks[ci];
    if (!chunk || !chunk.text) {
      advance();
      return;
    }
    if (ci === 0) showBlock(blocks[bi]);
    var myGen = gen;
    var myChunk = ++chunkToken;
    var go = function () {
      if (myGen !== gen || state !== 'playing') return;
      var utterance = new SpeechSynthesisUtterance(chunk.text);
      utterance.rate = rate;
      utterance.lang = chunk.lang || 'en-US';
      var voice = pickVoice(utterance.lang);
      if (voice) utterance.voice = voice;
      utterance.onend = function () { finishChunk(myGen, myChunk); };
      utterance.onerror = function (ev) {
        var err = ev && ev.error;
        if (err === 'interrupted' || err === 'canceled' || err === 'cancelled') return;
        finishChunk(myGen, myChunk);
      };
      armWatch(myGen, myChunk, chunk.text);
      try { synth.speak(utterance); } catch (e) { finishChunk(myGen, myChunk); }
    };
    if (delay) setTimeout(go, 60);
    else go();
  }

  function advance() {
    if (state !== 'playing') return;
    var block = blocks[bi];
    if (!block) {
      stop();
      return;
    }
    ensureChunks(bi);
    ci++;
    if (ci >= (block.chunks ? block.chunks.length : 0)) {
      ci = 0;
      bi++;
      while (bi < blocks.length) {
        ensureChunks(bi);
        if (blocks[bi].chunks && blocks[bi].chunks.length) break;
        bi++;
      }
      if (bi >= blocks.length) {
        stop();
        return;
      }
      showBlock(blocks[bi]);
    }
    speakCurrent(false);
  }

  function startPlayingAt(index) {
    clearTimeout(refreshTimer);
    if (blocksDirty) collect();
    if (!blocks.length) {
      armed = true;
      updateButtons();
      return;
    }
    armed = false;
    invalidate();
    bi = index;
    ci = 0;
    state = 'playing';
    updateButtons();
    speakCurrent(true);
  }

  function play() {
    if (blocksDirty) collect();
    startPlayingAt(0);
  }

  function pause() {
    if (state !== 'playing') return;
    invalidate();
    state = 'paused';
    updateButtons();
  }

  function resume() {
    if (state !== 'paused') return;
    if (!blocks.length || bi >= blocks.length) {
      play();
      return;
    }
    state = 'playing';
    updateButtons();
    speakCurrent(true);
  }

  function stop() {
    invalidate();
    armed = false;
    state = 'stopped';
    bi = 0;
    ci = 0;
    clearHighlight();
    updateButtons();
  }

  function setRate(value) {
    rate = value;
    try { localStorage.setItem(RATE_KEY, String(value)); } catch (e) {}
    updateButtons();
    if (state === 'playing') {
      invalidate();
      state = 'playing';
      speakCurrent(true);
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
