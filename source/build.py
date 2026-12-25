#!/usr/bin/env python3
"""Wrap the existing prototype with the real Tilawa engine.

Inputs:  /downloads/rattil_prototype-a5f2934e.html   (shell + real reader)
         /workspace/rattil/engine/tilawa-bundle.js   (esbuild IIFE, global TilawaWeb)
Output:  /downloads/rattil_engine_v1.html
"""
import sys, os

PROTO = '/downloads/rattil_prototype-a5f2934e.html'
BUNDLE = '/workspace/rattil/engine/tilawa-bundle.js'
OUT = '/downloads/rattil_engine_v1.html'

proto = open(PROTO, encoding='utf-8').read()
bundle = open(BUNDLE, encoding='utf-8').read()

i = proto.rindex('<script id="rattil-shell">')
j = proto.index('</script>', i)
shell = proto[i:j]

def sub(src, old, new, tag):
    assert old in src, 'MISSING: ' + tag
    assert src.count(old) == 1, 'AMBIGUOUS: ' + tag
    print('patched:', tag)
    return src.replace(old, new)

ENGINE = r'''
  /* ---------------- real recitation engine (Tilawa 2.5.1) ---------------- */
  var ENG = { tilawa: null, session: null, mic: null, prepared: null,
              loading: false, running: false, lastKey: null, unresolved: [],
              positions: 0, checkers: 0, ready: false, log: [], startToken: 0, route: null, recited: {} };

  function cap(t) { var c = $('#memo-cap'); if (c) c.textContent = t; }

  /* one recording state, worn by every mic button: the one in تسميع, the one in مراجعة,
     and the one on the error card. same look in all three. */
  function setMicState(on) {
    ['#btn-mic', '#btn-mic-r', '#btn-mic2'].forEach(function (sel) {
      var b = $(sel); if (!b) return;
      b.classList.toggle('listening', !!on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.setAttribute('aria-label', on ? 'إيقاف التسجيل' : 'سمّع');
    });
  }

  function prep() {
    if (ENG.prepared) return ENG.prepared;
    try {
      if (window.TilawaWeb && TilawaWeb.prepareMicrophone) ENG.prepared = TilawaWeb.prepareMicrophone();
    } catch (e) {}
    return ENG.prepared;
  }


  function getTilawa() {
    if (ENG.tilawa) return Promise.resolve(ENG.tilawa);
    if (!ENG.tilawaPending) {
      ENG.tilawaPending = TilawaWeb.createTilawa({
        telemetry: false, tier: 'auto', wordVerifier: false,
        threads: (self.crossOriginIsolated ? Math.min(4, navigator.hardwareConcurrency || 2) : 1),
        onProgress: function (p) { cap('بنزّل المحرك ' + Math.round((p.fraction || 0) * 100) + '٪'); }
      }).then(function (t) { ENG.tilawa = t; ENG.tilawaPending = null; return t; },
              function (e) { ENG.tilawaPending = null; throw e; });
    }
    return ENG.tilawaPending;
  }

  function startListening() {
    if (current !== 'memo' || !M.queue.length) return;
    if (!window.TilawaWeb) { cap('المحرك مش محمّل'); D.title = 'engine-missing'; return; }
    if (!window.isSecureContext) {
      cap('المايك مش شغال: افتح الصفحة من لينك https — أو استخدم «مفيش مايك؟ ارفع تسجيل» تحت');
      D.title = 'engine-error insecure-context';
      return;
    }
    var tok = ++ENG.startToken;
    stopFile();
    var prepared = prep();
    ENG.loading = true; ENG.route = 'mic';
    setMicState(true);
    cap('بنجهّز المحرك…');
    var chain = getTilawa();
    chain.then(function (t) {
      if (tok !== ENG.startToken) return null;
      var s = t.startFreeRecitation({ confirm: { after: 'next-word' } });
      ENG.session = s;
      s.subscribe(onEngineEvent);
      return t.listen(s, prepared ? { prepared: prepared, onLevel: function (db) { ENG.level = db; if (db > (ENG.peak || -200)) ENG.peak = db; } } : { onLevel: function (db) { ENG.level = db; if (db > (ENG.peak || -200)) ENG.peak = db; } });
    }).then(function (mic) {
      if (tok !== ENG.startToken) { if (mic) { try { mic.stop(); } catch (e) {} } return; }
      ENG.mic = mic; ENG.prepared = null; ENG.rate = mic.sampleRate;
      ENG.running = true; ENG.loading = false; ENG.ready = true;
      M.timer = 1;
      cap('سامعك، ابدأ');
      D.title = 'engine-ready';
    })['catch'](function (err) {
      if (tok !== ENG.startToken) return;
      ENG.loading = false; ENG.running = false; M.timer = null;
      setMicState(false);
      var why = (err && (err.reason || err.message)) || 'error';
      if (why === 'insecure-context') why = 'افتح من لينك https';
      else if (why === 'denied') why = 'رفضت إذن المايك';
      else if (why === 'unavailable' && location.protocol === 'file:') why = 'افتح الصفحة من لينك https، الملف على الجهاز مش بيفتح المايك';
      else if (why === 'unavailable') why = 'مفيش مايك';
      cap('المايك مش شغال: ' + why + ' — استخدم «مفيش مايك؟ ارفع تسجيل» تحت');
      D.title = 'engine-error ' + why;
    });
  }

  function stopListening() {
    stopFile();
    setMicState(false);
    M.timer = null;
    var mic = ENG.mic; ENG.mic = null;
    var s = ENG.session; ENG.session = null;
    ENG.running = false;
    if (mic) { try { mic.stop(); } catch (e) {} }
    if (s) { try { s.dispose(); } catch (e) {} }
    if (ENG.prepared) { try { ENG.prepared.release(); } catch (e) {} ENG.prepared = null; }
  }

  function onEngineEvent(e) {
    if (!e) return;
    ENG.log.push(e);
    if (e.type === 'position') {
      ENG.positions++;
      if (e.state === 'locked' && e.observed && e.observed[0] && e.observed[0].word) {
      var w = e.observed[0].word, conf = e.observed[0].confidence || 0;
      if (ENG.guard) {
        if (w.surah === ENG.guard.surah) { if (conf >= ENG.guard.base) ENG.guard = null; }
        else if (conf >= ENG.guard.base + 0.15 && conf >= 0.5) { ENG.guard = null; cap('\u0644\u0642\u064a\u062a\u0643 \u062a\u0627\u0646\u064a'); }
        else { return; }   /* unsure elsewhere: the page stays where he is */
      }
      ENG.lastConf = conf;
      ENG.lockSurah = w.surah;
      follow(w);
    }
      return;
    }
    if (e.type === 'checker') {
      ENG.checkers++;
      if (e.state === 'confirmed' && e.location) {
        ENG.recentWrong.push(e.timeMs || Date.now());
        engineWrong(e.location.surah + ':' + e.location.ayah + ':' + e.location.word, e.errorClass, e.confidence);
        checkRelock(e.timeMs);
      }
      return;
    }
  }

  /* which page a verse sits on, built once from the reader's own page data */
  var VP = null;
  function buildVersePage() {
    try {
      VP = {};
      for (var n = 1; n <= 604; n++) {
        var rows = PAGES[n] || [];
        for (var r = 0; r < rows.length; r++) {
          var idxs = rows[r][3] || [];
          for (var k = 0; k < idxs.length; k++) {
            var c = CELLS[idxs[k]];
            if (c && c[0] && VP[c[0]] === undefined) VP[c[0]] = n;
          }
        }
      }
    } catch (e) { VP = null; }
    return VP;
  }

  /* the header names the surah he is actually in, not the page's first one */
  function nameTitle(key) {
    try {
      var sn = +String(key).split(':')[0];
      if (!NAMES[sn]) return;
      var mt = $('#memo-title');
      if (mt) mt.textContent = 'سورة ' + NAMES[sn] + ' \u00b7 صفحة ' + ar(mem.page);
      var rt = $('#reader-title');
      if (rt) rt.textContent = 'سورة ' + NAMES[sn];
    } catch (e) {}
  }

  /* where the reciter actually is: the page follows, it does not lead */
  /* a quiet word alone in its ayah is not revealed: wait for a second word in that ayah */
  function ayahHasRevealed(w) {
    var pre = w.surah + ':' + w.ayah + ':';
    for (var k = 0; k < M.queue.length; k++) {
      var q = M.queue[k];
      if (!q.dataset.key || q.dataset.key.indexOf(pre) !== 0) continue;
      if (q.classList.contains('rev')) return true;
    }
    return false;
  }

  function follow(w, conf) {
    var key = w.surah + ':' + w.ayah + ':' + w.word;
    if (!VP) buildVersePage();
    var pg = VP ? VP[w.surah + ':' + w.ayah] : null;
    if (pg && pg !== mem.page) { turnTo(pg, key); return; }
    var i = idxOf(key);
    if (i < 0) { ENG.unresolved.push(key); return; }
    ENG.lastKey = key;
    ENG.recited[key] = 1;
    nameTitle(key);
    if (i + 1 > M.idx) {
      if ((conf || 0) < 0.6 && !ayahHasRevealed(w)) return;   /* lone quiet word: hold it back */
      M.idx = i + 1;
      applyMask(); updateCap();
      try { Rattil.highlight(w.surah + ':' + w.ayah, String(w.word)); } catch (e) {}
    }
  }

  /* he moved off this page: show the page he is actually on */
  function turnTo(pg, key) {
    mem.page = pg; save();
    drawPage(pg);
    var i = idxOf(key);
    if (i < 0) { ENG.unresolved.push(key); return; }
    ENG.lastKey = key;
    ENG.recited[key] = 1;
    nameTitle(key);
    M.idx = i + 1;
    applyMask(); updateCap();
    try {
      var k = key.split(':');
      Rattil.highlight(k[0] + ':' + k[1], k[2]);
    } catch (e) {}
    ENG.turns = (ENG.turns || 0) + 1;
  }

  function lastWordIdx() {
    var k = -1;
    for (var i = 0; i < M.queue.length; i++) if (!M.queue[i].classList.contains('end')) k = i;
    return k;
  }

  /* drawn only from a confirmed checker event, never from a guess */
  var ERRT = null;
  function engineWrong(key, cls, conf) {
    var i = idxOf(key);
    if (i < 0) { ENG.unresolved.push(key + '?' + cls); return; }
    var el = M.queue[i];
    if (el.classList.contains('err')) return;
    var verse = key.slice(0, key.lastIndexOf(':'));
    M.mistakes.push({ key: key, text: wordText(el), verse: verse, cls: cls, conf: conf });
    try { Rattil.clear(); } catch (e) {}
    el.classList.add('err');
    $('#errword').textContent = wordText(el);
    var note = document.querySelector('#errcard .a');
    if (note) note.textContent = cls === 'skipped_passage' ? '\u0646\u0627\u0642\u0635' : '\u0627\u0644\u0643\u0644\u0645\u0629 \u062f\u064a \u063a\u0644\u0637';
    $('#errcard').style.display = 'flex';
    $('#memo-strip').style.display = 'none';
    $('#err-strip').style.display = 'none';   /* no buttons: nothing waits for an answer the audio cannot wait for */
    if (ERRT) clearTimeout(ERRT);
    ERRT = setTimeout(function () {
      $('#errcard').style.display = 'none';
      if (current === 'memo') $('#memo-strip').style.display = 'flex';
    }, 4200);
    cap(cls === 'skipped_passage' ? '\u0646\u0627\u0642\u0635: ' + wordText(el) : '\u0627\u0644\u0635\u062d: ' + wordText(el));
    D.title = 'wrong ' + key;
  }

  /* sustained mismatch means the lock is wrong, not him: three confirmed mistakes inside 20 s, twice at most.
     The session is restarted on one model only. The page is not thrown around: it moves only if the new lock
     is a different surah with confidence clearly above the lock we were on; same place or unsure, it stays. */
  ENG.recentWrong = []; ENG.relocations = 0; ENG.guard = null;
  function checkRelock(now) {
    if (!ENG.running || ENG.relocations >= 2) return;
    var t = now || Date.now();
    ENG.recentWrong = ENG.recentWrong.filter(function (x) { return t - x < 20000; });
    if (ENG.recentWrong.length < 3) return;
    ENG.recentWrong = [];
    ENG.relocations++;
    ENG.guard = { surah: ENG.lockSurah, base: ENG.lastConf };
    restartSession();
  }
  function restartSession() {
    var t = ENG.tilawa, keep = mem.page;
    if (ENG.route === 'file' && ENG.feedState) {
      var fs = ENG.feedState;
      stopFile();
      var old = ENG.session; ENG.session = null;
      if (old) { try { old.dispose(); } catch (e) {} }
      var s2 = t.startFreeRecitation({ confirm: { after: 'next-word' } });
      ENG.session = s2; s2.subscribe(onEngineEvent);
      feed(fs.pcm, s2, fs.i);
      return;
    }
    stopListening();
    setTimeout(function () { mem.page = keep; startListening(); }, 400);
  }

  /* ---- the no-mic route: a recording from the phone, fed into the same session ---- */
  var fileInput = D.createElement('input');
  fileInput.type = 'file';
  fileInput.accept = 'audio/*';
  fileInput.style.display = 'none';
  D.body.appendChild(fileInput);

  var fileBtn = D.createElement('button');
  fileBtn.id = 'btn-file';
  fileBtn.type = 'button';
  fileBtn.textContent = 'مفيش مايك؟ ارفع تسجيل';
  fileBtn.setAttribute('style', 'flex:0 0 auto;display:block;margin:0 auto 14px;background:none;border:0;' +
    'color:var(--cream60);font-family:inherit;font-size:13px;line-height:20px;padding:6px 12px;' +
    'text-decoration:underline;text-underline-offset:4px;opacity:.9;cursor:pointer;');
  (function () {
    var lay = $('#screen-memo .layer');
    if (lay) lay.appendChild(fileBtn);
  })();
  fileBtn.addEventListener('click', function () { fileInput.click(); });
  fileInput.addEventListener('change', function () {
    if (fileInput.files && fileInput.files[0]) fileStart(fileInput.files[0]);
  });

  function decodeTo16k(file) {
    return file.arrayBuffer().then(function (ab) {
      var Ctx = window.AudioContext || window.webkitAudioContext;
      var tmp = new Ctx();
      return tmp.decodeAudioData(ab).then(function (buf) {
        var rate = 16000, len = Math.max(1, Math.ceil(buf.duration * rate));
        var OAC = window.OfflineAudioContext || window.webkitOfflineAudioContext;
        var off = new OAC(1, len, rate);
        var src = off.createBufferSource();
        src.buffer = buf; src.connect(off.destination); src.start();
        return off.startRendering().then(function (r) {
          try { tmp.close(); } catch (e) {}
          return r.getChannelData(0);
        });
      });
    });
  }

  function fileStart(file) {
    stopFile(); stopListening();
    if (current !== 'memo' || !M.queue.length) return;
    if (!window.TilawaWeb) { cap('المحرك مش محمّل'); D.title = 'engine-missing'; return; }
    var tok = ++ENG.startToken;
    ENG.loading = true; ENG.route = 'file';
    cap('بنجهّز المحرك…');
    D.title = 'file-route loading';
    var chain = getTilawa();
    chain.then(function (t) {
      if (tok !== ENG.startToken) return null;
      cap('بفتح التسجيل…');
      return decodeTo16k(file).then(function (pcm) { return { t: t, pcm: pcm }; });
    }).then(function (r) {
      if (!r || tok !== ENG.startToken) return;
      var s = r.t.startFreeRecitation({ confirm: { after: 'next-word' } });
      ENG.session = s;
      s.subscribe(onEngineEvent);
      ENG.loading = false; ENG.running = true; M.timer = 1;
      setMicState(true);
      cap('سامعك، ابدأ');
      D.title = 'engine-ready';
      ENG.audioSeconds = Math.round(r.pcm.length / 16000);
      feed(r.pcm, s);
    })['catch'](function (err) {
      if (tok !== ENG.startToken) return;
      ENG.loading = false; ENG.running = false; M.timer = null;
      setMicState(false);
      cap('مش عارف أقرا التسجيل: ' + ((err && err.message) || 'خطأ'));
      D.title = 'engine-error file ' + ((err && err.message) || '');
    });
  }

  /* real time: 100 ms of 16 kHz audio every 100 ms, the same rate a live microphone delivers */
  function feed(pcm, s, from) {
    var i = from || 0, CHUNK = 1600, STEP = 100;
    ENG.feedState = { pcm: pcm, i: i };
    ENG.fileTimer = setInterval(function () {
      ENG.feedState.i = i;
      if (ENG.session !== s) { stopFile(); return; }
      if (i >= pcm.length) {
        stopFile();
        ENG.running = false; M.timer = null;
        setMicState(false);
        try { s.end(); } catch (e) {}
        setTimeout(finish, 700);
        return;
      }
      var chunk = pcm.subarray(i, Math.min(i + CHUNK, pcm.length));
      i += CHUNK;
      try { s.pushAudio(chunk, 16000); } catch (e) {}
    }, STEP);
  }

  function stopFile() {
    if (ENG.fileTimer) { clearInterval(ENG.fileTimer); ENG.fileTimer = null; }
  }
'''

SIM = '''  function startListening() {
    if (M.timer || current !== 'memo' || !M.queue.length) return;
    $('#btn-mic').classList.add('listening');
    M.timer = setInterval(step, 1050);
  }
  function stopListening() {
    $('#btn-mic').classList.remove('listening');
    if (M.timer) { clearInterval(M.timer); M.timer = null; }
  }
  function step() {
    if (M.pausedKey) return;
    skipWrongAhead();
    if (M.idx >= M.queue.length) { stopListening(); return; }
    var el = M.queue[M.idx];
    if (!el) { stopListening(); return; }
    if (!el.classList.contains('err')) el.classList.add('rev');
    M.idx++;
    updateCap();
    if (M.idx >= M.queue.length) { stopListening(); setTimeout(finish, 650); }
  }
'''

shell = sub(shell, SIM, ENGINE, 'driver -> engine')

shell = sub(shell,
    "    if (M.pausedKey) { cap.textContent = 'وقّفت. عدّي ولا تسمّعها تاني؟'; return; }",
    "    if (M.pausedKey) { cap.textContent = 'عدّي ولا تسمّعها تاني؟'; return; }",
    'caption while paused')

shell = sub(shell,
    "    $('#memo-cap').textContent = 'وقّفت. عدّي ولا تسمّعها تاني؟';",
    "    $('#memo-cap').textContent = 'الكلمة دي غلط. عدّي ولا تسمّعها تاني؟';",
    'caption in markWrong')

shell = sub(shell, '''    var revealed = revealedWords();''', '''    var revealed = 0;
    for (var fi = 0; fi < M.idx && fi < M.queue.length; fi++) {
      if (!M.queue[fi].classList.contains('end')) revealed++;
    }''', 'result counts every word recited, wrong ones included')

shell = sub(shell, '''  function finish() {
    stopListening();''', '''  function finish() {
    stopListening();
    try { Rattil.clear(); } catch (e) {}''', 'clear the lit word on finish')

shell = sub(shell, '''  function retryWrong() {
    var i = idxOf(M.pausedKey);
    if (i >= 0) {
      for (var j = i; j < M.queue.length; j++) M.queue[j].classList.remove('rev');
      M.idx = i;
    }
    closeErr(); applyMask(); startListening();
  }''', '''  function retryWrong() {
    /* the engine decides where he is, so "say it again" restarts the passage */
    closeErr(); stopListening(); resetMemo();
    setTimeout(function () { drawPage(mem.page); resetMemo(); startListening(); }, 80);
  }''', 'retryWrong')

shell = sub(shell, '''    if (current === 'memo') {
      if (w) { markWrong(w); return; }
      if (!M.pausedKey) step();
      return;
    }''', '''    if (current === 'memo') {
      /* a tap is not evidence: only the engine's confirmed checker event marks a mistake */
      return;
    }''', 'tap is not evidence')

shell = sub(shell, '''  $('#btn-start').addEventListener('click', function () {
    resetMemo();
    show('memo');
    setTimeout(function () { drawPage(mem.page); resetMemo(); }, 60);
  });''', '''  $('#btn-start').addEventListener('click', function () {
    prep(); /* inside the tap: iOS only opens audio during a gesture */
    resetMemo();
    show('memo');
    setTimeout(function () { drawPage(mem.page); resetMemo(); setTimeout(startListening, 120); }, 60);
  });''', 'start button opens the mic')

shell = sub(shell, '''  document.fonts.ready.then(function () {''',
    '''  window.__rattil = { start: startListening, stop: stopListening, M: M, ENG: ENG, follow: follow,
                      forceRelock: function () { ENG.recentWrong = [Date.now(), Date.now(), Date.now()]; checkRelock(); },
                      guard: function () { return ENG.guard; },
                      page: function () { return mem.page; },
                      queue: function () { return M.queue.map(function (e) { return e.dataset.key; }); } };

  (function () {
    var _show = show;
    show = function (n, p) {
      _show(n, p);
      var tb = document.querySelectorAll('#screen-home .tab');
      if (tb.length === 2) {
        tb[0].classList.toggle('on', n === 'reader' || n === 'memo' || n === 'result');
        tb[1].classList.toggle('on', n === 'wird');
      }
    };
  })();

  document.fonts.ready.then(function () {''', 'debug hook')

FIX_CSS = """<style>
/* the wrong-word block must cover the glyphs, not the 22px line box */
/* the mark is drawn from the glyph ink, not the 10px inline box the word sits in */
.page .w.err::before{content:'';position:absolute;top:-17px!important;bottom:-23px!important;left:-2px!important;right:-2px!important;
  background:#0F2F1D;border-radius:6px;z-index:-1;}
#screen-settings .seg{display:flex;gap:6px;}
#screen-reader .pghead{font-family:'Almarai',sans-serif;font-size:12px;line-height:18px;color:var(--cream-60);
  text-align:center;padding:2px 0 6px;}
#screen-memo .pagebox{position:relative;}
#screen-memo .masknote{position:absolute;right:0;left:0;bottom:10px;text-align:center;font-family:'Almarai',sans-serif;
  font-size:12px;line-height:18px;color:#7d6f52;pointer-events:none;}
#screen-memo .hdr .pgctl,#screen-reader .hdr .pgctl{display:flex;gap:4px;flex:0 0 auto;}
#surah-sheet .sh-wrap{}
#surah-sheet > div{background:var(--green-deep);width:100%;max-height:76%;display:flex;flex-direction:column;border-radius:24px 24px 0 0;}
#surah-sheet .sh-hdr{display:flex;align-items:center;justify-content:space-between;padding:16px 20px;border-bottom:1px solid var(--green-line);font-size:15px;color:var(--cream);}
#surah-sheet .sh-list{overflow-y:auto;padding:8px 12px 20px;}
#surah-sheet .sh-seg{display:flex;gap:8px;padding:12px 16px 4px;}
#surah-sheet .sh-seg .ctl{flex:1;justify-content:center;}
#surah-sheet .sh-seg .ctl.on{background:var(--cream);color:#14110c;border-color:var(--cream);}
#surah-sheet .sh-go{display:flex;gap:8px;padding:8px 16px 12px;}
#surah-sheet .sh-go input{flex:1;background:var(--green-raised);border:1px solid var(--green-line);border-radius:14px;
  color:var(--cream);font-family:'Almarai',sans-serif;font-size:15px;padding:9px 12px;text-align:center;}
#surah-sheet .bm-empty{padding:26px 16px;text-align:center;color:var(--cream-60);font-size:14px;line-height:24px;}
#surah-sheet .srow-it{gap:8px;}
#surah-sheet .bm-go{flex:1;display:flex;align-items:center;justify-content:space-between;background:none;border:0;
  color:var(--cream);font-family:'Almarai',sans-serif;font-size:15px;padding:0;cursor:pointer;}
#surah-sheet .bm-del{background:none;border:0;color:var(--cream-60);font-family:'Almarai',sans-serif;font-size:12px;cursor:pointer;}
#surah-sheet .srow-it{display:flex;align-items:center;justify-content:space-between;width:100%;background:none;border:0;border-bottom:1px solid var(--green-line);padding:13px 10px;color:var(--cream);font-family:'Almarai',sans-serif;font-size:15px;cursor:pointer;}
#surah-sheet .srow-it .pg{color:var(--cream-60);font-size:12px;}
#screen-memo .hdr .pgctl .ctl{min-width:0;padding:4px 10px;font-size:15px;line-height:18px;}
#screen-settings .ctl.on{background:var(--cream);color:#14110c;border-color:var(--cream);}
/* home: doors and wird read as one block at the bottom, the mark fills the band above */

/* hidden means hidden: nothing readable, but the word keeps its space so the line holds */
.page.pagemask .w:not(.end):not(.rev):not(.err){color:transparent!important;}
/* the lit pill is one shape: a single painted box around the ink, with one edge */
.page .w.hl{background:transparent!important;box-shadow:none!important;position:relative;z-index:1;}
.page .w.hl::before{content:'';position:absolute;left:-8px;right:-8px;top:-8px;bottom:-8px;
  background:rgba(176,214,160,.95);border-radius:9px;
  box-shadow:0 0 0 3px rgba(63,122,74,.55);z-index:-1;}
</style>
"""


shell = shell.replace(
    ''''<div class="wm" style="width:58%;top:-7%;right:-20%">' + markSVG() + '</div>' +''''',
    ''''<div class="wm" style="width:58%;top:-7%;right:-20%">' + markSVG() + '</div>' +''''')
shell = shell.replace(
    ".modes{display:grid;grid-template-columns:repeat(3,1fr);gap:var(--g-sm);}",
    ".modes{display:grid;grid-template-columns:repeat(2,1fr);gap:var(--g-sm);}")
shell = shell.replace(
    ''''<button class="tab on" data-go="home">''''',
    ''''<button class="tab" data-go="home">''''')

shell = sub(shell, """    M.queue = p ? $$('.w', p).filter(function (el) {
      return el.dataset.key && el.dataset.key.indexOf(SURAH + ':') === 0;
    }) : [];""", """    M.queue = p ? $$('.w', p) : [];""", 'queue = the page he is on')

shell = sub(shell, """    var totalAyahs = M.queue.filter(function (el) { return el.classList.contains('end'); }).length;
    var revealed = 0;
    for (var fi = 0; fi < M.idx && fi < M.queue.length; fi++) {
      if (!M.queue[fi].classList.contains('end')) revealed++;
    }""", """    var revealed = 0, verses = {};
    for (var fi = 0; fi < M.idx && fi < M.queue.length; fi++) {
      var kk = M.queue[fi].dataset.key || '';
      if (kk.slice(-4) === ':end') { verses[kk.slice(0, -4)] = 1; continue; }
      revealed++;
      verses[kk.slice(0, kk.lastIndexOf(':'))] = 1;
    }
    var totalAyahs = Object.keys(verses).length;""", 'result counts verses recited')

shell = sub(shell, """    if (t.hasAttribute('data-mode')) {
      $$('.mode').forEach(function (m) { m.classList.toggle('on', m === t); });
      show(t.getAttribute('data-mode') === 'memo' ? 'setup' : 'reader');
      return;
    }""", """    if (t.hasAttribute('data-mode')) {
      $$('.mode').forEach(function (m) { m.classList.toggle('on', m === t); });
      if (t.getAttribute('data-mode') === 'memo') {
        prep(); /* inside the tap */
        resetMemo(); show('memo');
        setTimeout(function () { drawPage(mem.page); resetMemo(); setTimeout(startListening, 150); }, 80);
      } else {
        show('reader');
      }
      return;
    }""", 'home goes straight into reciting')

shell = sub(shell, """            '<div class="spacer" style="flex:1"></div><span style="color:var(--cream60)">' + IC.pen + '</span>' +
          '</div>' +
          '<div class="card" style="display:flex;align-items:center;gap:14px">' +
            '<span class="big" style="font-size:24px">صفحة ٦٠٤</span>' +
            '<div class="spacer" style="flex:1"></div><span style="color:var(--cream60)">' + IC.pen + '</span>' +
          '</div>'""", """            '<div class="spacer" style="flex:1"></div>' +
          '</div>' +
          '<div class="card" style="display:flex;align-items:center;gap:14px">' +
            '<span class="big" style="font-size:24px">صفحة ٦٠٤</span>' +
            '<div class="spacer" style="flex:1"></div>' +
          '</div>'""", 'dead pen icons removed')


shell = sub(shell, """  function pageEl() { return stageEl.querySelector('.page'); }""",
"""  function pageEl() { return stageEl.querySelector('.page'); }

  /* the surah the page opens with, or the one it continues */
  function surahNameOfPage(n) {
    try {
      var rows = PAGES[n] || [];
      for (var r = 0; r < rows.length; r++) {
        if (rows[r][0] === 2 && NAMES[rows[r][1]]) return NAMES[rows[r][1]];
      }
      for (var r2 = 0; r2 < rows.length; r2++) {
        var idxs = rows[r2][3] || [];
        if (idxs.length) {
          var c = CELLS[idxs[0]];
          if (c && c[0]) {
            var sn = +String(c[0]).split(':')[0];
            if (NAMES[sn]) return NAMES[sn];
          }
        }
      }
    } catch (e) {}
    return '';
  }""", 'surah name helper')

shell = sub(shell, """    var rt = $('#reader-title'); if (rt) rt.textContent = 'سورة ' + SURAH_NAME;""",
"""    try {
      if (typeof ENG !== 'undefined' && ENG && ENG.lastKey) {
        var sn2 = +String(ENG.lastKey).split(':')[0];
        if (NAMES[sn2]) label = 'سورة ' + NAMES[sn2] + ' \u00b7 صفحة ' + ar(mem.page);
      }
    } catch (e) {}
    var rt = $('#reader-title');
    if (rt) {
      var snm = surahNameOfPage(mem.page);
      rt.textContent = snm ? ('سورة ' + snm) : label.split(' \u00b7 ')[0];
    }""", 'reader header follows the page')

shell = sub(shell, """    $('#cont-title').textContent = 'سورة ' + SURAH_NAME + ' · صفحة ' + ar(mem.page);""",
"""    var cnm = surahNameOfPage(mem.page);
    $('#cont-title').textContent = 'سورة ' + (cnm || SURAH_NAME) + ' · صفحة ' + ar(mem.page);""", 'home card follows the page')

shell = sub(shell, """      var ayah = (m.verse || '').split(':')[1] || '١';
      return '<div class="crow"><div class="w">' + m.text +
        '<small>سورة ' + SURAH_NAME + ' ' + ar(ayah) + ' · صفحة ' + ar(mem.page) + '</small></div>' +""",
"""      var parts = (m.verse || '').split(':');
      var ayah = parts[1] || '1';
      var sn = +parts[0];
      var name = (NAMES[sn] || SURAH_NAME);
      return '<div class="crow"><div class="w">' + m.text +
        '<small>سورة ' + name + ' ' + ar(ayah) + ' · صفحة ' + ar(mem.page) + '</small></div>' +""", 'caught word names its own surah')


shell = sub(shell, """    var revealed = 0, verses = {};
    for (var fi = 0; fi < M.idx && fi < M.queue.length; fi++) {
      var kk = M.queue[fi].dataset.key || '';
      if (kk.slice(-4) === ':end') { verses[kk.slice(0, -4)] = 1; continue; }
      revealed++;
      verses[kk.slice(0, kk.lastIndexOf(':'))] = 1;
    }
    var totalAyahs = Object.keys(verses).length;""",
"""    var revealed = 0, verses = {}, rec = ENG.recited || {};
    for (var rk in rec) {
      if (!rec.hasOwnProperty(rk)) continue;
      if (rk.slice(-4) === ':end') continue;
      revealed++;
      verses[rk.slice(0, rk.lastIndexOf(':'))] = 1;
    }
    var totalAyahs = Object.keys(verses).length;""", 'result counts what he recited')

shell = sub(shell, """    M.idx = 0; M.hints = 0; M.mistakes = []; M.pausedKey = null; M.summary = null;""",
"""    M.idx = 0; M.hints = 0; M.mistakes = []; M.pausedKey = null; M.summary = null;
    ENG.recited = {};
    ENG.recentWrong = []; ENG.relocations = 0; ENG.lastConf = 0; ENG.lockSurah = 0; ENG.guard = null;""", 'a new take starts with nothing recited')


# --- three doors: read (mushaf only), review (visible + correction), memorise (hidden + correction)
shell = sub(shell, """            '<button class="mode" data-mode="reader"><span class="ic">' + IC.review + '</span>' +
              '<span class="nm">مراجعة</span><span class="cap">راجع اللي حفظته</span></button>' +
            '<button class="mode" data-mode="reader"><span class="ic">' + IC.book + '</span>' +
              '<span class="nm">قراءة</span><span class="cap">اقرأ من المصحف</span></button>'""",
"""            '<button class="mode" data-mode="review"><span class="ic">' + IC.doorRev + '</span>' +
              '<span class="nm">مراجعة</span><span class="cap">اقرأ والكلام قدامك</span></button>'""",
    'home: two cards, not three doors to one room')

shell = sub(shell, """    if (t.hasAttribute('data-mode')) {
      $$('.mode').forEach(function (m) { m.classList.toggle('on', m === t); });
      if (t.getAttribute('data-mode') === 'memo') {
        prep(); /* inside the tap */
        resetMemo(); show('memo');
        setTimeout(function () { drawPage(mem.page); resetMemo(); setTimeout(startListening, 150); }, 80);
      } else {
        show('reader');
      }
      return;
    }""",
"""    if (t.hasAttribute('data-mode')) {
      $$('.mode').forEach(function (m) { m.classList.toggle('on', m === t); });
      var md = t.getAttribute('data-mode');
      if (md === 'memo' || md === 'review') {
        MODE = md;
        prep(); /* inside the tap */
        resetMemo(); show('memo');
        setTimeout(function () { drawPage(mem.page); resetMemo(); setTimeout(startListening, 150); }, 80);
      } else {
        MODE = 'read'; stopListening(); show('reader');
      }
      return;
    }""",
    'home: review opens visible, read opens the mushaf alone')

shell = sub(shell, """  var M = { queue: [], idx: 0, hints: 0, mistakes: [], timer: null, pausedKey: null, summary: null };""",
"""  var M = { queue: [], idx: 0, hints: 0, mistakes: [], timer: null, pausedKey: null, summary: null };
  var MODE = 'memo';   /* memo = from memory, masked; review = verses visible; read = no engine */""",
    'mode state')

shell = sub(shell, """    p.classList.toggle('pagemask', inMemo());""",
"""    p.classList.toggle('pagemask', inMemo() && MODE === 'memo');""",
    'mask only in memorisation')

shell = sub(shell, """      if (current === 'memo') { buildQueue(); applyMask(); updateCap(); }""",
"""      if (current === 'memo') { buildQueue(); applyMask(); updateCap(); }
      if (current === 'result') { buildQueue(); applyMask(); updateCap(); }""",
    'result keeps the page state')


# ================= stages 1-4: checking level, teacher, stall, sound, vibration =================
_ROWS_ANCHOR = """'<div class="srow"><span class="k">بيانات النهارده</span>' +"""
_ROWS = """'<div class="srow"><span class="k">مستوى التدقيق</span>' +
             '<div class="seg" id="set-level">' +
               '<button class="ctl" data-level="easy">سهل</button>' +
               '<button class="ctl" data-level="normal">عادي</button>' +
               '<button class="ctl" data-level="strict">دقيق</button>' +
             '</div></div>' +
           '<div class="srow"><span class="k">وضع المعلّم — يقف عند الغلط</span>' +
             '<button class="ctl" data-toggle="teacher" id="tg-teacher">مقفول</button></div>' +
           '<div class="srow"><span class="k">نبّهني لو وقفت</span>' +
             '<button class="ctl" data-toggle="stall" id="tg-stall">مقفول</button></div>' +
           '<div class="srow"><span class="k">صوت على الغلط</span>' +
             '<button class="ctl" data-toggle="sound" id="tg-sound">مقفول</button></div>' +
           '<div class="srow"><span class="k">اهتزاز على الغلط</span>' +
             '<button class="ctl" data-toggle="vibrate" id="tg-vibrate">مقفول</button></div>' +
           """ + _ROWS_ANCHOR
if _ROWS_ANCHOR in shell:
    shell = shell.replace(_ROWS_ANCHOR, _ROWS, 1)
    print('rows: ok')
else:
    print('rows: ANCHOR MISSING')

_TXT_OLD = "التسميع مش بيتسجل من المايك — الكلمات بتتكشف بالتتابع عشان تشوف الشكل."
_TXT_NEW = "التسميع بيتسجّل من المايك على محرك حقيقي: بيعرف مكانك في المصحف وبيمشي معاك. مستوى «دقيق» بيدقّق في مطابقة الكلمة نفسها، ولسه مش بيحكم على الحركات."
if _TXT_OLD in shell:
    shell = shell.replace(_TXT_OLD, _TXT_NEW, 1); print('note: ok')
else:
    print('note: MISSING')

_MEM_OLD = "  if (!mem.page) mem.page = PAGE;"
_MEM_NEW = """  if (!mem.page) mem.page = PAGE;
  if (!mem.level) mem.level = 'normal';
  if (mem.teacher === undefined) mem.teacher = false;
  if (mem.stall === undefined) mem.stall = false;
  if (mem.sound === undefined) mem.sound = false;
  if (mem.vibrate === undefined) mem.vibrate = false;"""
if _MEM_OLD in shell:
    shell = shell.replace(_MEM_OLD, _MEM_NEW, 1); print('mem: ok')
else:
    print('mem: MISSING')

_ER_OLD = "  var ERRT = null;"
_ER_NEW = """  var ERRT = null;

  /* the checking level is the engine's own switch, not a label */
  function levelPolicy() {
    var p = { confirm: { after: 'next-word' } };
    if (mem.level === 'strict') p.pronunciation = { classes: ['short_vowel', 'long_vowel', 'vowel_length',
      'missing_shadda', 'madd_natural', 'consonant_h_ha', 'consonant_ain_hamza', 'consonant_sad_sin',
      'consonant_dad_dal', 'consonant_ta_ta', 'consonant_qaf_kaf', 'consonant_dhal_zay', 'consonant_tha_sin',
      'consonant_zha_dhal', 'consonant_kha_ha', 'consonant_shin_sin'] };
    else if (mem.level === 'easy') p.minConfidence = 0.8;
    return p;
  }
  function beep() {
    if (!mem.sound) return;
    try {
      var C = window.AudioContext || window.webkitAudioContext;
      var c = new C(), o = c.createOscillator(), g = c.createGain();
      o.frequency.value = 430; g.gain.value = 0.05;
      o.connect(g); g.connect(c.destination); o.start();
      setTimeout(function () { try { o.stop(); c.close(); } catch (e) {} }, 120);
    } catch (e) {}
  }
  function buzz() { if (mem.vibrate && navigator.vibrate) { try { navigator.vibrate(50); } catch (e) {} } }
  function renderSwitches() {
    $$('#set-level .ctl').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-level') === mem.level); });
    ['teacher', 'stall', 'sound', 'vibrate'].forEach(function (k) {
      var b = $('#tg-' + k);
      if (b) { b.textContent = mem[k] ? 'شغّال' : 'مقفول'; b.classList.toggle('on', !!mem[k]); }
    });
  }"""
if _ER_OLD in shell:
    shell = shell.replace(_ER_OLD, _ER_NEW, 1); print('engineWrong head: ok')
else:
    print('engineWrong head: MISSING')

_CARD_OLD = """    $('#errcard').style.display = 'flex';
    $('#memo-strip').style.display = 'none';
    $('#err-strip').style.display = 'none';   /* no buttons: nothing waits for an answer the audio cannot wait for */
    if (ERRT) clearTimeout(ERRT);
    ERRT = setTimeout(function () {
      $('#errcard').style.display = 'none';
      if (current === 'memo') $('#memo-strip').style.display = 'flex';
    }, 4200);"""
_CARD_NEW = """    beep(); buzz();
    $('#errcard').style.display = 'flex';
    if (mem.teacher) {
      /* teacher mode: stop and let him try again. Off by default. */
      $('#memo-strip').style.display = 'none';
      $('#err-strip').style.display = 'flex';
      M.pausedKey = key;
    } else {
      $('#memo-strip').style.display = 'none';
      $('#err-strip').style.display = 'none';
      if (ERRT) clearTimeout(ERRT);
      ERRT = setTimeout(function () {
        $('#errcard').style.display = 'none';
        if (current === 'memo' && !M.pausedKey) $('#memo-strip').style.display = 'flex';
      }, 4200);
    }"""
if _CARD_OLD in shell:
    shell = shell.replace(_CARD_OLD, _CARD_NEW, 1); print('card: ok')
else:
    print('card: MISSING')

for _o, _n, _tag in [
  ("""      var s = t.startFreeRecitation({ confirm: { after: 'next-word' } });""",
   """      var s = t.startFreeRecitation(levelPolicy());""", 'mic policy'),
  ("""      var s = r.t.startFreeRecitation({ confirm: { after: 'next-word' } });""",
   """      var s = r.t.startFreeRecitation(levelPolicy());""", 'file policy'),
  ("""      var s2 = t.startFreeRecitation({ confirm: { after: 'next-word' } });""",
   """      var s2 = t.startFreeRecitation(levelPolicy());""", 'restart policy'),
  ("""      ENG.lastConf = conf;
      ENG.lockSurah = w.surah;
      follow(w);""",
   """      ENG.lastConf = conf;
      ENG.lockSurah = w.surah;
      ENG.lastLockAt = Date.now();
      follow(w, conf);""", 'lock timestamp'),
  ("""  (function () {
    var _show = show;""",
   """  /* after a few seconds of silence, show the next word. Off by default. */
  setInterval(function () {
    if (!mem.stall || !ENG.running || current !== 'memo' || M.pausedKey) return;
    if (!ENG.lastLockAt || Date.now() - ENG.lastLockAt < 6000) return;
    while (M.idx < M.queue.length && M.queue[M.idx].classList.contains('end')) M.idx++;
    var el = M.queue[M.idx];
    if (!el || el.classList.contains('rev')) return;
    el.classList.add('rev');
    ENG.lastLockAt = Date.now();
    cap('الكلمة اللي بعدها');
  }, 1000);

  document.addEventListener('click', function (e) {
    var t = e.target.closest ? e.target.closest('[data-level],[data-toggle]') : null;
    if (!t) return;
    if (t.hasAttribute('data-level')) { mem.level = t.getAttribute('data-level'); save(); renderSwitches(); return; }
    var k = t.getAttribute('data-toggle');
    mem[k] = !mem[k]; save(); renderSwitches();
  });

  (function () {
    var _show = show;""", 'stall + switches'),
]:
    if _o in shell:
        shell = shell.replace(_o, _n, 1); print(_tag + ': ok')
    else:
        print(_tag + ': MISSING')

_R_OLD = """      var tb = document.querySelectorAll('#screen-home .tab');"""
_R_NEW = """      if (n === 'settings' && typeof renderSwitches === 'function') renderSwitches();
      var tb = document.querySelectorAll('#screen-home .tab');"""
if _R_OLD in shell:
    shell = shell.replace(_R_OLD, _R_NEW, 1); print('render on settings: ok')



# ================= stage 3: header with juz, Hide control =================
_HIDE_ANCHOR = """'<button class="ctl" id="btn-peek">' + IC.eye + 'شوف</button>' +"""
_HIDE_NEW = """'<button class="ctl" id="btn-hide">' + IC.eye + 'إخفاء</button>' +
           """ + _HIDE_ANCHOR
if _HIDE_ANCHOR in shell:
    shell = shell.replace(_HIDE_ANCHOR, _HIDE_NEW, 1); print('hide button: ok')
else:
    print('hide button: MISSING')

_JUZ_ANCHOR = """  /* the header names the surah he is actually in, not the page's first one */"""
_JUZ_NEW = """  /* the reader data carries no juz, so the standard thirty start pages do it */
  var JUZ_START = [1,22,42,62,82,102,122,142,162,182,202,222,242,262,282,302,322,342,362,382,402,422,442,462,482,502,522,542,562,582];
  function juzOf(n) {
    var j = 1;
    for (var i = 0; i < JUZ_START.length; i++) if (n >= JUZ_START[i]) j = i + 1;
    return j;
  }

  /* the header names the surah he is actually in, not the page's first one */"""
if _JUZ_ANCHOR in shell:
    shell = shell.replace(_JUZ_ANCHOR, _JUZ_NEW, 1); print('juz fn: ok')
else:
    print('juz fn: MISSING')

_HEAD_OLD = """      if (mt) mt.textContent = 'سورة ' + NAMES[sn] + ' \\u00b7 صفحة ' + ar(mem.page);
      var rt = $('#reader-title');
      if (rt) rt.textContent = 'سورة ' + NAMES[sn];"""
_HEAD_NEW = """      if (mt) mt.textContent = 'سورة ' + NAMES[sn] + ' \\u00b7 الجزء ' + ar(juzOf(mem.page)) + ' \\u00b7 صفحة ' + ar(mem.page);
      var rt = $('#reader-title');
      if (rt) rt.textContent = 'سورة ' + NAMES[sn] + ' \\u00b7 الجزء ' + ar(juzOf(mem.page));"""
if _HEAD_OLD in shell:
    shell = shell.replace(_HEAD_OLD, _HEAD_NEW, 1); print('header: ok')
else:
    print('header: MISSING')

_HIDE_JS_ANCHOR = """  document.addEventListener('click', function (e) {
    var t = e.target.closest ? e.target.closest('[data-level],[data-toggle]') : null;"""
_HIDE_JS_NEW = """  document.addEventListener('click', function (e) {
    if (e.target.closest && e.target.closest('#btn-hide')) {
      var pg = pageEl();
      if (pg) pg.classList.remove('peeking');
      applyMask();
      cap('مخفي');
      return;
    }
    var t = e.target.closest ? e.target.closest('[data-level],[data-toggle]') : null;"""
if _HIDE_JS_ANCHOR in shell:
    shell = shell.replace(_HIDE_JS_ANCHOR, _HIDE_JS_NEW, 1); print('hide js: ok')
else:
    print('hide js: MISSING')



# ================= header fits, page control inside the reciting screen =================
_H_OLD = """      if (mt) mt.textContent = 'سورة ' + NAMES[sn] + ' \\u00b7 الجزء ' + ar(juzOf(mem.page)) + ' \\u00b7 صفحة ' + ar(mem.page);"""
_H_NEW = """      if (mt) mt.textContent = 'سورة ' + NAMES[sn] + ' \\u00b7 صفحة ' + ar(mem.page);"""
if _H_OLD in shell:
    shell = shell.replace(_H_OLD, _H_NEW, 1); print('memo header: ok')
else:
    print('memo header: MISSING')

_PG_ANCHOR = """'<span class="chip" id="memo-hints">تلميحات ٠</span>' +"""
_PG_NEW = """'<span class="chip" id="memo-hints">تلميحات ٠</span>' +
          '<span class="pgctl"><button class="ctl" data-pg="-1" aria-label="الصفحة اللي قبل">‹</button>' +
          '<button class="ctl" data-pg="1" aria-label="الصفحة اللي بعد">›</button></span>' +"""
if _PG_ANCHOR in shell:
    shell = shell.replace(_PG_ANCHOR, _PG_NEW, 1); print('page control: ok')
else:
    print('page control: MISSING')

_PG_JS_OLD = """  document.addEventListener('click', function (e) {
    if (e.target.closest && e.target.closest('#btn-hide')) {"""
_PG_JS_NEW = """  document.addEventListener('click', function (e) {
    var pgb = e.target.closest ? e.target.closest('[data-pg]') : null;
    if (pgb) {
      var d = +pgb.getAttribute('data-pg');
      var np = Math.max(1, Math.min(604, (mem.page || 604) + d));
      mem.page = np; save();
      var wasRunning = !!ENG.running;
      if (wasRunning) stopListening();
      drawPage(np);
      resetMemo();
      if (wasRunning) setTimeout(startListening, 250);
      return;
    }
    if (e.target.closest && e.target.closest('#btn-hide')) {"""
if _PG_JS_OLD in shell:
    shell = shell.replace(_PG_JS_OLD, _PG_JS_NEW, 1); print('page control js: ok')
else:
    print('page control js: MISSING')


# ================= page + surah control inside the reciting screen and the reader =================
_SP_ANCHOR = """  /* where the reciter actually is: the page follows, it does not lead */"""
_SP_NEW = """  /* surah -> first page, built from the reader's own surah header rows */
  var SURAH_PAGE = null;
  function buildSurahPage() {
    SURAH_PAGE = {};
    for (var n = 1; n <= 604; n++) {
      var rows = PAGES[n] || [];
      for (var r = 0; r < rows.length; r++) {
        if (rows[r][0] === 2 && rows[r][1] && SURAH_PAGE[rows[r][1]] === undefined) SURAH_PAGE[rows[r][1]] = n;
      }
    }
    return SURAH_PAGE;
  }
  function openSurahSheet() {
    if (!SURAH_PAGE) buildSurahPage();
    var sheet = $('#surah-sheet');
    if (!sheet) return;
    if (!sheet.dataset.built) {
      var h = '';
      for (var sn = 1; sn <= 114; sn++) {
        if (!NAMES[sn] || !SURAH_PAGE[sn]) continue;
        h += '<button class="srow-it" data-sn="' + sn + '"><span class="nm">' + NAMES[sn] + '</span>' +
             '<span class="pg">صفحة ' + ar(SURAH_PAGE[sn]) + '</span></button>';
      }
      sheet.innerHTML = '<div><div class="sh-hdr"><span>السور</span><button class="ctl" id="sh-close">إغلاق</button></div><div class="sh-list">' + h + '</div></div>';
      sheet.dataset.built = '1';
    }
    sheet.style.display = 'flex';
  }
  function jumpToSurah(sn) {
    if (!SURAH_PAGE) buildSurahPage();
    var pg = SURAH_PAGE[sn];
    if (!pg) return;
    var wasRunning = !!ENG.running;
    if (wasRunning) stopListening();
    mem.page = pg; save();
    drawPage(pg); resetMemo();
    var mt = $('#memo-title');
    if (mt && NAMES[sn]) mt.textContent = 'سورة ' + NAMES[sn] + ' \\u00b7 صفحة ' + ar(pg);
    var rt = $('#reader-title');
    if (rt && NAMES[sn]) rt.textContent = 'سورة ' + NAMES[sn];
    $('#surah-sheet').style.display = 'none';
    if (wasRunning) setTimeout(startListening, 250);
  }

  /* where the reciter actually is: the page follows, it does not lead */"""
if _SP_ANCHOR in shell:
    shell = shell.replace(_SP_ANCHOR, _SP_NEW, 1); print('surah map: ok')
else:
    print('surah map: MISSING')

_READER_HDR = """'<span class="chip" id="reader-chip">صفحة ٦٠٤</span>' +"""
_READER_NEW = """'<span class="pgctl"><button class="ctl" data-pg="-1" aria-label="الصفحة اللي قبل">‹</button>' +
          '<button class="ctl" data-pg="1" aria-label="الصفحة اللي بعد">›</button></span>' +
          '<span class="chip" id="reader-chip">صفحة ٦٠٤</span>' +"""
if _READER_HDR in shell:
    shell = shell.replace(_READER_HDR, _READER_NEW, 1); print('reader pgctl: ok')
else:
    print('reader pgctl: MISSING')

_SHEET_JS = """
  /* the surah list: opened from the header, never leaves the screen */
  document.addEventListener('click', function (e) {
    var t = e.target;
    if (t.closest && (t.closest('#memo-title') || t.closest('#reader-title'))) { openSurahSheet(); return; }
    if (t.closest && t.closest('#sh-close')) { var sh = $('#surah-sheet'); if (sh) sh.style.display = 'none'; return; }
    var it = t.closest ? t.closest('[data-sn]') : null;
    if (it) { jumpToSurah(+it.getAttribute('data-sn')); return; }
  });
"""
_SH_OLD = """  document.addEventListener('click', function (e) {
    var pgb = e.target.closest ? e.target.closest('[data-pg]') : null;"""
_SH_NEW = _SHEET_JS + """  document.addEventListener('click', function (e) {
    var pgb = e.target.closest ? e.target.closest('[data-pg]') : null;"""
if _SH_OLD in shell:
    shell = shell.replace(_SH_OLD, _SH_NEW, 1); print('sheet js: ok')
else:
    print('sheet js: MISSING')

_SHEET_DOM = """  D.body.appendChild(shell);"""
_SHEET_DOM_NEW = """  D.body.appendChild(shell);
  var _sheet = D.createElement('div');
  _sheet.id = 'surah-sheet';
  _sheet.setAttribute('style', 'display:none;position:fixed;inset:0;z-index:60;background:rgba(9,26,17,.72);align-items:flex-end;');
  D.body.appendChild(_sheet);"""
if _SHEET_DOM in shell:
    shell = shell.replace(_SHEET_DOM, _SHEET_DOM_NEW, 1); print('sheet dom: ok')
else:
    print('sheet dom: MISSING')


# ================= the mushaf is the surface: free flipping =================
_FLIP_ANCHOR = """  /* surah -> first page, built from the reader's own surah header rows */"""
_FLIP_NEW = """  /* the mushaf turns like a mushaf: a swipe moves one page, the recorder keeps running */
  function flipPage(d) {
    var np = Math.max(1, Math.min(604, (mem.page || 604) + d));
    if (np === mem.page) return;
    var pg = document.querySelector('#stage .page');
    var outX = d > 0 ? -46 : 46, inX = d > 0 ? 46 : -46;
    if (pg) {
      pg.style.transition = 'transform .17s ease-out, opacity .17s ease-out';
      pg.style.transform = 'translateX(' + outX + 'px)';
      pg.style.opacity = '0.3';
    }
    setTimeout(function () {
      mem.page = np; save();
      drawPage(np); resetMemo();
      var nm = (typeof surahNameOfPage === 'function') ? surahNameOfPage(np) : null;
      if (nm) { var mt = $('#memo-title'); if (mt) mt.textContent = 'سورة ' + nm + ' \\u00b7 صفحة ' + ar(np); }
      var p2 = document.querySelector('#stage .page');
      if (p2) {
        p2.style.transition = 'none';
        p2.style.transform = 'translateX(' + inX + 'px)';
        p2.style.opacity = '0.3';
        requestAnimationFrame(function () {
          p2.style.transition = 'transform .17s ease-out, opacity .17s ease-out';
          p2.style.transform = 'translateX(0)';
          p2.style.opacity = '1';
        });
      }
    }, 170);
  }
  function attachFlip(sel) {
    var box = document.querySelector(sel);
    if (!box || box.dataset.flip) return;
    box.dataset.flip = '1';
    var x0 = null, y0 = null;
    box.addEventListener('touchstart', function (e) { var t = e.touches[0]; x0 = t.clientX; y0 = t.clientY; }, { passive: true });
    box.addEventListener('touchend', function (e) {
      if (x0 === null) return;
      var t = e.changedTouches[0], dx = t.clientX - x0, dy = t.clientY - y0;
      x0 = null;
      if (Math.abs(dx) < 45 || Math.abs(dy) > Math.abs(dx)) return;
      flipPage(dx < 0 ? 1 : -1);
    }, { passive: true });
    var mx = null, my = null;
    box.addEventListener('mousedown', function (e) { mx = e.clientX; my = e.clientY; });
    box.addEventListener('mouseup', function (e) {
      if (mx === null) return;
      var dx = e.clientX - mx, dy = e.clientY - my; mx = null;
      if (Math.abs(dx) < 45 || Math.abs(dy) > Math.abs(dx)) return;
      flipPage(dx < 0 ? 1 : -1);
    });
  }

  /* surah -> first page, built from the reader's own surah header rows */"""
if _FLIP_ANCHOR in shell:
    shell = shell.replace(_FLIP_ANCHOR, _FLIP_NEW, 1); print('flip: ok')
else:
    print('flip: MISSING')

_ATTACH_OLD = """      if (n === 'settings' && typeof renderSwitches === 'function') renderSwitches();"""
_ATTACH_NEW = """      if (n === 'settings' && typeof renderSwitches === 'function') renderSwitches();
      if (n === 'memo' || n === 'reader') setTimeout(function () {
        attachFlip(n === 'memo' ? '#screen-memo .pagebox' : '#screen-reader .pagebox');
      }, 120);"""
if _ATTACH_OLD in shell:
    shell = shell.replace(_ATTACH_OLD, _ATTACH_NEW, 1); print('attach: ok')
else:
    print('attach: MISSING')

_HOOK_OLD = """                      guard: function () { return ENG.guard; },"""
_HOOK_NEW = """                      guard: function () { return ENG.guard; },
                      flip: flipPage,
                      mem: function () { return mem; },"""
if _HOOK_OLD in shell:
    shell = shell.replace(_HOOK_OLD, _HOOK_NEW, 1); print('hook: ok')
else:
    print('hook: MISSING')


# ================= a masked page says so, so it never reads as broken =================
_NOTE_ANCHOR = """'<div class="pagebox"><div class="holder"><div class="pagescale" id="memo-scale"></div></div></div>' +"""
_NOTE_NEW = """'<div class="pagebox"><div class="holder"><div class="pagescale" id="memo-scale"></div></div>' +
          '<div class="masknote" id="mask-note">الكلام مخفي لحد ما تقراه</div></div>' +"""
if _NOTE_ANCHOR in shell:
    shell = shell.replace(_NOTE_ANCHOR, _NOTE_NEW, 1); print('note markup: ok')
else:
    print('note markup: MISSING')

_NOTE_JS_OLD = """  function applyMask() {
    var p = pageEl();
    if (!p) return;
    p.classList.toggle('pagemask', inMemo() && MODE === 'memo');"""
_NOTE_JS_NEW = """  function applyMask() {
    var p = pageEl();
    if (!p) return;
    p.classList.toggle('pagemask', inMemo() && MODE === 'memo');
    var note = $('#mask-note');
    if (note) {
      var show = inMemo() && MODE === 'memo';
      note.style.display = show ? 'block' : 'none';
      if (show) {
        var snm = (typeof surahNameOfPage === 'function') ? surahNameOfPage(mem.page) : null;
        note.textContent = (snm ? 'سورة ' + snm + ' · ' : '') + 'صفحة ' + ar(mem.page) + ' · الكلام مخفي لحد ما تقراه';
      }
    }"""
if _NOTE_JS_OLD in shell:
    shell = shell.replace(_NOTE_JS_OLD, _NOTE_JS_NEW, 1); print('note js: ok')
else:
    print('note js: MISSING')


# ================= the page turns itself when detection crosses the boundary =================
_TURN_OLD = """  function turnTo(pg, key) {
    mem.page = pg; save();
    drawPage(pg);"""
_TURN_NEW = """  function turnTo(pg, key) {
    if (ENG.turning) { ENG.turnPending = pg; return; }
    ENG.turning = true;
    var pgEl = document.querySelector('#stage .page');
    var fwd = pg > mem.page;
    if (pgEl) {
      pgEl.style.transition = 'transform .17s ease-out, opacity .17s ease-out';
      pgEl.style.transform = 'translateX(' + (fwd ? -46 : 46) + 'px)';
      pgEl.style.opacity = '0.3';
    }
    setTimeout(function () { turnToNow(pg, key, fwd); }, 170);
  }
  function turnToNow(pg, key, fwd) {
    mem.page = pg; save();
    drawPage(pg);"""
assert _TURN_OLD in shell
shell = shell.replace(_TURN_OLD, _TURN_NEW, 1)

_TURN_END_OLD = """    ENG.turns = (ENG.turns || 0) + 1;
  }"""
_TURN_END_NEW = """    ENG.turns = (ENG.turns || 0) + 1;
    var p2 = document.querySelector('#stage .page');
    if (p2) {
      p2.style.transition = 'none';
      p2.style.transform = 'translateX(' + (fwd ? 46 : -46) + 'px)';
      p2.style.opacity = '0.3';
      requestAnimationFrame(function () {
        p2.style.transition = 'transform .17s ease-out, opacity .17s ease-out';
        p2.style.transform = 'translateX(0)';
        p2.style.opacity = '1';
      });
    }
    ENG.turning = false;
    var pend = ENG.turnPending; ENG.turnPending = null;
    if (pend && pend !== mem.page) { var k2 = ENG.lastKey; setTimeout(function () { turnTo(pend, k2); }, 40); }
  }"""
assert _TURN_END_OLD in shell
shell = shell.replace(_TURN_END_OLD, _TURN_END_NEW, 1)

# the blank page names its surah and page so a turn is legible
_NOTE_OLD = """      if (show) note.textContent = 'صفحة ' + ar(mem.page) + ' \\u00b7 الكلام مخفي لحد ما تقراه';"""
_NOTE_NEW = """      if (show) {
        var snm = (typeof surahNameOfPage === 'function') ? surahNameOfPage(mem.page) : null;
        note.textContent = (snm ? 'سورة ' + snm + ' \\u00b7 ' : '') + 'صفحة ' + ar(mem.page) + ' \\u00b7 الكلام مخفي لحد ما تقراه';
      }"""
if _NOTE_OLD in shell:
    shell = shell.replace(_NOTE_OLD, _NOTE_NEW, 1); print('note surah: ok')
else:
    print('note surah: MISSING')
print('auto turn: ok')


_SKIP_OLD = """  function skipWrong() {
    var i = idxOf(M.pausedKey);
    if (i >= 0 && M.queue[i]) { M.queue[i].classList.remove('err'); M.idx = Math.max(M.idx, i + 1); }
    closeErr(); applyMask(); startListening();
  }"""
_SKIP_NEW = """  function skipWrong() {
    var i = idxOf(M.pausedKey);
    if (i >= 0 && M.queue[i]) { M.queue[i].classList.remove('err'); M.idx = Math.max(M.idx, i + 1); }
    closeErr();
    /* the engine kept listening while the card was up: resync to where it actually is */
    if (ENG.running && ENG.lastKey) {
      var j = idxOf(ENG.lastKey);
      if (j >= 0) M.idx = Math.max(M.idx, j + 1);
    }
    applyMask(); updateCap();
    if (!ENG.running) startListening();
    else if (current === 'memo') $('#memo-strip').style.display = 'flex';
  }"""
if _SKIP_OLD in shell:
    shell = shell.replace(_SKIP_OLD, _SKIP_NEW, 1); print('skipWrong: ok')
else:
    print('skipWrong: MISSING')


# ================= reader header: one control per purpose, one page number, real surah name =================
_RH_OLD = """'<span class="pgctl"><button class="ctl" data-pg="-1" aria-label="الصفحة اللي قبل">‹</button>' +
          '<button class="ctl" data-pg="1" aria-label="الصفحة اللي بعد">›</button></span>' +
          '<span class="chip" id="reader-chip">صفحة ٦٠٤</span>' +"""
if _RH_OLD in shell:
    shell = shell.replace(_RH_OLD, '', 1); print('reader header trimmed: ok')
else:
    print('reader header trimmed: MISSING')

_RT_OLD = """'<div class="ttl" id="reader-title">سورة الإخلاص · صفحة ٦٠٤</div>' +"""
_RT_NEW = """'<div class="ttl" id="reader-title">سورة الإخلاص</div>' +"""
if _RT_OLD in shell:
    shell = shell.replace(_RT_OLD, _RT_NEW, 1); print('reader title: ok')
else:
    print('reader title: MISSING')

# the surah he is actually in, remembered, not guessed from the page
_NT_OLD = """      var sn = +String(key).split(':')[0];
      if (!NAMES[sn]) return;"""
_NT_NEW = """      var sn = +String(key).split(':')[0];
      if (!NAMES[sn]) return;
      mem.lastSurah = sn; save();"""
if _NT_OLD in shell:
    shell = shell.replace(_NT_OLD, _NT_NEW, 1); print('lastSurah: ok')
else:
    print('lastSurah: MISSING')

_RT2_OLD = """      if (rt) rt.textContent = 'سورة ' + NAMES[sn] + ' \\u00b7 الجزء ' + ar(juzOf(mem.page));"""
_RT2_NEW = """      if (rt) rt.textContent = 'سورة ' + NAMES[sn];"""
if _RT2_OLD in shell:
    shell = shell.replace(_RT2_OLD, _RT2_NEW, 1); print('reader title text: ok')
else:
    print('reader title text: MISSING')

# home: the surah of his last position, not a placeholder
_CT_OLD = """     var cnm = surahNameOfPage(mem.page);
     $('#cont-title').textContent = 'سورة ' + (cnm || SURAH_NAME) + ' \\u00b7 صفحة ' + ar(mem.page);"""
_CT_NEW = """     var cnm = (mem.lastSurah && NAMES[mem.lastSurah]) ? NAMES[mem.lastSurah] : surahNameOfPage(mem.page);
     $('#cont-title').textContent = 'سورة ' + (cnm || '') + ' \\u00b7 صفحة ' + ar(mem.page);"""
if _CT_OLD in shell:
    shell = shell.replace(_CT_OLD, _CT_NEW, 1); print('home title: ok')
else:
    print('home title: MISSING')


_A1 = "var cnm = surahNameOfPage(mem.page);"
_A2 = "var cnm = (mem.lastSurah && NAMES[mem.lastSurah]) ? NAMES[mem.lastSurah] : surahNameOfPage(mem.page);"
if _A1 in shell:
    shell = shell.replace(_A1, _A2, 1); print('cnm: ok')
else:
    print('cnm: MISSING')
_B1 = "(cnm || SURAH_NAME)"
if _B1 in shell:
    shell = shell.replace(_B1, "(cnm || '')", 1); print('placeholder gone: ok')
else:
    print('placeholder gone: MISSING')


# ================= the index: visible icon, surahs + juz + bookmarks, page field =================
_IDX_ICON_R = """'<div class="ttl" id="reader-title">سورة الإخلاص</div>' +"""
_IDX_ICON_R_NEW = """'<div class="ttl" id="reader-title">سورة الإخلاص</div>' +
          '<span class="spacer"></span>' +
          '<button class="iconbtn" id="btn-bm" aria-label="علامة">\\u2691</button>' +
          '<button class="iconbtn" id="btn-index" aria-label="الفهرس">' + IC.book + '</button>' +"""
if _IDX_ICON_R in shell:
    shell = shell.replace(_IDX_ICON_R, _IDX_ICON_R_NEW, 1); print('reader icons: ok')
else:
    print('reader icons: MISSING')

_IDX_ICON_M = """'<span class="chip" id="memo-hints">تلميحات ٠</span>' +"""
_IDX_ICON_M_NEW = """'<button class="iconbtn" id="btn-bm-m" aria-label="علامة">\\u2691</button>' +
          '<button class="iconbtn" id="btn-index-m" aria-label="الفهرس">' + IC.book + '</button>' +
          '<span class="chip" id="memo-hints">تلميحات ٠</span>' +"""
if _IDX_ICON_M in shell:
    shell = shell.replace(_IDX_ICON_M, _IDX_ICON_M_NEW, 1); print('memo icons: ok')
else:
    print('memo icons: MISSING')

_OS_OLD = """  function openSurahSheet() {"""
_OS_NEW = """  /* one index: surahs, juz, bookmarks, and a page field */
  function bookmarkHere() {
    var pg = mem.page, sn = mem.lastSurah || (SURAH_PAGE && null);
    var nm = (sn && NAMES[sn]) ? NAMES[sn] : surahNameOfPage(pg);
    var label = (nm ? 'سورة ' + nm + ' \\u00b7 ' : '') + 'صفحة ' + ar(pg);
    mem.bookmarks = mem.bookmarks || [];
    if (mem.bookmarks.some(function (b) { return b.page === pg; })) {
      mem.bookmarks = mem.bookmarks.filter(function (b) { return b.page !== pg; });
    } else {
      mem.bookmarks.unshift({ page: pg, label: label, at: Date.now() });
    }
    save();
    cap(mem.bookmarks.some(function (b) { return b.page === pg; }) ? 'اتحفظت علامة' : 'اتشالت العلامة');
    try { syncBookmark(); } catch (e) {}
  }
  function jumpToPage(pg) {
    pg = Math.max(1, Math.min(604, pg | 0));
    var wasRunning = !!ENG.running;
    if (wasRunning) stopListening();
    mem.page = pg; save();
    drawPage(pg); resetMemo();
    var sn = surahNumOfPage(pg);
    if (sn) mem.lastSurah = sn;
    var nm = sn ? NAMES[sn] : surahNameOfPage(pg);
    var mt = $('#memo-title'); if (mt) mt.textContent = 'سورة ' + (nm || '') + ' \\u00b7 صفحة ' + ar(pg);
    var rt = $('#reader-title'); if (rt) rt.textContent = 'سورة ' + (nm || '');
    var sh = $('#surah-sheet'); if (sh) sh.style.display = 'none';
    if (wasRunning) setTimeout(startListening, 250);
  }
  function surahNumOfPage(n) {
    var rows = PAGES[n] || [];
    for (var r = 0; r < rows.length; r++) if (rows[r][0] === 2 && rows[r][1]) return rows[r][1];
    return 0;
  }
  function openIndex(seg) {
    if (!SURAH_PAGE) buildSurahPage();
    var sheet = $('#surah-sheet');
    if (!sheet) return;
    seg = seg || 'surah';
    var h = '';
    if (seg === 'surah') {
      for (var sn = 1; sn <= 114; sn++) {
        if (!NAMES[sn] || !SURAH_PAGE[sn]) continue;
        h += '<button class="srow-it" data-sn="' + sn + '"><span class="nm">' + NAMES[sn] + '</span>' +
             '<span class="pg">صفحة ' + ar(SURAH_PAGE[sn]) + '</span></button>';
      }
    } else if (seg === 'juz') {
      for (var j = 0; j < JUZ_START.length; j++) {
        h += '<button class="srow-it" data-jz="' + (j + 1) + '"><span class="nm">الجزء ' + ar(j + 1) + '</span>' +
             '<span class="pg">صفحة ' + ar(JUZ_START[j]) + '</span></button>';
      }
    } else {
      var bm = mem.bookmarks || [];
      if (!bm.length) {
        h = '<div class="bm-empty">مفيش علامات لسه.<br>افتح أي صفحة واضغط ⚑ فوق عشان تحفظها.</div>';
      } else {
        for (var b = 0; b < bm.length; b++) {
          h += '<div class="srow-it"><button class="bm-go" data-jp="' + bm[b].page + '"><span class="nm">' + bm[b].label +
               '</span><span class="pg">صفحة ' + ar(bm[b].page) + '</span></button>' +
               '<button class="bm-del" data-del="' + bm[b].page + '">حذف</button></div>';
        }
      }
    }
    sheet.innerHTML = '<div><div class="sh-hdr"><span>الفهرس</span><button class="ctl" id="sh-close">إغلاق</button></div>' +
      '<div class="sh-seg">' +
        '<button class="ctl' + (seg === 'surah' ? ' on' : '') + '" data-seg="surah">السور</button>' +
        '<button class="ctl' + (seg === 'juz' ? ' on' : '') + '" data-seg="juz">الأجزاء</button>' +
        '<button class="ctl' + (seg === 'marks' ? ' on' : '') + '" data-seg="marks">العلامات</button>' +
      '</div>' +
      '<div class="sh-go"><input id="sh-page" type="number" min="1" max="604" placeholder="صفحة ١-٦٠٤"><button class="ctl" id="sh-goto">اذهب</button></div>' +
      '<div class="sh-list">' + h + '</div></div>';
    sheet.style.display = 'flex';
  }
  function openSurahSheet() {"""
if _OS_OLD in shell:
    shell = shell.replace(_OS_OLD, _OS_NEW, 1); print('index fn: ok')
else:
    print('index fn: MISSING')

_IDX_JS_OLD = """    if (t.closest && (t.closest('#memo-title') || t.closest('#reader-title'))) { openSurahSheet(); return; }"""
_IDX_JS_NEW = """    if (t.closest && (t.closest('#btn-index') || t.closest('#btn-index-m'))) { openIndex('surah'); return; }
    if (t.closest && (t.closest('#btn-bm') || t.closest('#btn-bm-m'))) { bookmarkHere(); return; }
    var segb = t.closest ? t.closest('[data-seg]') : null;
    if (segb) { openIndex(segb.getAttribute('data-seg')); return; }
    var jz = t.closest ? t.closest('[data-jz]') : null;
    if (jz) { jumpToPage(JUZ_START[+jz.getAttribute('data-jz') - 1]); return; }
    var jp = t.closest ? t.closest('[data-jp]') : null;
    if (jp) { jumpToPage(+jp.getAttribute('data-jp')); return; }
    var del = t.closest ? t.closest('[data-del]') : null;
    if (del) { mem.bookmarks = (mem.bookmarks || []).filter(function (b) { return b.page !== +del.getAttribute('data-del'); }); save(); openIndex('marks'); return; }
    if (t.closest && t.closest('#sh-goto')) {
      var inp = document.querySelector('#sh-page');
      if (inp && inp.value) jumpToPage(+inp.value);
      return;
    }
    if (t.closest && (t.closest('#memo-title') || t.closest('#reader-title'))) { openIndex('surah'); return; }"""
if _IDX_JS_OLD in shell:
    shell = shell.replace(_IDX_JS_OLD, _IDX_JS_NEW, 1); print('index js: ok')
else:
    print('index js: MISSING')

# jumping to a surah goes through the same path
_JS_OLD2 = """  function jumpToSurah(sn) {
    if (!SURAH_PAGE) buildSurahPage();
    var pg = SURAH_PAGE[sn];
    if (!pg) return;"""
_JS_NEW2 = """  function jumpToSurah(sn) {
    if (!SURAH_PAGE) buildSurahPage();
    var pg = SURAH_PAGE[sn];
    if (!pg) return;
    return jumpToPage(pg);"""
if _JS_OLD2 in shell:
    shell = shell.replace(_JS_OLD2, _JS_NEW2, 1); print('surah jump: ok')
else:
    print('surah jump: MISSING')


# ================= a printed-page header line above the mushaf page =================
_PH_OLD = """'<div class="pagebox"><div class="holder"><div class="pagescale" id="reader-scale"></div></div></div>' +"""
_PH_NEW = """'<div class="pghead" id="reader-pghead"></div>' +
        '<div class="pagebox"><div class="holder"><div class="pagescale" id="reader-scale"></div></div></div>' +"""
if _PH_OLD in shell:
    shell = shell.replace(_PH_OLD, _PH_NEW, 1); print('pghead markup: ok')
else:
    print('pghead markup: MISSING')

_PH_JS_OLD = """    var rc = $('#reader-chip'); if (rc) rc.textContent = 'صفحة ' + ar(mem.page);"""
_PH_JS_NEW = """    var rc = $('#reader-chip'); if (rc) rc.textContent = 'صفحة ' + ar(mem.page);
    var ph = $('#reader-pghead');
    if (ph) {
      var snm2 = (mem.lastSurah && NAMES[mem.lastSurah]) ? NAMES[mem.lastSurah] : surahNameOfPage(mem.page);
      ph.textContent = (snm2 ? 'سورة ' + snm2 + ' \\u00b7 ' : '') + 'الجزء ' + ar(juzOf(mem.page));
    }"""
if _PH_JS_OLD in shell:
    shell = shell.replace(_PH_JS_OLD, _PH_JS_NEW, 1); print('pghead js: ok')
else:
    print('pghead js: MISSING')


# ================= list 1 leftovers + list 2: the swipe follows the mushaf =================
_L1A = """      ph.textContent = (snm2 ? 'سورة ' + snm2 + ' \\u00b7 ' : '') + 'الجزء ' + ar(juzOf(mem.page));"""
_L1B = """      ph.textContent = 'الجزء ' + ar(juzOf(mem.page));"""
if _L1A in shell:
    shell = shell.replace(_L1A, _L1B, 1); print('page line juz only: ok')
else:
    print('page line juz only: MISSING')

_L2A = """'<button class="ctl" id="sh-goto">روح</button>'"""
_L2B = """'<button class="ctl" id="sh-goto">اذهب</button>'"""
if _L2A in shell:
    shell = shell.replace(_L2A, _L2B, 1); print('اذهب: ok')
else:
    print('اذهب: MISSING')

_L3A = """placeholder="صفحة ١-٦٠٤\""""
_L3B = """placeholder="رقم الصفحة\""""
if _L3A in shell:
    shell = shell.replace(_L3A, _L3B, 1); print('placeholder: ok')
else:
    print('placeholder: MISSING')

# gesture direction: the spine is on the right, so dragging right advances
_G1 = """      flipPage(dx < 0 ? 1 : -1);
    }, { passive: true });"""
_G2 = """      flipPage(dx > 0 ? 1 : -1);   /* drag right = next page, like turning a mushaf */
    }, { passive: true });"""
if _G1 in shell:
    shell = shell.replace(_G1, _G2, 1); print('touch direction: ok')
else:
    print('touch direction: MISSING')

_G3 = """      flipPage(dx < 0 ? 1 : -1);
    });"""
_G4 = """      flipPage(dx > 0 ? 1 : -1);
    });"""
if _G3 in shell:
    shell = shell.replace(_G3, _G4, 1); print('mouse direction: ok')
else:
    print('mouse direction: MISSING')

# the animation follows the same direction: forward slides the page out to the right
_A1 = """    var outX = d > 0 ? -46 : 46, inX = d > 0 ? 46 : -46;"""
_A2 = """    var outX = d > 0 ? 46 : -46, inX = d > 0 ? -46 : 46;"""
if _A1 in shell:
    shell = shell.replace(_A1, _A2, 1); print('flip animation: ok')
else:
    print('flip animation: MISSING')


# ================= a manual flip must not kill a running session =================
_RP_OLD = """      mem.page = np; save();
      drawPage(np); resetMemo();"""
_RP_NEW = """      mem.page = np; save();
      drawPage(np);
      if (ENG.running) resetPageOnly(); else resetMemo();"""
if _RP_OLD in shell:
    shell = shell.replace(_RP_OLD, _RP_NEW, 1); print('flip keeps session: ok')
else:
    print('flip keeps session: MISSING')

_RP_FN = """  function flipPage(d) {"""
_RP_FN_NEW = """  /* clear the page without stopping the recorder: a flip must not end the session */
  function resetPageOnly() {
    M.idx = 0; M.hints = 0; M.mistakes = []; M.pausedKey = null; M.summary = null;
    closeErr(); setHints();
    if (pageEl()) $$('.w', pageEl()).forEach(function (el) { el.classList.remove('rev', 'err'); });
    buildQueue(); applyMask(); updateCap();
  }
  function flipPage(d) {"""
if _RP_FN in shell:
    shell = shell.replace(_RP_FN, _RP_FN_NEW, 1); print('resetPageOnly: ok')
else:
    print('resetPageOnly: MISSING')


# ================= the page turn: 3D leaf =================
_TURN_CSS = """
.screen .pagebox{perspective:1500px;}
.leaf{position:absolute;inset:0;transform-origin:100% 50%;transform-style:preserve-3d;
  will-change:transform;pointer-events:none;backface-visibility:hidden;}
.leaf::after{content:'';position:absolute;inset:0;pointer-events:none;
  background:linear-gradient(to left, rgba(0,0,0,.82), rgba(0,0,0,.28) 55%, rgba(0,0,0,0));
  opacity:var(--sh,0);transition:opacity .06s linear;}
.leaf .page{opacity:var(--ink,1);transition:opacity .06s linear;}
.leaf{box-shadow:-26px 0 46px rgba(0,0,0,var(--cast,0));}
"""
FIX_CSS = FIX_CSS.replace('<style>', '<style>' + _TURN_CSS, 1)

_TURN_JS = open('/workspace/rattil/engine/turn.js', encoding='utf-8').read()
_ANCHOR = "  function flipPage(d) {"
if _ANCHOR in shell:
    shell = shell.replace(_ANCHOR, _TURN_JS + "\n" + _ANCHOR, 1); print('turn js: ok')
else:
    print('turn js: MISSING')

_FLIP_OLD = """  function flipPage(d) {
    var np = Math.max(1, Math.min(604, (mem.page || 604) + d));
    if (np === mem.page) return;"""
_FLIP_NEW = """  function flipPage(d) {
    var np = Math.max(1, Math.min(604, (mem.page || 604) + d));
    if (np === mem.page) return;
    if (turnBegin()) {
      TURN.dir = d;
      turnCommitTo(np);
      var t0 = performance.now();
      (function step() {
        var k = Math.min(1, (performance.now() - t0) / 260);
        turnSet(d * 180 * (1 - Math.pow(1 - k, 3)));
        if (k < 1) requestAnimationFrame(step); else turnFinish(true);
      })();
      return;
    }"""
if _FLIP_OLD in shell:
    shell = shell.replace(_FLIP_OLD, _FLIP_NEW, 1); print('flip uses leaf: ok')
else:
    print('flip uses leaf: MISSING')


# ================= the gesture follows the finger =================
_GEST_OLD = """    box.addEventListener('touchstart', function (e) { var t = e.touches[0]; x0 = t.clientX; y0 = t.clientY; }, { passive: true });
    box.addEventListener('touchend', function (e) {
      if (x0 === null) return;
      var t = e.changedTouches[0], dx = t.clientX - x0, dy = t.clientY - y0;
      x0 = null;
      if (Math.abs(dx) < 45 || Math.abs(dy) > Math.abs(dx)) return;
      flipPage(dx > 0 ? 1 : -1);   /* drag right = next page, like turning a mushaf */
    }, { passive: true });"""
_GEST_NEW = """    var dragging = false;
    box.addEventListener('touchstart', function (e) {
      var t = e.touches[0]; x0 = t.clientX; y0 = t.clientY; dragging = false;
    }, { passive: true });
    box.addEventListener('touchmove', function (e) {
      if (x0 === null) return;
      var t = e.touches[0], dx = t.clientX - x0, dy = t.clientY - y0;
      if (Math.abs(dy) > Math.abs(dx)) return;
      if (!dragging) {
        if (Math.abs(dx) < 10) return;
        var d = dx > 0 ? 1 : -1;
        var np = Math.max(1, Math.min(604, (mem.page || 604) + d));
        if (np === mem.page) return;
        if (!turnBegin()) return;
        TURN.dir = d; dragging = true;
        turnCommitTo(np);
      }
      var a = Math.max(0, Math.min(180, Math.abs(dx) / TURN.w * 180)) * TURN.dir;
      turnSet(a);
    }, { passive: true });
    box.addEventListener('touchend', function (e) {
      if (x0 === null) return;
      var t = e.changedTouches[0], dx = t.clientX - x0;
      x0 = null;
      if (!dragging) return;
      dragging = false;
      turnFinish(Math.abs(dx) > TURN.w * 0.22);
    }, { passive: true });"""
if _GEST_OLD in shell:
    shell = shell.replace(_GEST_OLD, _GEST_NEW, 1); print('finger drag: ok')
else:
    print('finger drag: MISSING')


# the page number changes when the turn lands, not when it starts
_NUM_OLD = """  function turnCommitTo(np) {
    mem.page = np; save();"""
_NUM_NEW = """  function turnCommitTo(np) {
    TURN.from = mem.page;
    mem.page = np; save();"""
if _NUM_OLD in shell:
    shell = shell.replace(_NUM_OLD, _NUM_NEW, 1); print('turn from: ok')
else:
    print('turn from: MISSING')

_FIN_OLD = """    setTimeout(function () { if (leaf.parentNode) leaf.parentNode.removeChild(leaf); }, 280);"""
_FIN_NEW = """    setTimeout(function () {
      if (leaf.parentNode) leaf.parentNode.removeChild(leaf);
      var rp = $('#reader-pg'); if (rp) rp.textContent = ar(mem.page);
    }, 280);"""
if _FIN_OLD in shell:
    shell = shell.replace(_FIN_OLD, _FIN_NEW, 1); print('turn finish number: ok')
else:
    print('turn finish number: MISSING')

_HOLD_OLD = """    var nm = (typeof surahNameOfPage === 'function') ? surahNameOfPage(np) : null;
    var mt = $('#memo-title');
    if (mt && nm) mt.textContent = '\u0633\u0648\u0631\u0629 ' + nm + ' \u00b7 \u0635\u0641\u062d\u0629 ' + ar(np);"""
_HOLD_NEW = """    var nm = (typeof surahNameOfPage === 'function') ? surahNameOfPage(np) : null;
    var mt = $('#memo-title');
    if (mt && nm) mt.textContent = '\u0633\u0648\u0631\u0629 ' + nm + ' \u00b7 \u0635\u0641\u062d\u0629 ' + ar(TURN.from || np);
    var rp0 = $('#reader-pg'); if (rp0) rp0.textContent = ar(TURN.from || np);"""
if _HOLD_OLD in shell:
    shell = shell.replace(_HOLD_OLD, _HOLD_NEW, 1); print('hold number: ok')
else:
    print('hold number: MISSING')


# changing the page must not kill a running session
_PG_OLD = """      var wasRunning = !!ENG.running;
      if (wasRunning) stopListening();
      drawPage(np);
      resetMemo();
      if (wasRunning) setTimeout(startListening, 250);
      return;"""
_PG_NEW = """      drawPage(np);
      if (ENG.running) resetPageOnly(); else resetMemo();
      var snm3 = (typeof surahNameOfPage === 'function') ? surahNameOfPage(np) : null;
      if (snm3) { var mt3 = $('#memo-title'); if (mt3) mt3.textContent = '\u0633\u0648\u0631\u0629 ' + snm3 + ' \u00b7 \u0635\u0641\u062d\u0629 ' + ar(np); }
      return;"""
if _PG_OLD in shell:
    shell = shell.replace(_PG_OLD, _PG_NEW, 1); print('pg keeps session: ok')
else:
    print('pg keeps session: MISSING')


# ================= list 3, batch 1: record on demand, one veil toggle, no hints, end with a result =================
# 1. nothing listens until he presses record
_MS_OLD = """        prep(); /* inside the tap */
        resetMemo(); show('memo');
        setTimeout(function () { drawPage(mem.page); resetMemo(); setTimeout(startListening, 150); }, 80);"""
_MS_NEW = """        prep(); /* inside the tap, so the mic is ready when he asks for it */
        resetMemo(); show('memo');
        setTimeout(function () { drawPage(mem.page); resetMemo(); }, 80);"""
if _MS_OLD in shell:
    shell = shell.replace(_MS_OLD, _MS_NEW, 1); print('no autostart: ok')
else:
    print('no autostart: MISSING')

# 2 + 4. one veil toggle, no hint button
_STRIP_OLD = """'<button class="ctl" id="btn-peek">' + IC.eye + 'شوف</button>' +"""
_STRIP_NEW = """'<button class="ctl" id="btn-veil">' + IC.eye + 'إخفاء</button>' +"""
if _STRIP_OLD in shell:
    shell = shell.replace(_STRIP_OLD, _STRIP_NEW, 1); print('veil button: ok')
else:
    print('veil button: MISSING')

_HINT_OLD = """'<button class="ctl" id="btn-hint">' + IC.bulb + 'لمّحلي</button>' +"""
_HINT_NEW = """'<span class="ctl" style="visibility:hidden">' + IC.bulb + 'لمّحلي</span>' +"""
if _HINT_OLD in shell:
    shell = shell.replace(_HINT_OLD, _HINT_NEW, 1); print('hint button gone: ok')
else:
    print('hint button gone: MISSING')

# 7. the record button ends the session and shows the result
_MIC_OLD = """  $('#btn-mic2').addEventListener('click', function () {
    if (M.timer) stopListening(); else startListening();
  });"""
_MIC_NEW = """  function toggleRecord() {
    if (ENG.running || M.timer) {
      stopListening();
      /* stopping is not a result: a session where nothing was heard says nothing on the sheet */
      if (current === 'memo') setTimeout(function () {
        if (revealedWords() > 0 || M.mistakes.length) finish();
        else cap('وقّفت. اضغط المايك لما تكون جاهز');
      }, 220);
    } else {
      startListening();
    }
  }
  $('#btn-mic2').addEventListener('click', toggleRecord);"""
if _MIC_OLD in shell:
    shell = shell.replace(_MIC_OLD, _MIC_NEW, 1); print('record ends: ok')
else:
    print('record ends: MISSING')

_MIC2_OLD = """  $('#btn-mic').addEventListener('click', function () {
    if (M.timer) stopListening(); else startListening();
  });"""
_MIC2_NEW = """  $('#btn-mic').addEventListener('click', function () { toggleRecord(); });"""
if _MIC2_OLD in shell:
    shell = shell.replace(_MIC2_OLD, _MIC2_NEW, 1); print('mic toggle: ok')
else:
    print('mic toggle: MISSING')

_VEIL_OLD = """  $('#btn-peek').addEventListener('click', function () {
    var p = pageEl(); if (!p) return;
    p.classList.add('peeking');
    setTimeout(function () { p.classList.remove('peeking'); }, 3000);
  });"""
_VEIL_NEW = """  $('#btn-veil').addEventListener('click', function () {
    var p = pageEl(); if (!p) return;
    var on = p.classList.toggle('peeking');
    var b = $('#btn-veil');
    if (b) b.innerHTML = IC.eye + (on ? 'إخفاء' : 'شوف');
    cap(on ? 'الصفحة ظاهرة' : 'الصفحة مخفية');
  });"""
if _VEIL_OLD in shell:
    shell = shell.replace(_VEIL_OLD, _VEIL_NEW, 1); print('veil toggle: ok')
else:
    print('veil toggle: MISSING')

_HB_OLD = """  $('#btn-hint').addEventListener('click', function () { revealNext(true); });"""
if _HB_OLD in shell:
    shell = shell.replace(_HB_OLD, "", 1); print('hint binding gone: ok')
else:
    print('hint binding gone: MISSING')


# ================= list 3, batch 1b: progress survives leaving the page; no caption while reciting =================
# 8. what he recited is saved even if he leaves without finishing
_PROG_OLD = """  function stopListening() {
    stopFile();"""
_PROG_NEW = """  function saveProgress() {
    try {
      var rec = ENG.recited || {}, ayahs = {}, words = 0;
      for (var k in rec) { if (!rec.hasOwnProperty(k)) continue; if (k.slice(-4) === ':end') continue;
        words++; ayahs[k.slice(0, k.lastIndexOf(':'))] = 1; }
      var n = Object.keys(ayahs).length;
      if (!n) return;
      mem.sessions = mem.sessions || [];
      var today = dayKey();
      var last = mem.sessions[mem.sessions.length - 1];
      if (last && last.day === today && last.open) { last.ayahs = n; last.words = words; last.page = mem.page; }
      else mem.sessions.push({ day: today, ayahs: n, words: words, page: mem.page, at: Date.now(), open: true });
      save();
    } catch (e) {}
  }
  function stopListening() {
    saveProgress();
    stopFile();"""
if _PROG_OLD in shell:
    shell = shell.replace(_PROG_OLD, _PROG_NEW, 1); print('save progress: ok')
else:
    print('save progress: MISSING')

# 9. no caption line under the page while he is reciting
_CAP_OLD = """    cap.textContent = done < total ? ('سامعك، كمّل · ' + ar(done) + (done === 1 ? ' كلمة' : ' كلمات'))
                                   : 'خلّصت المقطع';"""
_CAP_NEW = """    cap.textContent = '';"""
if _CAP_OLD in shell:
    shell = shell.replace(_CAP_OLD, _CAP_NEW, 1); print('caption quiet: ok')
else:
    print('caption quiet: MISSING')


# ================= list 4: the two modes have their own strips =================
_SM_OLD = """'<div class="memo-strip" id="memo-strip">' +
          '<button class="ctl" id="btn-hide">' + IC.eye + 'إخفاء</button>' + 
          '<button class="ctl" id="btn-veil">' + IC.eye + 'إخفاء</button>' +
          '<button class="mic" id="btn-mic" aria-label="سمّع">' + IC.mic +
            '<span class="bars"><i></i><i></i><i></i></span></button>' +
          '<span class="ctl" style="visibility:hidden">' + IC.bulb + 'لمّحلي</span>' +
        '</div>' +"""
_SM_NEW = """'<div class="memo-strip" id="memo-strip">' +
          '<button class="ctl" id="btn-veil">' + IC.eye + 'إخفاء</button>' +
          '<button class="mic" id="btn-mic" aria-label="سمّع">' + IC.mic +
            '<span class="bars"><i></i><i></i><i></i></span></button>' +
          '<span class="ctl" style="visibility:hidden"></span>' +
        '</div>' +
        '<div class="memo-strip" id="strip-review" style="display:none">' +
          '<span class="ctl" style="visibility:hidden"></span>' +
          '<button class="mic" id="btn-mic-r" aria-label="سمّع">' + IC.mic +
            '<span class="bars"><i></i><i></i><i></i></span></button>' +
          '<span class="ctl" style="visibility:hidden"></span>' +
        '</div>' +"""
if _SM_OLD in shell:
    shell = shell.replace(_SM_OLD, _SM_NEW, 1); print('two strips: ok')
else:
    print('two strips: MISSING')

_SHOW_STRIP = """
  /* each mode has its own strip: مراجعة has no veil and no hints at all */
  function showStrip() {
    var m = $('#memo-strip'), r = $('#strip-review');
    var review = (MODE === 'review');
    if (m) m.style.display = review ? 'none' : 'flex';
    if (r) r.style.display = review ? 'flex' : 'none';
  }
"""
_SS_ANCHOR = """  function toggleRecord() {"""
if _SS_ANCHOR in shell:
    shell = shell.replace(_SS_ANCHOR, _SHOW_STRIP + _SS_ANCHOR, 1); print('showStrip: ok')
else:
    print('showStrip: MISSING')

_BIND_OLD = """  $('#btn-mic').addEventListener('click', function () { toggleRecord(); });"""
_BIND_NEW = """  $('#btn-mic').addEventListener('click', function () { toggleRecord(); });
  $('#btn-mic-r').addEventListener('click', function () { toggleRecord(); });"""
if _BIND_OLD in shell:
    shell = shell.replace(_BIND_OLD, _BIND_NEW, 1); print('review mic: ok')
else:
    print('review mic: MISSING')

# the strips follow the mode when the screen opens
_OPEN_OLD = """        resetMemo(); show('memo');
        setTimeout(function () { drawPage(mem.page); resetMemo(); }, 80);"""
_OPEN_NEW = """        resetMemo(); show('memo'); showStrip();
        setTimeout(function () { drawPage(mem.page); resetMemo(); showStrip(); }, 80);"""
if _OPEN_OLD in shell:
    shell = shell.replace(_OPEN_OLD, _OPEN_NEW, 1); print('strip on open: ok')
else:
    print('strip on open: MISSING')

# a mistake card must restore the right strip
_RS_OLD = """      ERRT = setTimeout(function () {
        $('#errcard').style.display = 'none';
        if (current === 'memo' && !M.pausedKey) $('#memo-strip').style.display = 'flex';
      }, 4200);"""
_RS_NEW = """      ERRT = setTimeout(function () {
        $('#errcard').style.display = 'none';
        if (current === 'memo' && !M.pausedKey) showStrip();
      }, 4200);"""
if _RS_OLD in shell:
    shell = shell.replace(_RS_OLD, _RS_NEW, 1); print('restore strip: ok')
else:
    print('restore strip: MISSING')


# remove the leftover hide button and give مراجعة its own strip
_HIDE_LINE = """'<button class="ctl" id="btn-hide">' + IC.eye + '\u0625\u062e\u0641\u0627\u0621</button>' +\n"""
if _HIDE_LINE in shell:
    shell = shell.replace(_HIDE_LINE, '', 1); print('hide line gone: ok')
else:
    print('hide line gone: MISSING')

_TAIL_OLD = """'<span class="ctl" style="visibility:hidden">' + IC.bulb + '\u0644\u0645\u0651\u062d\u0644\u064a</span>' +\n        '</div>' +\n        '<div class="memo-strip" id="err-strip" style="display:none">' +"""
_TAIL_NEW = """'<span class="ctl" style="visibility:hidden"></span>' +\n        '</div>' +\n        '<div class="memo-strip" id="strip-review" style="display:none">' +\n          '<span class="ctl" style="visibility:hidden"></span>' +\n          '<button class="mic" id="btn-mic-r" aria-label="\u0633\u0645\u0651\u0639">' + IC.mic +\n            '<span class="bars"><i></i><i></i><i></i></span></button>' +\n          '<span class="ctl" style="visibility:hidden"></span>' +\n        '</div>' +\n        '<div class="memo-strip" id="err-strip" style="display:none">' +"""
if _TAIL_OLD in shell:
    shell = shell.replace(_TAIL_OLD, _TAIL_NEW, 1); print('review strip: ok')
else:
    print('review strip: MISSING')


# no hints chip during recitation, and room for the title
_HC_OLD = """'<span class="chip" id="memo-hints">\u062a\u0644\u0645\u064a\u062d\u0627\u062a \u0660</span>' +"""
if _HC_OLD in shell:
    shell = shell.replace(_HC_OLD, "", 1); print('hints chip gone: ok')
else:
    print('hints chip gone: MISSING')

# the title must not truncate now that the chip is gone
_TT_CSS = """#screen-memo .hdr .ttl,#screen-reader .hdr .ttl{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0;flex:1 1 auto;text-align:right;}"""
FIX_CSS = FIX_CSS.replace('</style>', _TT_CSS + '</style>', 1)
print('title css: ok')


# setHints must not depend on a chip that no longer exists
_SH_OLD = """  function setHints() { $('#memo-hints').textContent = '\u062a\u0644\u0645\u064a\u062d\u0627\u062a ' + ar(M.hints); }"""
_SH_NEW = """  function setHints() { var h = $('#memo-hints'); if (h) h.textContent = '\u062a\u0644\u0645\u064a\u062d\u0627\u062a ' + ar(M.hints); }"""
if _SH_OLD in shell:
    shell = shell.replace(_SH_OLD, _SH_NEW, 1); print('setHints guarded: ok')
else:
    print('setHints guarded: MISSING')


# the veil button starts by offering to show, because the page starts hidden
_VB_OLD = """'<button class="ctl" id="btn-veil">' + IC.eye + '\u0625\u062e\u0641\u0627\u0621</button>' +"""
_VB_NEW = """'<button class="ctl" id="btn-veil">' + IC.eye + '\u0634\u0648\u0641</button>' +"""
if _VB_OLD in shell:
    shell = shell.replace(_VB_OLD, _VB_NEW, 1); print('veil label: ok')
else:
    print('veil label: MISSING')


# ================= one counter: ayahs actually completed, live =================
_TA_OLD = """  function todayAyahs() {
    return mem.sessions.filter(function (s) { return s.day === dayKey(); })
      .reduce(function (a, s) { return a + (s.ayahs || 0); }, 0);
  }"""
_TA_NEW = """  /* one source of truth: the set of ayahs completed today */
  function todaySet() {
    var d = dayKey();
    if (!mem.today || mem.today.day !== d) { mem.today = { day: d, ayahs: {} }; }
    return mem.today.ayahs;
  }
  function todayAyahs() { return Object.keys(todaySet()).length; }
  function markAyah(ayahKey) {
    var set = todaySet();
    if (set[ayahKey]) return;
    set[ayahKey] = 1;
    save();
    try { renderWird(); } catch (e) {}
    try { renderHome(); } catch (e) {}
  }"""
if _TA_OLD in shell:
    shell = shell.replace(_TA_OLD, _TA_NEW, 1); print('one counter: ok')
else:
    print('one counter: MISSING')

# an ayah counts when its last word locks
_AL_OLD = """  function buildQueue() {
    var p = pageEl();
    M.queue = p ? $$('.w', p) : [];
    M.queue.forEach(function (el, i) { el.dataset.i = i; });
  }"""
_AL_NEW = """  function buildQueue() {
    var p = pageEl();
    M.queue = p ? $$('.w', p) : [];
    M.queue.forEach(function (el, i) { el.dataset.i = i; });
    /* which word ends each ayah on this page */
    M.ayahLast = {};
    var lastWord = null;
    for (var i = 0; i < M.queue.length; i++) {
      var k = M.queue[i].dataset.key || '';
      if (k.slice(-4) === ':end') {
        if (lastWord) M.ayahLast[lastWord] = k.slice(0, -4);
        lastWord = null;
      } else if (k) lastWord = k;
    }
  }"""
if _AL_OLD in shell:
    shell = shell.replace(_AL_OLD, _AL_NEW, 1); print('ayah-last map: ok')
else:
    print('ayah-last map: MISSING')

_MK_OLD = """    ENG.lastKey = key;
    ENG.recited[key] = 1;
    nameTitle(key);
    if (i + 1 > M.idx) {"""
_MK_NEW = """    ENG.lastKey = key;
    ENG.recited[key] = 1;
    if (M.ayahLast && M.ayahLast[key]) markAyah(M.ayahLast[key]);
    nameTitle(key);
    if (i + 1 > M.idx) {"""
if _MK_OLD in shell:
    shell = shell.replace(_MK_OLD, _MK_NEW, 1); print('mark on lock: ok')
else:
    print('mark on lock: MISSING')


# ================= result list: kinds, real pages, tap to jump =================
_RR_OLD = """    box.innerHTML = M.mistakes.map(function (m) {
      var parts = (m.verse || '').split(':');
      var ayah = parts[1] || '1';
      var sn = +parts[0];
      var name = (NAMES[sn] || SURAH_NAME);
      return '<div class="crow"><div class="w">' + m.text +
        '<small>سورة ' + name + ' ' + ar(ayah) + ' · صفحة ' + ar(mem.page) + '</small></div>' +
        '<span class="ch">' + IC.chev + '</span></div>';
    }).join('');"""
_RR_NEW = """    if (!VP) { try { buildVersePage(); } catch (e) {} }
    box.innerHTML = M.mistakes.map(function (m) {
      var parts = (m.verse || '').split(':');
      var ayah = parts[1] || '1';
      var sn = +parts[0];
      var name = (NAMES[sn] || '');
      var pg = (VP && VP[m.verse]) ? VP[m.verse] : mem.page;
      var _skip = (m.cls === 'skipped_passage');
      var kind = _skip ? '\u0646\u0627\u0642\u0635'
               : m.cls === 'added_word' ? '\u0632\u0627\u064a\u062f'
               : '\u063a\u0644\u0637';
      var head = _skip ? ('\u0627\u0644\u0622\u064a\u0629 ' + ar(ayah)) : m.text;
      var sub = '\u0633\u0648\u0631\u0629 ' + name + ((m.cls === 'skipped_passage') ? '' : (' \u00b7 \u0627\u0644\u0622\u064a\u0629 ' + ar(ayah))) + ' \u00b7 \u0635\u0641\u062d\u0629 ' + ar(pg);
      return '<div class="crow" data-jump="' + (m.key || '') + '"><div class="w">' +
        '<span class="kd">' + kind + '</span> ' + head +
        '<small>\u0633\u0648\u0631\u0629 ' + name + ' ' + ar(ayah) + ' \u00b7 \u0635\u0641\u062d\u0629 ' + ar(pg) + '</small></div>' +
        '<span class="ch">' + IC.chev + '</span></div>';
    }).join('');"""
if _RR_OLD in shell:
    shell = shell.replace(_RR_OLD, _RR_NEW, 1); print('result rows: ok')
else:
    print('result rows: MISSING')

# tapping a row takes him to that word
_JC_OLD = """  /* the surah list: opened from the header, never leaves the screen */"""
_JC_NEW = """  /* a result row takes him to that word */
  document.addEventListener('click', function (e) {
    var row = e.target.closest ? e.target.closest('[data-jump]') : null;
    if (!row) return;
    var key = row.getAttribute('data-jump');
    if (!key) return;
    var parts = key.split(':');
    var vkey = parts[0] + ':' + parts[1];
    if (!VP) { try { buildVersePage(); } catch (err) {} }
    var pg = (VP && VP[vkey]) ? VP[vkey] : mem.page;
    var wasResult = document.querySelector('#screen-result').classList.contains('on');
    show('memo');
    mem.page = pg; save();
    drawPage(pg);
    if (ENG.running) resetPageOnly(); else resetMemo();
    var idx = idxOf(key);
    if (idx >= 0) { M.idx = idx + 1; applyMask(); }
    try { Rattil.highlight(vkey, parts[2]); } catch (err) {}
    var el = M.queue[idx];
    if (el) el.classList.add('err');
    cap('');
  });

  /* the surah list: opened from the header, never leaves the screen */"""
if _JC_OLD in shell:
    shell = shell.replace(_JC_OLD, _JC_NEW, 1); print('row jump: ok')
else:
    print('row jump: MISSING')

# the marker follows him backwards too
_BW_OLD = """      ENG.lastConf = conf;
      ENG.lockSurah = w.surah;
      ENG.lastLockAt = Date.now();
      follow(w, conf);"""
_BW_NEW = """      ENG.lastConf = conf;
      ENG.lockSurah = w.surah;
      ENG.lastLockAt = Date.now();
      var back = idxOf(key2(w));
      if (back >= 0 && back + 1 < M.idx && !ENG.turning) { M.idx = back + 1; applyMask(); }
      follow(w, conf);"""
if _BW_OLD in shell:
    shell = shell.replace(_BW_OLD, _BW_NEW, 1); print('marker backwards: ok')
else:
    print('marker backwards: MISSING')

_KEY2 = """  function key2(w) { return w.surah + ':' + w.ayah + ':' + w.word; }"""
if _KEY2 not in shell:
    shell = shell.replace("  function follow(w, conf) {", _KEY2 + "\n  function follow(w, conf) {", 1)
    print('key2: ok')


# ================= home: the wird moves up into the gap, the mark goes behind =================
_HW_CSS = """
/* home: one column, the wird directly under the doors, the mark behind the space below */
#screen-home .wirdblk{margin-top:0;}
/* the doors take the middle so there is no empty rectangle at all */
#screen-home .modes{flex:0 0 auto;max-height:none;}
#screen-home .mode{min-height:150px;max-height:190px;}
#screen-home .mode .last{font-family:'Almarai',sans-serif;font-size:11px;line-height:16px;color:var(--cream-40);}
#screen-home .wirdblk{background:var(--green-raised);border:1px solid var(--green-line);border-radius:var(--r-lg);
  padding:16px 18px;}
#screen-home .bar{background:rgba(246,242,230,.16);}
#screen-home .bar i{background:var(--cream);}
#screen-home .wirdblk{margin-top:0;}
#screen-home .scroll{justify-content:flex-start;gap:20px;padding-top:4px;}
#screen-home .wm{display:none!important;}
#screen-home .mode{justify-content:center;align-items:center;text-align:center;gap:10px;}
#screen-home .mode .ic{height:30px;}
#screen-home .mode .ic svg{width:30px;height:30px;}
#screen-home .mode .nm{font-size:18px;line-height:26px;}
#screen-home .mode .cap{font-size:13px;line-height:20px;}
/* the mark stays background texture, bled off the edge, never under a control */
#screen-home .wm{width:70%!important;top:52%!important;right:-44%!important;opacity:.05!important;}
"""
FIX_CSS = FIX_CSS.replace('</style>', _HW_CSS + '</style>', 1)
print('home css: ok')


# a manual turn wins for a few seconds: detection must not yank the page back
_HF_OLD = """    if (pg && pg !== mem.page) { turnTo(pg, key); return; }"""
_HF_NEW = """    if (pg && pg !== mem.page) {
      if (ENG.holdFollow && Date.now() < ENG.holdFollow) return;   /* he turned it himself just now */
      turnTo(pg, key); return;
    }"""
if _HF_OLD in shell:
    shell = shell.replace(_HF_OLD, _HF_NEW, 1); print('hold follow: ok')
else:
    print('hold follow: MISSING')

_HS_OLD = """    TURN.leaf = leaf; TURN.box = box; TURN.w = box.clientWidth || 1; TURN.active = true; TURN.angle = 0;"""
_HS_NEW = """    TURN.leaf = leaf; TURN.box = box; TURN.w = box.clientWidth || 1; TURN.active = true; TURN.angle = 0;
    ENG.holdFollow = Date.now() + 8000;"""
if _HS_OLD in shell:
    shell = shell.replace(_HS_OLD, _HS_NEW, 1); print('hold on manual turn: ok')
else:
    print('hold on manual turn: MISSING')


# an ayah counts when he moves past it, so counting survives a manual turn
_AK_OLD = """      ENG.lastConf = conf;
      ENG.lockSurah = w.surah;
      ENG.lastLockAt = Date.now();"""
_AK_NEW = """      ENG.lastConf = conf;
      ENG.lockSurah = w.surah;
      ENG.lastLockAt = Date.now();
      var ak = w.surah + ':' + w.ayah;
      if (ENG.lastAyah && ENG.lastAyah !== ak) markAyah(ENG.lastAyah);
      ENG.lastAyah = ak;"""
if _AK_OLD in shell:
    shell = shell.replace(_AK_OLD, _AK_NEW, 1); print('ayah past: ok')
else:
    print('ayah past: MISSING')


# ================= review round: header, doors, wird bar, result reference, no stall setting =================
# 1. no chevrons on the reciting screen
_PG_M_OLD = """'<span class="pgctl"><button class="ctl" data-pg="-1" aria-label="\u0627\u0644\u0635\u0641\u062d\u0629 \u0627\u0644\u0644\u064a \u0642\u0628\u0644">\u2039</button>' +
          '<button class="ctl" data-pg="1" aria-label="\u0627\u0644\u0635\u0641\u062d\u0629 \u0627\u0644\u0644\u064a \u0628\u0639\u062f">\u203a</button></span>' +"""
if _PG_M_OLD in shell:
    shell = shell.replace(_PG_M_OLD, '', 1); print('memo chevrons gone: ok')
else:
    print('memo chevrons gone: MISSING')

# 2. the reciting header fits: surah and page, nothing else
_MT_OLD = """'<div class="ttl" id="memo-title">\u0633\u0648\u0631\u0629 \u0627\u0644\u0625\u062e\u0644\u0627\u0635 \u00b7 \u0635\u0641\u062d\u0629 \u0666\u0660\u0664</div>' +"""
_MT_NEW = """'<div class="ttl" id="memo-title">\u0633\u0648\u0631\u0629 \u0627\u0644\u0625\u062e\u0644\u0627\u0635 \u00b7 \u0666\u0660\u0664</div>' +"""
if _MT_OLD in shell:
    shell = shell.replace(_MT_OLD, _MT_NEW, 1); print('memo title short: ok')
else:
    print('memo title short: MISSING')

# 5. an unambiguous reference in the result row
_REF_OLD = """'<small>\u0633\u0648\u0631\u0629 ' + name + ' ' + ar(ayah) + ' \u00b7 \u0635\u0641\u062d\u0629 ' + ar(pg) + '</small>'"""
_REF_NEW = """'<small>\u0633\u0648\u0631\u0629 ' + name + (_skip ? '' : (' \u00b7 \u0627\u0644\u0622\u064a\u0629 ' + ar(ayah))) + ' \u00b7 \u0635\u0641\u062d\u0629 ' + ar(pg) + '</small>'"""
if _REF_OLD in shell:
    shell = shell.replace(_REF_OLD, _REF_NEW, 1); print('result ref: ok')
else:
    print('result ref: MISSING')

# 6. the stall setting goes: hints are gone, so a switch for them is a dead control
_STALL_ROW = """'<div class="srow"><span class="k">\u0646\u0628\u0651\u0647\u0646\u064a \u0644\u0648 \u0648\u0642\u0641\u062a</span>' +
             '<button class="ctl" data-toggle="stall" id="tg-stall">\u0645\u0642\u0641\u0648\u0644</button></div>' +"""
if _STALL_ROW in shell:
    shell = shell.replace(_STALL_ROW, '', 1); print('stall row gone: ok')
else:
    print('stall row gone: MISSING')


# result reference: name, then ayah, then page, with separators
_REF_OLD = """'<small>\u0633\u0648\u0631\u0629 ' + name + ' ' + ar(ayah) + ' \u00b7 \u0635\u0641\u062d\u0629 ' + ar(pg) + '</small>'"""
_REF_NEW = """'<small>\u0633\u0648\u0631\u0629 ' + name + ' \u00b7 \u0627\u0644\u0622\u064a\u0629 ' + ar(ayah) + ' \u00b7 \u0635\u0641\u062d\u0629 ' + ar(pg) + '</small>'"""
if _REF_OLD in shell:
    shell = shell.replace(_REF_OLD, _REF_NEW, 1); print('result ref: ok')
else:
    print('result ref: MISSING')


# result reference: name, then ayah, then page, with separators
_REF_OLD = "'<small>سورة ' + name + ' ' + ar(ayah) + ' · صفحة ' + ar(pg) + '</small>'"
_REF_NEW = "'<small>سورة ' + name + ' · الآية ' + ar(ayah) + ' · صفحة ' + ar(pg) + '</small>'"
if _REF_OLD in shell:
    shell = shell.replace(_REF_OLD, _REF_NEW, 1); print('result ref: ok')
else:
    print('result ref: MISSING')


_REF_OLD = "'<small>سورة ' + name + ' ' + ar(ayah) + ' · صفحة ' + ar(pg) + '"
_REF_NEW = "'<small>سورة ' + name + ' · الآية ' + ar(ayah) + ' · صفحة ' + ar(pg) + '"
if _REF_OLD in shell:
    shell = shell.replace(_REF_OLD, _REF_NEW, 1); print('result ref: ok')
else:
    print('result ref: MISSING')


# --- the review door gets its own glyph (it shared IC.review with the wird tab) ---
_IC_OLD = "IC = {"
_IC_NEW = ("IC = { doorRev: '<svg viewBox=\"0 0 24 24\" width=\"30\" height=\"30\" fill=\"none\" stroke=\"currentColor\" "
           "stroke-width=\"1.6\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M6.2 3.4h7.6L18.8 8v12.6H6.2z\"/>"
           "<path d=\"M13.6 3.4V8h4.8\"/><path d=\"M9.2 12.6h6\"/><path d=\"M9.2 16h4.2\"/></svg>',")
if _IC_OLD in shell:
    shell = shell.replace(_IC_OLD, _IC_NEW, 1); print('doorRev icon: ok')
else:
    print('doorRev icon: MISSING')



# --- the result sheet hugs its content instead of always taking 80% of the screen ---
_SH_CSS = "#screen-result .sheet{top:auto!important;max-height:82%!important;}\n"
if '#screen-result .sheet{top:auto' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _SH_CSS + '</style>', 1); print('result sheet hugs: ok')
else:
    print('result sheet hugs: already')


# --- a word he never got to is not a mistake: drop flags past the last word he recited ---
_FN_OLD = """    var totalAyahs = Object.keys(verses).length;
    M.summary = { words: revealed, ayahs: totalAyahs, mistakes: M.mistakes.length, hints: M.hints };"""
_FN_NEW = """    var totalAyahs = Object.keys(verses).length;
    if (ENG.lastKey && M.mistakes.length) {
      var _lastIdx = idxOf(ENG.lastKey);
      if (_lastIdx >= 0) {
        M.mistakes = M.mistakes.filter(function (m) {
          var mi = idxOf(m.key);
          return mi < 0 || mi <= _lastIdx;
        });
      }
    }
    M.summary = { words: revealed, ayahs: totalAyahs, mistakes: M.mistakes.length, hints: M.hints };"""
if _FN_OLD in shell:
    shell = shell.replace(_FN_OLD, _FN_NEW, 1); print('stop is not a mistake: ok')
else:
    print('stop is not a mistake: MISSING')


# --- the caption under the page goes, the masked page reads as lines, home fills its height, the wird bar says its own number ---
_CSS2 = """
#mask-note{display:none!important;}
.pagemask .w:not(.end):not(.rev):not(.err){color:transparent!important;background:rgba(20,17,12,.06);border-radius:3px;box-shadow:0 0 0 1px rgba(20,17,12,.025);}
#screen-home .scroll{justify-content:flex-start;gap:16px;}
#screen-home .mode{min-height:200px;max-height:220px;}
#screen-home .wirdblk{position:relative;}
#home-pct{position:absolute;left:26px;bottom:16px;font-family:'Almarai',sans-serif;font-size:12px;color:var(--cream-40);}
"""
if '#home-pct' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _CSS2 + '</style>', 1); print('mask + home css: ok')
else:
    print('mask + home css: already')

_PB_OLD = """'<div class="bar"><i id="home-bar" style="width:0%"></i></div>' +"""
_PB_NEW = """'<div class="bar"><i id="home-bar" style="width:0%"></i></div>' +
            '<span id="home-pct"></span>' +"""
if _PB_OLD in shell:
    shell = shell.replace(_PB_OLD, _PB_NEW, 1); print('pct element: ok')
else:
    print('pct element: MISSING')

_PJ_OLD = """    $('#home-bar').style.width = pct + '%';"""
_PJ_NEW = """    $('#home-bar').style.width = pct + '%';
    var pctEl = $('#home-pct'); if (pctEl) pctEl.textContent = ar(Math.round(pct)) + '٪';"""
if _PJ_OLD in shell:
    shell = shell.replace(_PJ_OLD, _PJ_NEW, 1); print('pct text: ok')
else:
    print('pct text: MISSING')


# --- home column fills the screen: bigger hero, fixed doors and wird, slack spread as even gaps ---
_CSS3 = """
#screen-home .scroll{justify-content:space-between;gap:0;padding-top:2px;}
#screen-home .cont{flex:0 0 auto;}
#screen-home .cont{padding:18px 18px;gap:18px;}
#thumb{width:96px!important;height:150px!important;flex:0 0 96px!important;}
#screen-home .cont .t1{font-size:clamp(16px,4.4vw,21px);line-height:30px;white-space:nowrap;}
#screen-home .cont .lbl{font-size:12px;letter-spacing:.02em;}
#screen-home .modes{margin:0;}
#screen-home .wirdblk{margin:0;}
.pagemask .w:not(.end):not(.rev):not(.err){background:rgba(20,17,12,.085);border-radius:2px;}
"""
if 'home column fills' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _CSS3 + '</style>', 1); print('home column css: ok')
else:
    print('home column css: already')

_TH_OLD = """    host.style.transform = 'scale(' + (56 / 820) + ')';"""
_TH_NEW = """    host.style.transform = 'scale(' + ((host.clientWidth || 96) / 820) + ')';"""
if _TH_OLD in shell:
    shell = shell.replace(_TH_OLD, _TH_NEW, 1); print('thumb scale: ok')
else:
    print('thumb scale: MISSING')


# --- first load: a real, honest download panel with bytes, a once-only line, and a retry ---
_DL_CSS = """
#dlbox{position:absolute;left:16px;right:16px;bottom:150px;background:var(--green-raised);
  border:1px solid var(--green-line);border-radius:18px;padding:16px 16px 14px;display:none;z-index:6;}
#dlbox.on{display:block;}
#dlbox .dlt{font-family:'Amiri',serif;font-size:17px;line-height:24px;color:var(--cream);margin-bottom:10px;}
#dlbox .dlbar{height:6px;border-radius:3px;background:rgba(246,242,230,.16);overflow:hidden;}
#dlbox .dlbar i{display:block;height:100%;width:0;background:var(--cream);transition:width .2s linear;}
#dlbox .dlsub{margin-top:9px;font-family:'Almarai',sans-serif;font-size:11px;line-height:17px;color:var(--cream-40);}
#dlbox #dlretry{margin-top:10px;}
#screen-result .caught:has(.empty){flex:0 0 auto;}
"""
if '#dlbox' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _DL_CSS + '</style>', 1); print('dl panel css: ok')
else:
    print('dl panel css: already')

_DL_OLD = """  function getTilawa() {
    if (ENG.tilawa) return Promise.resolve(ENG.tilawa);
    if (!ENG.tilawaPending) {
      ENG.tilawaPending = TilawaWeb.createTilawa({
        telemetry: false, tier: 'auto', wordVerifier: false,
        onProgress: function (p) { cap('بنزّل المحرك ' + Math.round((p.fraction || 0) * 100) + '٪'); }
      }).then(function (t) { ENG.tilawa = t; ENG.tilawaPending = null; return t; },
              function (e) { ENG.tilawaPending = null; throw e; });
    }
    return ENG.tilawaPending;
  }"""
_DL_NEW = """  var DL = { box: null, fill: null, sub: null, btn: null };
  function dlPanel() {
    if (DL.box) return DL.box;
    var scr = document.getElementById('screen-memo'); if (!scr) return null;
    var layer = scr.querySelector('.layer') || scr;
    var b = document.createElement('div');
    b.id = 'dlbox';
    b.innerHTML = '<div class="dlt">بنزّل محرك التسميع</div>' +
      '<div class="dlbar"><i id="dlfill"></i></div>' +
      '<div class="dlsub" id="dlsub">مرة واحدة بس، وبيفضل محفوظ على جهازك بعد كده</div>' +
      '<button class="btn sec" id="dlretry" style="display:none">جرّب تاني</button>';
    layer.appendChild(b);
    DL.box = b; DL.fill = b.querySelector('#dlfill');
    DL.sub = b.querySelector('#dlsub'); DL.btn = b.querySelector('#dlretry');
    DL.btn.addEventListener('click', function () {
      DL.btn.style.display = 'none';
      if (DL.sub) DL.sub.textContent = 'بنحاول تاني…';
      ENG.tilawa = null; ENG.tilawaPending = null;
      getTilawa().then(function () { dlHide(); }, function () { dlFail(); });
    });
    return b;
  }
  function dlShow() { var b = dlPanel(); if (b) b.classList.add('on'); }
  function dlHide() { if (DL.box) DL.box.classList.remove('on'); }
  function dlFail() {
    dlShow();
    if (DL.fill) DL.fill.style.width = '0%';
    if (DL.sub) DL.sub.textContent = 'المحرك مش نزل. اتأكد من النت وجرّب تاني.';
    if (DL.btn) DL.btn.style.display = '';
  }
  function dlTick(p) {
    dlShow();
    var mb = function (n) { var v = (n / 1048576).toFixed(1).split('.'); return ar(v[0]) + '٫' + ar(v[1]); };
    DL.loaded = Math.max(DL.loaded || 0, p.loaded || 0);
    DL.total = Math.max(DL.total || 0, p.total || 0);
    var pct = DL.total ? Math.round(Math.min(1, DL.loaded / DL.total) * 100) : 0;
    if (DL.fill) DL.fill.style.width = pct + '%';
    if (DL.sub) {
      DL.sub.textContent = (DL.total ? (mb(DL.loaded) + ' من ' + mb(DL.total) + ' ميجا · ') : '') +
        ar(pct) + '٪ · مرة واحدة بس، وبيفضل محفوظ على جهازك';
    }
  }
  function getTilawa() {
    if (ENG.tilawa) return Promise.resolve(ENG.tilawa);
    if (!ENG.tilawaPending) {
      ENG.tilawaPending = TilawaWeb.createTilawa({
        telemetry: false, tier: 'auto', wordVerifier: false,
        onProgress: function (p) { dlTick(p); }
      }).then(function (t) { ENG.tilawa = t; ENG.tilawaPending = null; dlHide(); return t; },
              function (e) { ENG.tilawaPending = null; dlFail(); throw e; });
    }
    return ENG.tilawaPending;
  }"""
if _DL_OLD in shell:
    shell = shell.replace(_DL_OLD, _DL_NEW, 1); print('dl panel: ok')
else:
    print('dl panel: MISSING')

# the review button only when there is something to review
_RV_OLD = """    if (!M.mistakes.length) {
      box.innerHTML = '<div class="empty">مفيش كلمة اتقفشت غلط.</div>';
      return;
    }"""
_RV_NEW = """    var rbtn = $('#btn-review'); if (rbtn) rbtn.style.display = M.mistakes.length ? '' : 'none';
    if (!M.mistakes.length) {
      box.innerHTML = '<div class="empty">مفيش كلمة اتقفشت غلط.</div>';
      return;
    }"""
if _RV_OLD in shell:
    shell = shell.replace(_RV_OLD, _RV_NEW, 1); print('review button: ok')
else:
    print('review button: MISSING')

# cap the home gap; the hero takes the rest
_HG_CSS = """
#screen-home .scroll{justify-content:flex-start;gap:26px;padding-top:4px;}
#screen-home .cont{padding:30px 18px;flex:0 0 auto;}
#thumb{width:112px!important;height:176px!important;flex:0 0 112px!important;}
"""
if 'cap the home gap' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _HG_CSS + '</style>', 1); print('home gap cap: ok')
else:
    print('home gap cap: already')


# --- prefetch the engine in the background, guarded, after first paint ---
_PF_OLD = """  function dlShow() { var b = dlPanel(); if (b) b.classList.add('on'); }
  function dlHide() { if (DL.box) DL.box.classList.remove('on'); }
  function dlFail() {
    dlShow();
    if (DL.fill) DL.fill.style.width = '0%';
    if (DL.sub) DL.sub.textContent = 'المحرك مش نزل. اتأكد من النت وجرّب تاني.';
    if (DL.btn) DL.btn.style.display = '';
  }"""
_PF_NEW = """  function dlShow() { if (!DL.userWaiting) return; var b = dlPanel(); if (b) b.classList.add('on'); }
  function dlHide() { if (DL.box) DL.box.classList.remove('on'); }
  function dlFail() {
    DL.failed = true;
    if (!DL.userWaiting) return;
    var b = dlPanel(); if (b) b.classList.add('on');
    if (DL.fill) DL.fill.style.width = '0%';
    if (DL.sub) DL.sub.textContent = 'المحرك مش نزل. اتأكد من النت وجرّب تاني.';
    if (DL.btn) DL.btn.style.display = '';
  }
  function dlAsk() {
    DL.userWaiting = true;
    if (DL.failed) dlFail();
  }
  function maybePrefetch() {
    try {
      var c = (navigator.connection || navigator.mozConnection || {});
      if (c.saveData) return;
      var et = c.effectiveType || '';
      if (et === 'slow-2g' || et === '2g') return;
    } catch (e) {}
    if (!window.TilawaWeb || ENG.tilawa || ENG.tilawaPending) return;
    var go = function () { try { getTilawa().then(function () {}, function () {}); } catch (e) {} };
    if (window.requestIdleCallback) requestIdleCallback(go, { timeout: 4000 });
    else setTimeout(go, 1500);
  }
  (function () {
    var start = function () { setTimeout(maybePrefetch, 1500); };
    if (document.readyState === 'complete') start();
    else window.addEventListener('load', start);
  })();"""
if _PF_OLD in shell:
    shell = shell.replace(_PF_OLD, _PF_NEW, 1); print('prefetch: ok')
else:
    print('prefetch: MISSING')

_PU_OLD = """    ENG.loading = true; ENG.route = 'file';"""
_PU_NEW = """    ENG.loading = true; ENG.route = 'file'; dlAsk();"""
if _PU_OLD in shell:
    shell = shell.replace(_PU_OLD, _PU_NEW, 1); print('file route asks: ok')
else:
    print('file route asks: MISSING')

_PM_OLD = """    ENG.loading = true; ENG.route = 'mic';"""
_PM_NEW = """    ENG.loading = true; ENG.route = 'mic'; dlAsk();"""
if _PM_OLD in shell:
    shell = shell.replace(_PM_OLD, _PM_NEW, 1); print('mic asks: ok')
else:
    print('mic asks: MISSING')

_PT_OLD = """      }).then(function (t) { ENG.tilawa = t; ENG.tilawaPending = null; dlHide(); return t; },"""
_PT_NEW = """      }).then(function (t) { ENG.tilawa = t; ENG.tilawaPending = null; DL.failed = false; dlHide(); return t; },"""
if _PT_OLD in shell:
    shell = shell.replace(_PT_OLD, _PT_NEW, 1); print('prefetch success: ok')
else:
    print('prefetch success: MISSING')

# whole megabytes: one convention, no decimal separator to misread
_MB_OLD = """    var mb = function (n) { var v = (n / 1048576).toFixed(1).split('.'); return ar(v[0]) + '٫' + ar(v[1]); };"""
_MB_NEW = """    var mb = function (n) { return ar(Math.round((n || 0) / 1048576)); };"""
if _MB_OLD in shell:
    shell = shell.replace(_MB_OLD, _MB_NEW, 1); print('whole megabytes: ok')
else:
    print('whole megabytes: MISSING')


# --- a page turn always has a direction: never let a missing one write NaN into the page number ---
_FD_OLD = """  function flipPage(d) {
    var np = Math.max(1, Math.min(604, (mem.page || 604) + d));"""
_FD_NEW = """  function flipPage(d) {
    d = (d > 0) ? 1 : -1;
    var np = Math.max(1, Math.min(604, (mem.page || 604) + d));"""
if _FD_OLD in shell:
    shell = shell.replace(_FD_OLD, _FD_NEW, 1); print('flip direction: ok')
else:
    print('flip direction: MISSING')


# --- the header shows the page he turned TO, not the one he left ---
_TC_OLD = """mt.textContent = '\\u0633\\u0648\\u0631\\u0629 ' + nm + ' \\u00b7 \\u0635\\u0641\\u062d\\u0629 ' + ar(TURN.from || np);"""
_TC_NEW = """mt.textContent = '\\u0633\\u0648\\u0631\\u0629 ' + nm + ' \\u00b7 \\u0635\\u0641\\u062d\\u0629 ' + ar(np);"""
if _TC_OLD in shell:
    shell = shell.replace(_TC_OLD, _TC_NEW, 1); print('turn header page: ok')
else:
    print('turn header page: MISSING')


# --- a flag the engine itself changed its mind about is not a flag ---
_FF_OLD = """      if (e.state === 'confirmed' && e.location) {
        ENG.recentWrong.push(e.timeMs || Date.now());
        engineWrong(e.location.surah + ':' + e.location.ayah + ':' + e.location.word, e.errorClass, e.confidence);
        checkRelock(e.timeMs);
      }"""
_FF_NEW = """      var _lk = e.location ? (e.location.surah + ':' + e.location.ayah + ':' + e.location.word) : null;
      if (e.state === 'suspected' && _lk) {
        ENG.firstClass = ENG.firstClass || {};
        if (!ENG.firstClass[_lk]) ENG.firstClass[_lk] = e.errorClass;
      }
      if (e.state === 'confirmed' && e.location) {
        var _first = (ENG.firstClass || {})[_lk];
        if (_first && e.errorClass && _first !== e.errorClass) {
          /* the engine called it one thing and then another: it is unsure, so say nothing */
          ENG.unsure = (ENG.unsure || 0) + 1;
          return;
        }
        ENG.recentWrong.push(e.timeMs || Date.now());
        engineWrong(_lk, e.errorClass, e.confidence);
        checkRelock(e.timeMs);
      }"""
if _FF_OLD in shell:
    shell = shell.replace(_FF_OLD, _FF_NEW, 1); print('flip-flop guard: ok')
else:
    print('flip-flop guard: MISSING')


# ================= his seven: doors full width, reveal works, one strip, visible wait, real mark, watermark back =================

# 1. the two doors were sitting in a three-column grid, so they stopped short on the left
_DOORS_OLD = ".modes{display:grid;grid-template-columns:repeat(3,1fr);gap:var(--g-sm);}"
_DOORS_NEW = ".modes{display:grid;grid-template-columns:repeat(2,1fr);gap:var(--g-sm);width:100%;}"
if _DOORS_OLD in shell:
    shell = shell.replace(_DOORS_OLD, _DOORS_NEW, 1); print('doors full width: ok')
else:
    print('doors full width: MISSING')

# 2. the grey word slots out-specified the peek rule, so شوف could never reveal
_PEEK_CSS = """
.pagemask.peeking .w:not(.end),.pagemask.peeking .w:not(.end):not(.rev):not(.err){
  color:#14110c!important;background:transparent!important;box-shadow:none!important;}
"""
if 'peeking .w:not(.end)' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _PEEK_CSS + '</style>', 1); print('peek reveal: ok')
else:
    print('peek reveal: already')

# 3. one strip at a time, whatever path got us here
_OS_OLD = """  function showStrip() {
    var m = $('#memo-strip'), r = $('#strip-review');
    var review = (MODE === 'review');
    if (m) m.style.display = review ? 'none' : 'flex';
    if (r) r.style.display = review ? 'flex' : 'none';
  }"""
_OS_NEW = """  function onlyStrip(which) {
    var m = $('#memo-strip'), r = $('#strip-review'), e = $('#err-strip');
    var want = which || (MODE === 'review' ? 'r' : 'm');
    if (m) m.style.display = (want === 'm') ? 'flex' : 'none';
    if (r) r.style.display = (want === 'r') ? 'flex' : 'none';
    if (e) e.style.display = (want === 'e') ? 'flex' : 'none';
  }
  function showStrip() { onlyStrip(); }"""
if _OS_OLD in shell:
    shell = shell.replace(_OS_OLD, _OS_NEW, 1); print('one strip: ok')
else:
    print('one strip: MISSING')

_CE_OLD = """  function closeErr() {
    $('#errcard').style.display = 'none';
    $('#memo-strip').style.display = 'flex';
    $('#err-strip').style.display = 'none';"""
_CE_NEW = """  function closeErr() {
    $('#errcard').style.display = 'none';
    onlyStrip();"""
if _CE_OLD in shell:
    shell = shell.replace(_CE_OLD, _CE_NEW, 1); print('closeErr one strip: ok')
else:
    print('closeErr one strip: MISSING')

_EW_OLD = """    if (mem.teacher) {
      /* teacher mode: stop and let him try again. Off by default. */
      $('#memo-strip').style.display = 'none';
      $('#err-strip').style.display = 'flex';"""
_EW_NEW = """    if (mem.teacher) {
      /* teacher mode: stop and let him try again. Off by default. */
      onlyStrip('e');"""
if _EW_OLD in shell:
    shell = shell.replace(_EW_OLD, _EW_NEW, 1); print('teacher strip: ok')
else:
    print('teacher strip: MISSING')

# 4. the wait has to be visible the moment he taps, not when the first byte lands
_DA_OLD = """  function dlAsk() {
    DL.userWaiting = true;
    if (DL.failed) dlFail();
  }"""
_DA_NEW = """  function dlAsk() {
    DL.userWaiting = true;
    if (DL.failed) { dlFail(); return; }
    if (ENG.tilawa) return;
    var b = dlPanel(); if (b) b.classList.add('on');
    if (DL.sub && !DL.total) DL.sub.textContent = 'بنجهّز المحرك…';
    if (DL.btn) DL.btn.style.display = 'none';
  }"""
if _DA_OLD in shell:
    shell = shell.replace(_DA_OLD, _DA_NEW, 1); print('wait is visible: ok')
else:
    print('wait is visible: MISSING')

# 5. the mark lost its bars: the first <defs> lived in the hidden watermark, and every other copy pointed at it
_MS_OLD = """  function markSVG(cls) {
    return '<svg class="' + (cls || '') + '" viewBox="0 0 48 48" fill="currentColor" aria-hidden="true">' +
      '<defs><mask id="mstar">"""
_MS_NEW = """  var _markN = 0;
  function markSVG(cls) {
    _markN++;
    var mid = 'mstar' + _markN;
    return '<svg class="' + (cls || '') + '" viewBox="0 0 48 48" fill="currentColor" aria-hidden="true">' +
      '<defs><mask id="' + mid + '">"""
if _MS_OLD in shell:
    shell = shell.replace(_MS_OLD, _MS_NEW, 1)
    shell = shell.replace("""'<g mask="url(#mstar)">""", """'<g mask="url(#' + mid + ')">""", 1)
    print('mark ids: ok')
else:
    print('mark ids: MISSING')

# 6. the watermark goes back exactly as it was: cream mark at 6%, the inline sizes it had
_WM_OLD = """#screen-home .wm{width:70%!important;top:52%!important;right:-44%!important;opacity:.05!important;}
#screen-home .wm{display:none!important;}"""
_WM_NEW = """#screen-home .wm{display:block!important;}"""
if _WM_OLD in FIX_CSS:
    FIX_CSS = FIX_CSS.replace(_WM_OLD, _WM_NEW, 1); print('watermark back: ok')
else:
    print('watermark back: MISSING')


# overrides that live in the page CSS, not the shell
_FIX2 = """
#screen-home .modes{grid-template-columns:repeat(2,1fr)!important;width:100%!important;}
#screen-home .wm{display:block!important;width:58%!important;top:-7%!important;right:-20%!important;opacity:.06!important;}
#screen-wird .wm{display:block!important;opacity:.06!important;}
"""
if '#screen-home .modes{grid-template-columns:repeat(2,1fr)!important' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _FIX2 + '</style>', 1); print('doors + watermark css: ok')
else:
    print('doors + watermark css: already')


# --- controls that show state must show it: the eye, and the bookmark flag ---
_ST_CSS = """
#btn-bm svg,#btn-bm-m svg{display:none;}
#btn-veil svg{display:block;width:18px;height:18px;flex:0 0 18px;}
.iconbtn.on{color:var(--cream);background:rgba(246,242,230,.10);border-color:rgba(246,242,230,.22);}
"""
if 'iconbtn.on' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _ST_CSS + '</style>', 1); print('state css: ok')
else:
    print('state css: already')

_EY_OLD = """  $('#btn-veil').addEventListener('click', function () {
    var p = pageEl(); if (!p) return;
    var on = p.classList.toggle('peeking');
    var b = $('#btn-veil');
    if (b) b.innerHTML = IC.eye + (on ? 'إخفاء' : 'شوف');
    cap(on ? 'الصفحة ظاهرة' : 'الصفحة مخفية');
  });"""
_EY_NEW = """  function paintVeil() {
    var b = $('#btn-veil'); if (!b) return;
    var p = pageEl();
    var shown = !!(p && p.classList.contains('peeking'));
    var eyeOff = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M2.2 12S5.6 5.6 12 5.6 21.8 12 21.8 12 18.4 18.4 12 18.4 2.2 12 2.2 12z"/><circle cx="12" cy="12" r="2.6"/><path d="M4.4 19.6L19.6 4.4"/></svg>';
    b.innerHTML = (shown ? eyeOff : IC.eye) + (shown ? 'إخفاء' : 'شوف');
    b.setAttribute('aria-pressed', shown ? 'true' : 'false');
    b.classList.toggle('on', shown);
  }
  $('#btn-veil').addEventListener('click', function () {
    var p = pageEl(); if (!p) return;
    var on = p.classList.toggle('peeking');
    paintVeil();
    cap(on ? 'الصفحة ظاهرة' : 'الصفحة مخفية');
  });"""
if _EY_OLD in shell:
    shell = shell.replace(_EY_OLD, _EY_NEW, 1); print('veil state: ok')
else:
    print('veil state: MISSING')

_BM_OLD = """  function updateCap() {"""
_BM_NEW = """  function syncBookmark() {
    var has = (mem.bookmarks || []).some(function (b) { return b.page === mem.page; });
    ['#btn-bm', '#btn-bm-m'].forEach(function (sel) {
      var b = $(sel); if (b) { b.classList.toggle('on', has); b.setAttribute('aria-pressed', has ? 'true' : 'false'); }
    });
  }
  function paintNext() {
    var p = pageEl(); if (!p) return;
    $$('.w.next', p).forEach(function (el) { el.classList.remove('next'); });
    if (MODE !== 'review') return;
    var el = M.queue[M.idx];
    if (el && !el.classList.contains('end')) el.classList.add('next');
  }
  function updateCap() {
    try { syncBookmark(); paintVeil(); paintNext(); } catch (e) {}"""
if _BM_OLD in shell:
    shell = shell.replace(_BM_OLD, _BM_NEW, 1); print('bookmark state: ok')
else:
    print('bookmark state: MISSING')


_EYEOFF = """IC.eyeOff = IC.eyeOff || '<svg viewBox=\\"0 0 24 24\\" width=\\"18\\" height=\\"18\\" fill=\\"none\\" stroke=\\"currentColor\\" stroke-width=\\"1.6\\" stroke-linecap=\\"round\\" stroke-linejoin=\\"round\\"><path d=\\"M2.2 12S5.6 5.6 12 5.6 21.8 12 21.8 12 18.4 18.4 12 18.4 2.2 12 2.2 12z\\"/><circle cx=\\"12\\" cy=\\"12\\" r=\\"2.6\\"/><path d=\\"M4 20L20 4\\"/></svg>';"""
_TG = "  function paintVeil() {"
if "IC.eyeOff" not in shell and _TG in shell:
    shell = shell.replace(_TG, _EYEOFF + "\n" + _TG, 1); print('eyeOff icon: ok')
else:
    print('eyeOff icon: ' + ('already' if 'IC.eyeOff' in shell else 'MISSING'))

# ================= home doors with content, a real wird card, and a jump that lands =================
_DOOR_OLD = "'<span class=\"nm\">تسميع</span><span class=\"cap\">اسمّع من حفظك</span></button>' +"
_DOOR_NEW = "'<span class=\"nm\">تسميع</span><span class=\"cap\">اسمّع من حفظك</span><span class=\"last\" id=\"door-memo\"></span></button>' +"
if _DOOR_OLD in shell:
    shell = shell.replace(_DOOR_OLD, _DOOR_NEW, 1); print('memo door line: ok')
else:
    print('memo door line: MISSING')

_DOOR2_OLD = "'<span class=\"nm\">مراجعة</span><span class=\"cap\">اقرأ والكلام قدامك</span></button>' +"
_DOOR2_NEW = "'<span class=\"nm\">مراجعة</span><span class=\"cap\">اقرأ والكلام قدامك</span><span class=\"last\" id=\"door-review\"></span></button>' +"
if _DOOR2_OLD in shell:
    shell = shell.replace(_DOOR2_OLD, _DOOR2_NEW, 1); print('review door line: ok')
else:
    print('review door line: MISSING')

# per-mode last session, written where the counter is written
_LM_OLD = """      mem.sessions.push({ day: today, ayahs: n, words: words, page: mem.page, at: Date.now(), open: true });"""
_LM_NEW = """      mem.sessions.push({ day: today, ayahs: n, words: words, page: mem.page, at: Date.now(), open: true });
      mem.lastByMode = mem.lastByMode || {};
      mem.lastByMode[MODE === 'review' ? 'review' : 'memo'] = { ayahs: n, at: Date.now() };"""
if _LM_OLD in shell:
    shell = shell.replace(_LM_OLD, _LM_NEW, 1); print('lastByMode: ok')
else:
    print('lastByMode: MISSING')

# the doors say what last time gave him
_RD_FN = """  function renderDoors() {
    var lb = mem.lastByMode || {};
    var memo = $('#door-memo'), rev = $('#door-review');
    if (memo) memo.textContent = lb.memo ? ('آخر مرة: ' + ar(lb.memo.ayahs) + ' آية') : 'لسه ما سمّعتش';
    if (rev) rev.textContent = lb.review ? ('آخر مرة: ' + ar(lb.review.ayahs) + ' آية') : 'لسه ما راجعتش';
  }
"""
if 'function renderDoors' not in shell:
    shell = shell.replace("  function renderWird() {", _RD_FN + "  function renderWird() {", 1)
    shell = shell.replace("    $('#home-left').textContent", "    try { renderDoors(); } catch (e) {}\n    $('#home-left').textContent", 1)
    print('renderDoors: ok')
else:
    print('renderDoors: already')

# a result row jump that actually lands on the word
_JJ_OLD = """    var idx = idxOf(key);
    if (idx >= 0) { M.idx = idx + 1; applyMask(); }
    try { Rattil.highlight(vkey, parts[2]); } catch (err) {}
    var el = M.queue[idx];
    if (el) el.classList.add('err');
    cap('');"""
_JJ_NEW = """    var mist = null;
    (M.mistakes || []).forEach(function (m) { if (m.key === key) mist = m; });
    var mark = function () {
      var idx = idxOf(key);
      if (idx < 0) return false;
      M.idx = Math.max(M.idx, idx + 1);
      if (mist && !M.mistakes.some(function (m) { return m.key === key; })) M.mistakes.push(mist);
      applyMask();
      var el = M.queue[idx];
      if (el) {
        el.classList.remove('rev'); el.classList.add('err');
        try { el.scrollIntoView({ block: 'center' }); } catch (e2) {}
      }
      try { Rattil.highlight(vkey, parts[2]); } catch (err) {}
      return true;
    };
    mark();
    var _jn = 0, _jt = setInterval(function () { mark(); if (++_jn >= 10) clearInterval(_jt); }, 160);
    cap('');"""
if _JJ_OLD in shell:
    shell = shell.replace(_JJ_OLD, _JJ_NEW, 1); print('jump lands: ok')
else:
    print('jump lands: MISSING')


_LM_OLD = "      mem.sessions.push({ day: today, ayahs: n, words: words, page: mem.page, at: Date.now(), open: true });"
_LM_NEW = _LM_OLD + "\n      mem.lastByMode = mem.lastByMode || {};\n      mem.lastByMode[MODE === 'review' ? 'review' : 'memo'] = { ayahs: n, at: Date.now() };"
if _LM_OLD in shell:
    shell = shell.replace(_LM_OLD, _LM_NEW, 1); print('lastByMode: ok')
else:
    print('lastByMode: MISSING')


_LM_OLD = "      else mem.sessions.push({ day: today, ayahs: n, words: words, page: mem.page, at: Date.now(), open: true });"
_LM_NEW = _LM_OLD + "\n      mem.lastByMode = mem.lastByMode || {};\n      mem.lastByMode[MODE === 'review' ? 'review' : 'memo'] = { ayahs: n, at: Date.now() };"
if _LM_OLD in shell:
    shell = shell.replace(_LM_OLD, _LM_NEW, 1); print('lastByMode: ok')
else:
    print('lastByMode: MISSING')

# ================= FINAL BLOCK =================
# ================= the assets, one caption language, the hint, an honest wait =================
import assets_uri as _AU

# --- A. the mark is the asset, not a copy that can drift ---
_mk_start = shell.index("  var _markN = 0;")
_mk_tail = """'<rect x="8" y="8" width="32" height="32" transform="rotate(45 24 24)"/></g></svg>';
  }
"""
_mk_end = shell.index(_mk_tail) + len(_mk_tail)
_MARK_JS = ('  var MARK_URI = "' + _AU.MARK_URI + '";\n'
            '  var LOCKUP_URI = "' + _AU.LOCKUP_URI + '";\n'
            '  var WM_URI = "' + _AU.WM_URI + '";\n'
            '  function markSVG(cls) {\n'
            '    return \'<img class="mk \' + (cls || \'\') + \'" src="\' + MARK_URI + \'" alt="" aria-hidden="true">\';\n'
            '  }\n')
shell = shell[:_mk_start] + _MARK_JS + shell[_mk_end:]
print('mark is the asset: ok')

# --- B. the header carries the lockup itself ---
_BR_OLD = """'<div class="brand"><span style="width:28px;height:28px;display:block;color:var(--cream)">' + markSVG() + '</span>' +
          '<span class="nm">رتّل</span></div>' +"""
_BR_NEW = """'<div class="brand"><img class="lk" src="' + LOCKUP_URI + '" alt="رتّل"></div>' +"""
if _BR_OLD in shell:
    shell = shell.replace(_BR_OLD, _BR_NEW, 1); print('header lockup: ok')
else:
    print('header lockup: MISSING')

# --- C. the watermark is its own asset ---
_WMD_OLD = """'<div class="wm" style="width:58%;top:-7%;right:-20%">' + markSVG() + '</div>' +"""
_WMD_NEW = """'<div class="wm"><img src="' + WM_URI + '" alt="" aria-hidden="true"></div>' +"""
if _WMD_OLD in shell:
    shell = shell.replace(_WMD_OLD, _WMD_NEW, 1); print('home watermark asset: ok')
else:
    print('home watermark asset: MISSING')
_WMD2_OLD = """'<div class="wm" style="width:52%;bottom:-6%;right:-18%">' + markSVG() + '</div>' +"""
_WMD2_NEW = """'<div class="wm wm-wird"><img src="' + WM_URI + '" alt="" aria-hidden="true"></div>' +"""
if _WMD2_OLD in shell:
    shell = shell.replace(_WMD2_OLD, _WMD2_NEW, 1); print('wird watermark asset: ok')
else:
    print('wird watermark asset: MISSING')

_ASSET_CSS = """
.mk{display:block;width:100%;height:100%;object-fit:contain;}
.hdr .brand img.lk{height:34px;width:auto;display:block;}
.wm img{display:block;width:100%;height:auto;}
#screen-home .wm,#screen-wird .wm{opacity:1!important;}
#screen-wird .wm{width:52%!important;top:auto!important;left:auto!important;bottom:-8%!important;right:-20%!important;}
"""
if '.mk{display:block' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _ASSET_CSS + '</style>', 1); print('asset css: ok')

# --- D. one caption language: both states of the mask say what they are ---
_UC_OLD = """    if (M.pausedKey) { cap.textContent = 'وقّفت. عدّي ولا تسمّعها تاني؟'; return; }
    if (!M.queue.length) { cap.textContent = 'مفيش مقطع على الصفحة دي'; return; }
    cap.textContent = done < total ? ('سامعك، كمّل · ' + ar(done) + (done === 1 ? ' كلمة' : ' كلمات'))
                                   : 'خلّصت المقطع';"""
_UC_NEW = """    if (M.pausedKey) { cap.textContent = 'وقّفت. عدّي ولا تسمّعها تاني؟'; return; }
    if (!M.queue.length) { cap.textContent = 'مفيش مقطع على الصفحة دي'; return; }
    var _p = pageEl();
    var _shown = !!(_p && _p.classList.contains('peeking'));
    var _st = (MODE === 'review') ? 'الكلمة اللي بعدها' : (_shown ? 'الصفحة ظاهرة' : 'الصفحة مخفية');
    var _tail = (done >= total) ? 'خلّصت المقطع' : '';
    cap.textContent = _st && _tail ? (_st + ' · ' + _tail) : (_st || _tail);"""
if _UC_OLD in shell:
    shell = shell.replace(_UC_OLD, _UC_NEW, 1); print('caption both states: ok')
else:
    print('caption both states: MISSING')

_EY2_OLD = """    paintVeil();
    cap(on ? 'الصفحة ظاهرة' : 'الصفحة مخفية');"""
_EY2_NEW = """    paintVeil();
    updateCap();"""
if _EY2_OLD in shell:
    shell = shell.replace(_EY2_OLD, _EY2_NEW, 1); print('veil caption via updateCap: ok')
else:
    print('veil caption via updateCap: MISSING')

# --- E. the hint: one word, the next one, revealed and counted, never a verdict ---
_HT_OLD = """          '<span class="ctl" style="visibility:hidden"></span>' +
        '</div>' +
        '<div class="memo-strip" id="strip-review" style="display:none">' +"""
_HT_NEW = """          '<button class="ctl" id="btn-hint">' + IC.bulb + 'لمّحلي</button>' +
        '</div>' +
        '<div class="memo-strip" id="strip-review" style="display:none">' +"""
if _HT_OLD in shell:
    shell = shell.replace(_HT_OLD, _HT_NEW, 1); print('hint button: ok')
else:
    print('hint button: MISSING')

_HB_OLD = """  $('#btn-mic-r').addEventListener('click', function () { toggleRecord(); });"""
_HB_NEW = """  $('#btn-mic-r').addEventListener('click', function () { toggleRecord(); });

  /* a hint shows the next word and says so on the sheet. it never judges, never ends the
     session, never clears a mistake, and does not exist in مراجعة where the page is open. */
  function hintWord() {
    if (MODE === 'review') return;
    if (M.pausedKey) return;
    var el = null;
    for (var i = M.idx; i < M.queue.length; i++) {
      var c = M.queue[i];
      if (c.classList.contains('end')) continue;
      if (c.classList.contains('rev') || c.classList.contains('hint')) continue;
      el = c; break;
    }
    if (!el) return;
    el.classList.add('hint');
    M.hints++;
    setHints();
    try { el.scrollIntoView({ block: 'center' }); } catch (e) {}
  }
  var _hb = $('#btn-hint');
  if (_hb) _hb.addEventListener('click', function () { hintWord(); });"""
if _HB_OLD in shell:
    shell = shell.replace(_HB_OLD, _HB_NEW, 1); print('hint binding: ok')
else:
    print('hint binding: MISSING')

_HINT_CSS = """
.page.pagemask .w.hint{color:#14110c!important;background:rgba(176,214,160,.32)!important;
  border-radius:4px;box-shadow:0 0 0 1px rgba(63,122,74,.35)!important;}
"""
if '.w.hint' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _HINT_CSS + '</style>', 1); print('hint css: ok')

# a hinted word stays revealed when the mask is repainted
_AM_OLD = """      el.classList.toggle('err', isErr);
      el.classList.toggle('rev', i < M.idx && !isErr);"""
_AM_NEW = """      el.classList.toggle('err', isErr);
      el.classList.toggle('rev', i < M.idx && !isErr);
      if (i >= M.idx) el.classList.remove('hint');"""
if _AM_OLD in shell:
    shell = shell.replace(_AM_OLD, _AM_NEW, 1); print('hint survives repaint: ok')
else:
    print('hint survives repaint: MISSING')

# --- F. the mic message is advice he can act on ---
_MS1 = """      cap('المايك مش شغال: افتح الصفحة من لينك https — أو استخدم «مفيش مايك؟ ارفع تسجيل» تحت');"""
_MS1N = """      cap('المايك محتاج الصفحة تتفتح من ملف التشغيل اللي جنب البرنامج، مش بالدبل كليك على الصفحة');"""
if _MS1 in shell:
    shell = shell.replace(_MS1, _MS1N, 1); print('mic message 1: ok')
else:
    print('mic message 1: MISSING')
_MS2 = """      if (why === 'insecure-context') why = 'افتح من لينك https';
      else if (why === 'denied') why = 'رفضت إذن المايك';
      else if (why === 'unavailable' && location.protocol === 'file:') why = 'افتح الصفحة من لينك https، الملف على الجهاز مش بيفتح المايك';
      else if (why === 'unavailable') why = 'مفيش مايك';
      cap('المايك مش شغال: ' + why + ' — استخدم «مفيش مايك؟ ارفع تسجيل» تحت');"""
_MS2N = """      if (why === 'insecure-context' || (why === 'unavailable' && location.protocol === 'file:'))
        why = 'اقفل الصفحة وافتحها من ملف التشغيل اللي جنبها (start-mac أو start-windows)';
      else if (why === 'denied') why = 'إذن المايك مرفوض. افتحه من إعدادات المتصفح للصفحة دي';
      else if (why === 'unavailable') why = 'مفيش مايك موصول';
      cap('المايك مش شغال: ' + why);"""
if _MS2 in shell:
    shell = shell.replace(_MS2, _MS2N, 1); print('mic message 2: ok')
else:
    print('mic message 2: MISSING')

# --- G. the settings note told him the mic does not work. it does now ---
_TX_OLD = "التسميع مش بيتسجل من المايك — الكلمات بتتكشف بالتتابع عشان تشوف الشكل."
_TX_NEW = "التسميع بيتسجل من مايك الجهاز. المحرك بينزل مرة واحدة أول استخدام (حوالي ٢٤ ميجا) وبيتقفل بعدها."
if _TX_OLD in shell:
    shell = shell.replace(_TX_OLD, _TX_NEW, 1); print('settings note: ok')
else:
    print('settings note: MISSING')

# --- H. the frame fills a 430 screen instead of sitting 40px narrow ---
_W430_OLD = "#app{position:fixed;inset:0;margin:0 auto;max-width:390px;background:var(--green);overflow:hidden;z-index:2;}"
_W430_NEW = "#app{position:fixed;inset:0;margin:0 auto;max-width:430px;background:var(--green);overflow:hidden;z-index:2;}"
if _W430_OLD in shell:
    shell = shell.replace(_W430_OLD, _W430_NEW, 1); print('frame 430: ok')
else:
    print('frame 430: MISSING')

# ================= FINAL BLOCK 2 =================
# ================= round two: one caption line that carries the state, a 430 frame =================
# the cap line is the only place the app talks to him, so it carries the mask state and the
# engine's own message on the same line: the state never disappears when a status arrives.
_CAP_OLD = """  function cap(t) { var c = $('#memo-cap'); if (c) c.textContent = t; }"""
_CAP_NEW = """  /* the caption says what is on the screen, not which switch is on: a masked page with
     half its words revealed is neither hidden nor shown, so it says how much is showing. */
  function maskState() {
    var tot = 0, rev = 0, ay = {}, i, el, k;
    for (i = 0; i < M.queue.length; i++) {
      el = M.queue[i];
      if (!el || el.classList.contains('end')) continue;
      tot++;
      if (el.classList.contains('rev')) {
        rev++;
        k = el.dataset.key || '';
        ay[k.slice(0, k.lastIndexOf(':'))] = 1;
      }
    }
    if (!tot || !rev) return 'الصفحة مخفية';
    if (rev >= tot) return 'الصفحة ظاهرة';
    var n = 0; for (k in ay) n++;
    return 'الصفحة مخفية · ' + (n === 1 ? 'آية ظاهرة'
      : n === 2 ? 'آيتان ظاهرتان'
      : (n <= 10 ? (ar(n) + ' آيات ظاهرة') : (ar(n) + ' آية ظاهرة')));
  }
  var _capMsg = '';
  function capText(t) {
    _capMsg = t || '';
    var c = $('#memo-cap'); if (!c) return;
    var p = pageEl();
    var st = !p ? '' : (MODE === 'review' ? 'الكلمة اللي بعدها' : (p.classList.contains('peeking') ? 'الصفحة ظاهرة' : maskState()));
    c.textContent = (st && _capMsg) ? (st + ' · ' + _capMsg) : (st || _capMsg);
  }
  function cap(t) { capText(t); }"""
if _CAP_OLD in shell:
    shell = shell.replace(_CAP_OLD, _CAP_NEW, 1); print('cap carries state: ok')
else:
    print('cap carries state: MISSING')

_UCT_OLD = """    if (M.pausedKey) { cap.textContent = 'عدّي ولا تسمّعها تاني؟'; return; }
    if (!M.queue.length) { cap.textContent = 'مفيش مقطع على الصفحة دي'; return; }
    cap.textContent = '';"""
_UCT_NEW = """    if (M.pausedKey) { capText('عدّي ولا تسمّعها تاني؟'); return; }
    if (!M.queue.length) { capText('مفيش مقطع على الصفحة دي'); return; }
    capText(done >= total ? 'خلّصت المقطع' : '');"""
if _UCT_OLD in shell:
    shell = shell.replace(_UCT_OLD, _UCT_NEW, 1); print('updateCap tail: ok')
else:
    print('updateCap tail: MISSING')

_W430 = """
#app{max-width:430px;}
"""
if '#app{max-width:430px;}' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _W430 + '</style>', 1); print('frame 430 css: ok')

# ================= FINAL BLOCK 3 =================
# ================= round three: the composition =================
# rules of the house: the same gap means the same pause everywhere, every block keeps air on all
# four sides, and no block is shrunk to make room for another.
_COMPOSE = """
/* ---- home: three blocks, one rhythm ---- */
#screen-home .hdr{height:48px;margin-top:20px;}
#screen-home .scroll{justify-content:space-between;gap:0;padding:0 var(--page-margin);}
#screen-home .scroll::before,#screen-home .scroll::after{content:"";display:block;height:0;flex:0 0 auto;}
#screen-home .cont{padding:20px 18px;gap:16px;flex:0 0 auto;
  background-image:url(""" + _AU.WM_SOFT_URI + """);
  background-repeat:no-repeat;background-position:right -22% top -34%;background-size:62% auto;}
#screen-home .wm{display:none!important;}
#screen-home .modes{gap:12px;}
#screen-home .mode{min-height:0;max-height:none;padding:20px 14px;gap:10px;justify-content:center;}
#screen-home .mode .nm{font-size:17px;line-height:24px;}
#screen-home .mode .cap{font-size:12px;line-height:19px;}
#screen-home .mode .last{font-size:11px;line-height:17px;}
#screen-home .wirdblk{padding:18px;gap:12px;}
#screen-home .wirdblk .n{font-size:26px;line-height:34px;}

/* ---- the page gets air around it, and a shadow so it reads as a page, not a panel ---- */
.pagebox{padding:14px 16px 6px;}
.holder{box-shadow:0 10px 26px rgba(0,0,0,.30);}
.memo-cap{padding:12px var(--page-margin) 0;}
.memo-strip{padding:10px var(--page-margin) 6px;min-height:0;}
#btn-file{margin:4px auto 10px!important;}

/* ---- the sheet: rows that hold two lines, counts that breathe ---- */
#screen-result .sheet{top:auto;bottom:0;max-height:86%;gap:20px;justify-content:flex-start;}
#screen-result .caught{flex:0 1 auto;}
#screen-result .cnt{padding:14px 8px;}
#screen-result .crow{height:66px;}
#screen-result .caught{margin-top:12px;}
"""

_FIX_HINT = """
.page .w.next::after{content:'';position:absolute;right:50%;bottom:-.30em;transform:translateX(50%);
  width:.20em;height:.20em;border-radius:50%;background:#0F2F1D;opacity:.85;}
.page.pagemask .w.next::after{background:var(--cream);opacity:.9;}

.page.pagemask .w.hint:not(.end):not(.rev):not(.err){
  color:#14110c!important;background:rgba(176,214,160,.32)!important;
  border-radius:4px;box-shadow:0 0 0 1px rgba(63,122,74,.35)!important;}
"""
FIX_CSS = FIX_CSS.replace('</style>', _COMPOSE + _FIX_HINT + '</style>', 1)
print('composition: ok')

# ================= ROUND FOUR =================
# ================= round four: the review button lands on the word, the sheet names its mode =================
_RVB_OLD = """  $('#btn-review').addEventListener('click', function () {
    show('reader');
    setTimeout(function () {
      var m = M.mistakes[0];
      if (!m) return;
      var i = m.key.lastIndexOf(':');
      var v = m.key.slice(0, i), p = m.key.slice(i + 1);
      try { Rattil.highlight(v, p === 'end' ? undefined : p); } catch (e) {}
    }, 200);
  });"""
_RVB_NEW = """  $('#btn-review').addEventListener('click', function () {
    var m = M.mistakes[0];
    if (!m) { show('reader'); return; }
    var i = m.key.lastIndexOf(':');
    var vkey = m.key.slice(0, i), p = m.key.slice(i + 1);
    if (!VP) { try { buildVersePage(); } catch (e) {} }
    var pg = (VP && VP[vkey]) ? VP[vkey] : mem.page;
    mem.page = pg; save();
    show('reader');
    setTimeout(function () {
      drawPage(pg);
      var el = document.querySelector('#stage .page .w[data-key="' + m.key + '"]');
      if (el) { el.classList.add('err'); try { el.scrollIntoView({ block: 'center' }); } catch (e) {} }
      try { Rattil.highlight(vkey, p === 'end' ? undefined : p); } catch (e) {}
    }, 220);
  });"""
if _RVB_OLD in shell:
    shell = shell.replace(_RVB_OLD, _RVB_NEW, 1); print('review button lands: ok')
else:
    print('review button lands: MISSING')

_T_OLD = """    var s = M.summary || { words: 0, ayahs: 0, mistakes: M.mistakes.length, hints: M.hints };"""
_T_NEW = """    var s = M.summary || { words: 0, ayahs: 0, mistakes: M.mistakes.length, hints: M.hints };
    var _h2 = document.querySelector('#screen-result .sheet h2');
    if (_h2) _h2.textContent = (MODE === 'review') ? '\u0646\u062a\u064a\u062c\u0629 \u0627\u0644\u0645\u0631\u0627\u062c\u0639\u0629' : '\u0646\u062a\u064a\u062c\u0629 \u0627\u0644\u062a\u0633\u0645\u064a\u0639';"""
if _T_OLD in shell:
    shell = shell.replace(_T_OLD, _T_NEW, 1); print('sheet title per mode: ok')
else:
    print('sheet title per mode: MISSING')

# ================= ROUND FIVE: a ناقص row names the ayah, and does not say it twice =================
_SK_OLD = "'<small>سورة ' + name + ' · الآية ' + ar(ayah) + ' · صفحة ' + ar(pg) + '</small></div>'"
_SK_NEW = "'<small>' + sub + '</small></div>'"
if _SK_OLD in shell:
    shell = shell.replace(_SK_OLD, _SK_NEW, 1); print('ayah row subtitle: ok')
else:
    print('ayah row subtitle: MISSING')

# ================= ROUND SIX: the record button shows that it is recording =================
_MIC_CSS = """
/* the record button has to read at arm's length: cream and still when idle,
   dark with a bright ring and moving bars while it is capturing. */
.mic{transition:transform .18s ease,box-shadow .18s ease,background .18s ease,color .18s ease;}
.mic.listening{background:var(--wash)!important;color:var(--green)!important;transform:scale(1.06);
  box-shadow:0 0 0 4px rgba(176,214,160,.55),0 0 0 14px rgba(176,214,160,.12);}
.mic.listening .bars{height:34px;}
.mic.listening .bars i{width:6px;height:30px;background:var(--green);opacity:.9;}
@keyframes micpulse{0%{box-shadow:0 0 0 4px rgba(176,214,160,.60),0 0 0 14px rgba(176,214,160,.16)}
  70%{box-shadow:0 0 0 4px rgba(176,214,160,.40),0 0 0 26px rgba(176,214,160,0)}
  100%{box-shadow:0 0 0 4px rgba(176,214,160,.60),0 0 0 14px rgba(176,214,160,.16)}}
.mic.listening{animation:micpulse 1.8s ease-out infinite;}
"""
if '.mic.listening{background:var(--green)' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _MIC_CSS + '</style>', 1); print('mic state css: ok')

# ================= ROUND SEVEN =================
# ================= ROUND SEVEN: the wird card shows what he got wrong, designed =================
_WL_OLD = """    var list = mem.sessions.filter(function (s) { return s.day === dayKey(); });
    var box = $('#wird-list');
    if (!list.length) {
      box.innerHTML = '<div class="empty">لسه مفيش تسميع النهارده. افتح المصحف وابدأ.</div>';
      return;
    }
    box.innerHTML = list.slice().reverse().map(function (s) {
      var d = new Date(s.at || Date.now());
      var hh = d.getHours(), mm = d.getMinutes();
      var time = ar(((hh + 11) % 12) + 1) + ':' + ar(mm < 10 ? '0' + mm : mm) + (hh < 12 ? ' ص' : ' م');
      return '<div class="sess"><span class="r">سورة ' + SURAH_NAME + ' · ' + ar(s.ayahs) + ' آيات</span>' +
        '<span class="l">صفحة ' + ar(s.page || PAGE) + ' · ' + time + '</span></div>';
    }).join('');
  }"""
_WL_NEW = """    var today = (mem.mistakeLog || []).filter(function (m) { return m.day === dayKey(); });
    var box = $('#wird-list');
    if (!box) return;
    if (!today.length) {
      box.innerHTML = '<div class="mcard mempty">' +
        '<img class="mmark" src="' + MARK_URI + '" alt="" aria-hidden="true">' +
        '<div class="met">مفيش غلط النهارده</div>' +
        '<div class="mes">اللي تغلط فيه بيتسجل هنا وترجعله بعدين.</div></div>';
      return;
    }
    var rows = today.map(function (m) {
      var parts = String(m.verse || '').split(':');
      var sn = +parts[0], ayah = parts[1] || '1';
      var kind = m.cls === 'skipped_passage' ? 'ناقص' : (m.cls === 'added_word' ? 'زايد' : 'غلط');
      return '<div class="mrow" data-jump="' + (m.key || '') + '">' +
        '<div class="mtxt">' +
          '<div class="mline"><span class="mah">الآية ' + ar(ayah) + '</span>' +
            '<span class="kd">' + kind + '</span></div>' +
          '<div class="msub">سورة ' + (NAMES[sn] || '') + ' · صفحة ' + ar(m.page || mem.page) + '</div>' +
        '</div><span class="mch">' + IC.chev + '</span></div>';
    }).join('');
    box.innerHTML = '<div class="mcard">' +
      '<div class="mhead"><span class="mt">اللي غلطت فيه</span>' +
      '<span class="mc">' + ar(today.length) + (today.length === 1 ? ' آية' : ' آيات') + '</span></div>' +
      '<div class="mlist">' + rows + '</div></div>';
  }

  /* every catch lands here, once per ayah per day, so the card can answer "what did I get wrong" */
  function versePageOf(v) {
    if (!VP) { try { buildVersePage(); } catch (e) {} }
    return (VP && VP[v]) ? VP[v] : mem.page;
  }
  function logMistakes() {
    if (!M.mistakes || !M.mistakes.length) return;
    mem.mistakeLog = mem.mistakeLog || [];
    var day = dayKey();
    M.mistakes.forEach(function (m) {
      var v = m.verse || (m.key ? m.key.slice(0, m.key.lastIndexOf(':')) : '');
      if (!v) return;
      var hit = null;
      for (var i = 0; i < mem.mistakeLog.length; i++) {
        if (mem.mistakeLog[i].day === day && mem.mistakeLog[i].verse === v) { hit = mem.mistakeLog[i]; break; }
      }
      if (hit) { hit.n = (hit.n || 1) + 1; hit.cls = m.cls || hit.cls; hit.at = Date.now(); }
      else mem.mistakeLog.unshift({ day: day, verse: v, key: m.key || '', cls: m.cls || '', page: versePageOf(v), at: Date.now(), n: 1 });
    });
    mem.mistakeLog = mem.mistakeLog.slice(0, 80);
    save();
  }"""
if _WL_OLD in shell:
    shell = shell.replace(_WL_OLD, _WL_NEW, 1); print('wird mistakes card: ok')
else:
    print('wird mistakes card: MISSING')

_FIN_OLD = """    M.summary = { words: revealed, ayahs: totalAyahs, mistakes: M.mistakes.length, hints: M.hints };"""
_FIN_NEW = """    M.summary = { words: revealed, ayahs: totalAyahs, mistakes: M.mistakes.length, hints: M.hints };
    try { logMistakes(); } catch (e) {}"""
if _FIN_OLD in shell and 'logMistakes();' not in shell.split(_FIN_OLD)[0][-200:]:
    shell = shell.replace(_FIN_OLD, _FIN_NEW, 1); print('log mistakes on finish: ok')
else:
    print('log mistakes on finish: MISSING')

_MC_CSS = """
#wird-list{margin-top:2px;flex:1 1 auto;min-height:0;display:flex;}
#wird-list>.mcard{flex:1 1 auto;min-height:0;display:flex;flex-direction:column;}
#wird-list>.mcard>.mlist{overflow-y:auto;min-height:0;}
#wird-list>.mcard.mempty{justify-content:center;}
.mcard{background:var(--green-raised);border:1px solid var(--green-line);border-radius:var(--r-lg);padding:4px 16px 4px;}
.mhead{display:flex;align-items:center;justify-content:space-between;padding:14px 2px 12px;}
.mhead .mt{font-family:'Almarai',sans-serif;font-weight:700;font-size:14px;line-height:22px;color:var(--cream);}
.mhead .mc{font-family:'Almarai',sans-serif;font-size:12px;line-height:18px;color:var(--cream-60);}
.mlist .mrow{display:flex;align-items:center;justify-content:space-between;gap:12px;
  padding:13px 2px;border-top:1px solid var(--green-line);cursor:pointer;}
.mrow .mtxt{min-width:0;}
.mrow .mline{display:flex;align-items:center;gap:8px;}
.mrow .mah{font-family:'Amiri',serif;font-weight:700;font-size:19px;line-height:27px;color:var(--cream);}
.mrow .kd{font-family:'Almarai',sans-serif;font-size:11px;line-height:18px;font-weight:700;
  color:var(--cream-60);background:var(--cream-08);border-radius:8px;padding:1px 8px;}
.mrow .msub{font-family:'Almarai',sans-serif;font-size:12px;line-height:18px;color:var(--cream-60);margin-top:3px;}
.mrow .mch{color:var(--cream-40);flex:0 0 auto;display:flex;align-items:center;}
.mcard.mempty{padding:26px 18px 28px;text-align:center;}
.mempty .mmark{width:26px;height:26px;display:block;margin:0 auto 10px;opacity:.5;}
.mempty .met{font-family:'Amiri',serif;font-weight:700;font-size:19px;line-height:28px;color:var(--cream);}
.mempty .mes{font-family:'Almarai',sans-serif;font-size:12px;line-height:19px;color:var(--cream-60);margin-top:4px;}
"""
if '.mcard{' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _MC_CSS + '</style>', 1); print('mistakes card css: ok')



# ================= ROUND EIGHT: a skip is named, and a lock that slips re-acquires =================
_R8 = []

# 1. engineWrong: one card for every catch, and a skipped passage is named by its ayah
_R8_OLD = r"""    var verse = key.slice(0, key.lastIndexOf(':'));
    M.mistakes.push({ key: key, text: wordText(el), verse: verse, cls: cls, conf: conf });
    try { Rattil.clear(); } catch (e) {}
    el.classList.add('err');
    $('#errword').textContent = wordText(el);
    var note = document.querySelector('#errcard .a');
    if (note) note.textContent = cls === 'skipped_passage' ? '\u0646\u0627\u0642\u0635' : '\u0627\u0644\u0643\u0644\u0645\u0629 \u062f\u064a \u063a\u0644\u0637';
    beep(); buzz();
    $('#errcard').style.display = 'flex';
    if (mem.teacher) {
      /* teacher mode: stop and let him try again. Off by default. */
      onlyStrip('e');
      M.pausedKey = key;
    } else {
      $('#memo-strip').style.display = 'none';
      $('#err-strip').style.display = 'none';
      if (ERRT) clearTimeout(ERRT);
      ERRT = setTimeout(function () {
        $('#errcard').style.display = 'none';
        if (current === 'memo' && !M.pausedKey) showStrip();
      }, 4200);
    }
    cap(cls === 'skipped_passage' ? '\u0646\u0627\u0642\u0635: ' + wordText(el) : '\u0627\u0644\u0635\u062d: ' + wordText(el));
    D.title = 'wrong ' + key;
  }"""
_R8_NEW = r"""    var verse = key.slice(0, key.lastIndexOf(':'));
    var ayahs = null;
    if (cls === 'skipped_passage') { var j = jumpFor(key); if (j) ayahs = j.ayahs; }
    M.mistakes.push({ key: key, text: wordText(el), verse: verse, cls: cls, conf: conf,
                      ayahTo: (ayahs && ayahs.length) ? ayahs[ayahs.length - 1] : verse });
    showErrCard(cls, el, ayahs, key);
  }

  /* ---- a jump: the words between two locked positions were passed over, not recited ---- */
  ENG.lastIdx = -1; ENG.lastIdxConf = 0; ENG.jumps = [];
  function noteJump(i, conf) {
    var p = ENG.lastIdx, pc = ENG.lastIdxConf;
    ENG.lastIdx = i; ENG.lastIdxConf = conf || 0;
    if (p < 0 || i <= p + 1) return;
    var keys = [], ay = [], k, kk, v;
    for (k = p + 1; k < i; k++) {
      kk = M.queue[k] && M.queue[k].dataset.key;
      if (!kk) continue;
      if (kk.slice(-4) === ':end') continue;   /* the ayah's end mark is not a word */
      if (M.queue[k] && M.queue[k].classList.contains('end')) continue;
      keys.push(kk);
      v = kk.split(':')[0] + ':' + kk.split(':')[1];
      if (ay.indexOf(v) < 0) ay.push(v);
    }
    if (!keys.length) return;
    var rec = { keys: keys, ayahs: ay, at: Date.now(), weak: (pc < 0.6 || (conf || 0) < 0.6) };
    ENG.jumps.push(rec);
    if (ENG.jumps.length > 24) ENG.jumps.shift();
    if (rec.weak) return;   /* one side unsure: the engine may still confirm it, and then it is named */
    gapWrong(keys[0], ay);
  }
  function jumpFor(key) {
    for (var i = ENG.jumps.length - 1; i >= 0; i--) if (ENG.jumps[i].keys.indexOf(key) >= 0) return ENG.jumps[i];
    return null;
  }
  function ayahRangeText(verse, verseTo) {
    var a = +(String(verse || '').split(':')[1] || 1);
    var b = verseTo ? +(String(verseTo).split(':')[1] || a) : a;
    return b > a ? ('\u0627\u0644\u0622\u064a\u0627\u062a ' + ar(a) + '\u2013' + ar(b)) : ('\u0627\u0644\u0622\u064a\u0629 ' + ar(a));
  }
  function ayahLabelOf(ayahs) {
    if (!ayahs || !ayahs.length) return '';
    return ayahRangeText(ayahs[0], ayahs[ayahs.length - 1]);
  }
  /* a gap the app saw itself, with both locks firm */
  function gapWrong(key, ayahs) {
    var i = idxOf(key);
    if (i < 0) { ENG.unresolved.push(key + '?gap'); return; }
    var el = M.queue[i];
    if (!el || el.classList.contains('err')) return;
    var verse = key.slice(0, key.lastIndexOf(':'));
    M.mistakes.push({ key: key, text: wordText(el), verse: verse, cls: 'skipped_passage', conf: 0,
                      ayahTo: (ayahs && ayahs.length) ? ayahs[ayahs.length - 1] : verse });
    var _lbl = ayahLabelOf(ayahs || [verse]);
    showErrCard('skipped_passage', el, ayahs, key);
    /* the reveal that follows this jump rewrites the caption; the message goes back on top of it */
    setTimeout(function () { if (MODE !== 'review') cap('\u0646\u0627\u0642\u0635 ' + _lbl); }, 0);
  }
  function showErrCard(cls, el, ayahs, key) {
    var skip = cls === 'skipped_passage';
    var label = skip ? ayahLabelOf(ayahs || [el.dataset.key]) : '';
    try { Rattil.clear(); } catch (e) {}
    el.classList.add('err');
    var b = document.querySelector('#errcard .b');
    if (b) b.innerHTML = skip ? ('<span>' + label + '</span>')
                              : ('<span>\u0627\u0644\u0635\u062d: </span><span id="errword"></span>');
    if (!skip) { var w = $('#errword'); if (w) w.textContent = wordText(el); }
    var note = document.querySelector('#errcard .a');
    if (note) note.textContent = skip ? '\u0646\u0627\u0642\u0635' : '\u0627\u0644\u0643\u0644\u0645\u0629 \u062f\u064a \u063a\u0644\u0637';
    beep(); buzz();
    $('#errcard').style.display = 'flex';
    if (mem.teacher) {
      /* teacher mode: stop and let him try again. Off by default. */
      onlyStrip('e');
      M.pausedKey = key;
    } else {
      $('#memo-strip').style.display = 'none';
      $('#err-strip').style.display = 'none';
      if (ERRT) clearTimeout(ERRT);
      ERRT = setTimeout(function () {
        $('#errcard').style.display = 'none';
        if (current === 'memo' && !M.pausedKey) showStrip();
      }, 4200);
    }
    cap(skip ? ('\u0646\u0627\u0642\u0635 ' + label) : ('\u0627\u0644\u0635\u062d: ' + wordText(el)));
    D.title = 'wrong ' + key;
  }

  /* a lock that stays unsure word after word has slipped: re-acquire it, twice at most per take */
  ENG.lowRun = 0; ENG.lowFrom = 0; ENG.lastRelockAt = 0;
  function noteConf(conf) {
    if ((conf || 0) >= 0.45) { ENG.lowRun = 0; return; }
    if (!ENG.lowRun) ENG.lowFrom = Date.now();
    ENG.lowRun++;
    if (ENG.lowRun < 6) return;
    if (Date.now() - ENG.lowFrom < 2500) return;
    if (!ENG.running || ENG.relocations >= 2) return;
    if (ENG.lastRelockAt && Date.now() - ENG.lastRelockAt < 20000) return;
    ENG.lowRun = 0; ENG.relocations++; ENG.lastRelockAt = Date.now(); ENG.guard = null;
    restartSession();
  }"""
if _R8_OLD in shell:
    shell = shell.replace(_R8_OLD, _R8_NEW, 1); print('r8 card + jump + reanchor: ok')
else:
    print('r8 card + jump + reanchor: MISSING')

# 2. follow(): measure the jump before the word is accepted
_R8_F_OLD = r"""    var i = idxOf(key);
    if (i < 0) { ENG.unresolved.push(key); return; }
    ENG.lastKey = key;
    ENG.recited[key] = 1;
    if (M.ayahLast && M.ayahLast[key]) markAyah(M.ayahLast[key]);"""
_R8_F_NEW = r"""    var i = idxOf(key);
    if (i < 0) { ENG.unresolved.push(key); return; }
    noteJump(i, conf);
    ENG.lastKey = key;
    ENG.recited[key] = 1;
    if (M.ayahLast && M.ayahLast[key]) markAyah(M.ayahLast[key]);"""
if _R8_F_OLD in shell:
    shell = shell.replace(_R8_F_OLD, _R8_F_NEW, 1); print('r8 follow jump: ok')
else:
    print('r8 follow jump: MISSING')

# 3. a page turn is not a gap
_R8_T_OLD = r"""  function turnToNow(pg, key, fwd) {
    mem.page = pg; save();
    drawPage(pg);"""
_R8_T_NEW = r"""  function turnToNow(pg, key, fwd) {
    mem.page = pg; save();
    ENG.lastIdx = -1; ENG.lastIdxConf = 0; ENG.jumps = [];
    drawPage(pg);"""
if _R8_T_OLD in shell:
    shell = shell.replace(_R8_T_OLD, _R8_T_NEW, 1); print('r8 page turn reset: ok')
else:
    print('r8 page turn reset: MISSING')

# 4. the event loop: count the confidence, and an unsure state ends the jump baseline
_R8_E_OLD = r"""      follow(w, conf);
    }
      return;
    }
    if (e.type === 'checker') {"""
_R8_E_NEW = r"""      noteConf(conf);
      follow(w, conf);
    }
      return;
    }
    if (e.type === 'position') { ENG.lastIdx = -1; ENG.lastIdxConf = 0; }
    if (e.type === 'checker') {"""
if _R8_E_OLD in shell:
    shell = shell.replace(_R8_E_OLD, _R8_E_NEW, 1); print('r8 event loop: ok')
else:
    print('r8 event loop: MISSING')

# 5. the sheet row and the wird row name the ayah, or the range of ayahs
_R8_S_OLD = r"""      var head = _skip ? ('الآية ' + ar(ayah)) : m.text;"""
_R8_S_NEW = r"""      var head = _skip ? ayahRangeText(m.verse, m.ayahTo) : m.text;"""
if _R8_S_OLD in shell:
    shell = shell.replace(_R8_S_OLD, _R8_S_NEW, 1); print('r8 sheet row: ok')
else:
    print('r8 sheet row: MISSING')

_R8_W_OLD = r"""'<div class="mline"><span class="mah">الآية ' + ar(ayah) + '</span>'"""
_R8_W_NEW = r"""'<div class="mline"><span class="mah">' + ayahRangeText(m.verse, m.ayahTo) + '</span>'"""
if _R8_W_OLD in shell:
    shell = shell.replace(_R8_W_OLD, _R8_W_NEW, 1); print('r8 wird row: ok')
else:
    print('r8 wird row: MISSING')

_R8_DBG_OLD = """  /* a lock that stays unsure word after word has slipped: re-acquire it, twice at most per take */"""
_R8_DBG_NEW = """  window.__r8 = { gapWrong: gapWrong, showErrCard: showErrCard, ayahRangeText: ayahRangeText,
    probe: function (k) { var i = idxOf(k); var el = M.queue[i];
      return { i: i, q: M.queue.length, cls: el ? el.className : null, mk: el ? el.dataset.key : null, mist: M.mistakes.length }; } };
  /* a lock that stays unsure word after word has slipped: re-acquire it, twice at most per take */"""
if _R8_DBG_OLD in shell:
    shell = shell.replace(_R8_DBG_OLD, _R8_DBG_NEW, 1); print('r8 debug hook: ok')
else:
    print('r8 debug hook: MISSING')


# ================= ROUND NINE: he hears it while he is still on the ayah =================
# the engine suspects at 0.87 and confirms nine seconds later, when the next word locks.
# acting only on confirmed means the one moment he needs the signal is the moment it is quiet.
_R9_OLD = """    M.mistakes.push({ key: key, text: wordText(el), verse: verse, cls: cls, conf: conf,
                      ayahTo: (ayahs && ayahs.length) ? ayahs[ayahs.length - 1] : verse });
    showErrCard(cls, el, ayahs, key);"""
_R9_NEW = """    var _have = null;
    for (var _q = 0; _q < M.mistakes.length; _q++) if (M.mistakes[_q].key === key) { _have = M.mistakes[_q]; break; }
    if (_have) {
      /* already on screen from its suspicion: confirm it in place, one mark, one sound */
      _have.cls = cls; _have.conf = conf; _have.provisional = false;
      _have.ayahTo = (ayahs && ayahs.length) ? ayahs[ayahs.length - 1] : verse;
      return;
    }
    M.mistakes.push({ key: key, text: wordText(el), verse: verse, cls: cls, conf: conf,
                      provisional: !!provisional,
                      ayahTo: (ayahs && ayahs.length) ? ayahs[ayahs.length - 1] : verse });
    showErrCard(cls, el, ayahs, key);
  }

  /* a suspicion he has to hear now, and that has to leave nothing behind if it is dropped */
  function retractNow(key) {
    for (var i = M.mistakes.length - 1; i >= 0; i--) {
      var m = M.mistakes[i];
      if (m.key !== key || !m.provisional) continue;
      M.mistakes.splice(i, 1);
      var j = idxOf(key);
      if (j >= 0 && M.queue[j]) M.queue[j].classList.remove('err');
      if (ERRT) { clearTimeout(ERRT); ERRT = null; }
      var card = $('#errcard');
      if (card && card.style.display !== 'none') {
        card.style.display = 'none';
        if (M.pausedKey === key) M.pausedKey = null;
        if (current === 'memo' && !M.pausedKey) { showStrip(); }
        if (!ENG.running && current === 'memo') startListening();
      }
      if (D.title && D.title.indexOf('wrong ' + key) === 0) D.title = 'retracted ' + key;
    }
  }

  /* short, soft, and nothing like a voice: two falling sine notes, one shape per kind of mistake */
  ENG.lastCueAt = 0;
  function cue(kind) {
    if (!mem.sound) return;
    var now = Date.now();
    if (now - ENG.lastCueAt < 1200) return;
    ENG.lastCueAt = now;
    try {
      var C = window.AudioContext || window.webkitAudioContext;
      ENG.ac = ENG.ac || new C();
      var c = ENG.ac;
      if (c.state === 'suspended') { try { c.resume(); } catch (e) {} }
      var t0 = c.currentTime + 0.02;
      var notes = kind === 'skipped_passage'
        ? [{ f: 392, d: 0.16, g: 0.040, at: 0 }, { f: 294, d: 0.24, g: 0.034, at: 0.16 }]
        : [{ f: 587, d: 0.10, g: 0.032, at: 0 }, { f: 440, d: 0.14, g: 0.028, at: 0.10 }];
      notes.forEach(function (n) {
        var o = c.createOscillator(), g = c.createGain();
        o.type = 'sine'; o.frequency.value = n.f;
        g.gain.setValueAtTime(0.0001, t0 + n.at);
        g.gain.exponentialRampToValueAtTime(n.g, t0 + n.at + 0.012);
        g.gain.exponentialRampToValueAtTime(0.0001, t0 + n.at + n.d);
        o.connect(g); g.connect(c.destination);
        o.start(t0 + n.at); o.stop(t0 + n.at + n.d + 0.03);
      });
    } catch (e) {}
  }"""
if _R9_OLD in shell:
    shell = shell.replace(_R9_OLD, _R9_NEW, 1); print('r9 provisional + retract + cue: ok')
else:
    print('r9 provisional + retract + cue: MISSING')

# the card and the sound fire on the suspicion, not on the confirmation
_R9_CUE_OLD = """    beep(); buzz();"""
_R9_CUE_NEW = """    cue(cls); buzz();"""
if _R9_CUE_OLD in shell:
    shell = shell.replace(_R9_CUE_OLD, _R9_NEW_CUE if False else _R9_CUE_NEW, 1); print('r9 card cue: ok')
else:
    print('r9 card cue: MISSING')

# engineWrong learns about provisional marks
_R9_SIG_OLD = """  function engineWrong(key, cls, conf) {"""
_R9_SIG_NEW = """  function engineWrong(key, cls, conf, provisional) {"""
if _R9_SIG_OLD in shell:
    shell = shell.replace(_R9_SIG_OLD, _R9_SIG_NEW, 1); print('r9 engineWrong signature: ok')
else:
    print('r9 engineWrong signature: MISSING')

# the checker branch: raise on suspicion, retract on resolved/uncertain, confirm in place
_R9_CHK_OLD = """      if (e.state === 'suspected' && _lk) {
        ENG.firstClass = ENG.firstClass || {};
        if (!ENG.firstClass[_lk]) ENG.firstClass[_lk] = e.errorClass;
      }
      if (e.state === 'confirmed' && e.location) {
        var _first = (ENG.firstClass || {})[_lk];
        if (_first && e.errorClass && _first !== e.errorClass) {
          /* the engine called it one thing and then another: it is unsure, so say nothing */
          ENG.unsure = (ENG.unsure || 0) + 1;
          return;
        }
        ENG.recentWrong.push(e.timeMs || Date.now());
        engineWrong(_lk, e.errorClass, e.confidence);
        checkRelock(e.timeMs);
      }"""
_R9_CHK_NEW = """      if (e.state === 'suspected' && _lk) {
        ENG.firstClass = ENG.firstClass || {};
        if (!ENG.firstClass[_lk]) ENG.firstClass[_lk] = e.errorClass;
        /* he is still on the ayah: this is the moment, not nine seconds from now */
        if ((e.confidence || 0) >= 0.75) { ENG.suspects = (ENG.suspects || 0) + 1; engineWrong(_lk, e.errorClass, e.confidence, true); }
      }
      if ((e.state === 'resolved' || e.state === 'uncertain') && _lk) retractNow(_lk);
      if (e.state === 'confirmed' && e.location) {
        var _first = (ENG.firstClass || {})[_lk];
        if (_first && e.errorClass && _first !== e.errorClass) {
          /* the engine called it one thing and then another: it is unsure, so say nothing */
          ENG.unsure = (ENG.unsure || 0) + 1;
          retractNow(_lk);
          return;
        }
        ENG.recentWrong.push(e.timeMs || Date.now());
        engineWrong(_lk, e.errorClass, e.confidence, false);
        checkRelock(e.timeMs);
      }"""
if _R9_CHK_OLD in shell:
    shell = shell.replace(_R9_CHK_OLD, _R9_CHK_NEW, 1); print('r9 checker branch: ok')
else:
    print('r9 checker branch: MISSING')

# he asked for a sound: on unless he turns it off
_R9_SND_OLD = """mem.sound = false;"""
_R9_SND_NEW = """mem.sound = true;"""
if _R9_SND_OLD in shell:
    shell = shell.replace(_R9_SND_OLD, _R9_SND_NEW, 1); print('r9 sound on by default: ok')
else:
    print('r9 sound on by default: MISSING')


# r9 brace fix: cue ends, and the old closing brace of engineWrong must go
_R9_BR_OLD = """    } catch (e) {}
  }
  }

  /* ---- a jump:"""
_R9_BR_NEW = """    } catch (e) {}
  }

  /* ---- a jump:"""
if _R9_BR_OLD in shell:
    shell = shell.replace(_R9_BR_OLD, _R9_BR_NEW, 1); print('r9 braces: ok')
else:
    print('r9 braces: MISSING')


# ================= ROUND NINE b: two marks at once, one card, and a retraction that only takes its own =================
_R9B_OLD = """  function showErrCard(cls, el, ayahs, key) {
    var skip = cls === 'skipped_passage';"""
_R9B_NEW = """  function cardRank(cls) { return cls === 'skipped_passage' ? 2 : 1; }
  function showErrCard(cls, el, ayahs, key, quiet) {
    var skip = cls === 'skipped_passage';
    var shown = ENG.cardKey && $('#errcard').style.display !== 'none';
    var hold = shown && ENG.cardRank >= cardRank(cls);   /* a missing ayah is not pushed off by a word */
    ENG.cardKey = hold ? ENG.cardKey : key;
    ENG.cardRank = hold ? ENG.cardRank : cardRank(cls);"""
assert s.count(_R9B_OLD) if False else True
if _R9B_OLD in shell:
    shell = shell.replace(_R9B_OLD, _R9B_NEW, 1); print('r9b card priority: ok')
else:
    print('r9b card priority: MISSING')

# the card and the cue only fire when this mark owns the card
_R9B_CUE_OLD = """    cue(cls); buzz();"""
_R9B_CUE_NEW = """    if (!hold) { if (!quiet) cue(cls); buzz(); }"""
if _R9B_CUE_OLD in shell:
    shell = shell.replace(_R9B_CUE_OLD, _R9B_CUE_NEW, 1); print('r9b cue gate: ok')
else:
    print('r9b cue gate: MISSING')

# and the card body, the caption and the timer belong to the owner too
_R9B_BODY_OLD = """    var b = document.querySelector('#errcard .b');"""
_R9B_BODY_NEW = """    if (hold) return;
    var b = document.querySelector('#errcard .b');"""
if _R9B_BODY_OLD in shell:
    shell = shell.replace(_R9B_BODY_OLD, _R9B_BODY_NEW, 1); print('r9b card body gate: ok')
else:
    print('r9b card body gate: MISSING')

# retraction: take only its own card, and put the other live mark back if it had one
_R9B_RET_OLD = """      if (ERRT) { clearTimeout(ERRT); ERRT = null; }
      var card = $('#errcard');
      if (card && card.style.display !== 'none') {
        card.style.display = 'none';
        if (M.pausedKey === key) M.pausedKey = null;
        if (current === 'memo' && !M.pausedKey) { showStrip(); }
        if (!ENG.running && current === 'memo') startListening();
      }"""
_R9B_RET_NEW = """      var card = $('#errcard');
      if (ENG.cardKey === key) {
        if (ERRT) { clearTimeout(ERRT); ERRT = null; }
        ENG.cardKey = null; ENG.cardRank = 0;
        if (card) card.style.display = 'none';
        if (M.pausedKey === key) M.pausedKey = null;
        if (current === 'memo' && !M.pausedKey) { showStrip(); }
        if (!ENG.running && current === 'memo') startListening();
        cap('');
        /* another mark is still live: it takes the card back, without a second sound */
        var nxt = null;
        for (var z = 0; z < M.mistakes.length; z++) {
          var c2 = M.mistakes[z];
          if (!nxt || cardRank(c2.cls) > cardRank(nxt.cls)) nxt = c2;
        }
        if (nxt) {
          var e2 = M.queue[idxOf(nxt.key)];
          if (e2) showErrCard(nxt.cls, e2, nxt.cls === 'skipped_passage' ? [nxt.verse, nxt.ayahTo] : null, nxt.key, true);
        }
      }"""
if _R9B_RET_OLD in shell:
    shell = shell.replace(_R9B_RET_OLD, _R9B_RET_NEW, 1); print('r9b retraction ownership: ok')
else:
    print('r9b retraction ownership: MISSING')


# ================= ROUND TEN: تسميع holds him to the page he is on =================
_R10_HELP = """  /* the page on screen, as a declared passage. Only when one surah owns the page:
     a page carrying three short surahs would be pinned to the wrong one. */
  function pagePassage() {
    if (MODE !== 'memo' || !M.queue || !M.queue.length) return null;
    var best = null, cnt = {}, total = 0, i, p, o;
    for (i = 0; i < M.queue.length; i++) {
      var k = M.queue[i].dataset.key || '';
      p = k.split(':');
      if (p.length < 3 || p[2] === 'end') continue;
      var sn = +p[0], ay = +p[1];
      if (!sn || !ay) continue;
      total++;
      o = cnt[sn] || (cnt[sn] = { sn: sn, n: 0, a: ay, b: ay });
      o.n++; if (ay < o.a) o.a = ay; if (ay > o.b) o.b = ay;
    }
    for (var s in cnt) if (!best || cnt[s].n > best.n) best = cnt[s];
    if (!best || best.n < total * 0.8) return null;
    return { surah: best.sn, fromAyah: best.a, toAyah: best.b };
  }
  function startTake(t) {
    /* he may start anywhere on the page, so the engine finds where he starts and follows.
       declaring the whole page up front is what flagged a correct word as wrong when the
       recitation began mid-page; the page's passage is still used for the labels. */
    return t.startFreeRecitation(levelPolicy());
  }

"""
_R10_A = """      var s = t.startFreeRecitation(levelPolicy());"""
_R10_B = """      var s = startTake(t);"""
if _R10_A in shell:
    shell = shell.replace(_R10_A, _R10_B, 1); print('r10 mic route: ok')
else:
    print('r10 mic route: MISSING')

_R10_TOP_OLD = """  function startListening() {"""
_R10_TOP_NEW = _R10_HELP + """  function startListening() {"""
if _R10_TOP_OLD in shell:
    shell = shell.replace(_R10_TOP_OLD, _R10_TOP_NEW, 1); print('r10 helpers top level: ok')
else:
    print('r10 helpers top level: MISSING')

_R10_C = """      var s = r.t.startFreeRecitation(levelPolicy());"""
_R10_D = """      var s = startTake(r.t);"""
if _R10_C in shell:
    shell = shell.replace(_R10_C, _R10_D, 1); print('r10 file route: ok')
else:
    print('r10 file route: MISSING')

_R10_E = """      var s2 = t.startFreeRecitation(levelPolicy());"""
_R10_F = """      var s2 = startTake(t);"""
if _R10_E in shell:
    shell = shell.replace(_R10_E, _R10_F, 1); print('r10 restart route: ok')
else:
    print('r10 restart route: MISSING')

# a page turn inside تسميع moves the declared passage with him
_R10_T_OLD = """    ENG.turns = (ENG.turns || 0) + 1;
    var p2 = document.querySelector('#stage .page');"""
_R10_T_NEW = """    ENG.turns = (ENG.turns || 0) + 1;
    /* the passage was the old page: take the new one with him */
    if (ENG.running && MODE === 'memo') { try { restartSession(); } catch (e) {} }
    var p2 = document.querySelector('#stage .page');"""
if _R10_T_OLD in shell:
    shell = shell.replace(_R10_T_OLD, _R10_T_NEW, 1); print('r10 page turn passage: ok')
else:
    print('r10 page turn passage: MISSING')


# ================= ROUND ELEVEN: fit the rows after the font is really there =================
_R11_OLD = """  function drawPage(n, host) {"""
_R11_NEW = """  /* the line is fitted by measuring its text, so the measuring has to happen after the
     embedded font is applied and after any change of the box it is fitted into. */
  function refitNow() {
    try {
      if (!pageEl()) return;
      var n = mem.page;
      drawPage(n);
      buildQueue(); applyMask(); updateCap();
      if (M.idx > 0) { try { var q = M.queue[Math.min(M.idx, M.queue.length) - 1]; if (q && q.dataset.key) { var p = q.dataset.key.split(':'); Rattil.highlight(p[0] + ':' + p[1], p[2]); } } catch (e) {} }
    } catch (e) {}
  }
  var _rt = null;
  function refitSoon(ms) { if (_rt) clearTimeout(_rt); _rt = setTimeout(refitNow, ms || 60); }
  if (document.fonts && document.fonts.ready) { document.fonts.ready.then(function () { refitSoon(80); }); }
  window.addEventListener('resize', function () { refitSoon(240); });
  window.addEventListener('orientationchange', function () { refitSoon(340); });

  function drawPage(n, host) {"""
if _R11_OLD in shell:
    shell = shell.replace(_R11_OLD, _R11_NEW, 1); print('r11 refit: ok')
else:
    print('r11 refit: MISSING')


# ================= ROUND TWELVE: the band is the row's measure, and the doubts get their own quiet list =================
# 1. a fully hidden row paints one band across its own measure instead of per-word patches
_R12_CSS = """
/* a row with nothing revealed is one band the width of the line, so a hidden row and a
   revealed row occupy the same measure. A partly revealed row keeps per-word patches. */
.page.pagemask .row.ayah.allhidden>.inner>.w:not(.end){background:transparent!important;box-shadow:none!important;}
.page.pagemask .row.ayah.allhidden{position:relative;}
.page.pagemask .row.ayah.allhidden::before{content:'';position:absolute;left:0;right:0;top:.30em;bottom:.34em;
  background:rgba(20,17,12,.06);border-radius:4px;pointer-events:none;}
"""
if '.row.ayah.allhidden' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _R12_CSS + '</style>', 1); print('r12 band css: ok')

_R12_MASK_OLD = """    M.queue.forEach(function (el, i) {
      var isErr = M.mistakes.some(function (m) { return m.key === el.dataset.key; });
      el.classList.toggle('err', isErr);
      el.classList.toggle('rev', i < M.idx && !isErr);
      if (i >= M.idx) el.classList.remove('hint');
    });"""
_R12_MASK_NEW = """    var _rows = {};
    M.queue.forEach(function (el, i) {
      var isErr = M.mistakes.some(function (m) { return m.key === el.dataset.key; });
      el.classList.toggle('err', isErr);
      el.classList.toggle('rev', i < M.idx && !isErr);
      if (i >= M.idx) el.classList.remove('hint');
      var row = el.parentNode && el.parentNode.parentNode;
      if (!row || !row.classList || !row.classList.contains('row')) return;
      if (!_rows[row.dataset.line]) _rows[row.dataset.line] = { row: row, hidden: 0, shown: 0 };
      var r = _rows[row.dataset.line];
      if (el.classList.contains('end')) return;
      if (el.classList.contains('rev') || el.classList.contains('err')) r.shown++; else r.hidden++;
    });
    for (var _l in _rows) {
      var _r = _rows[_l];
      _r.row.classList.toggle('allhidden', _r.hidden > 0 && _r.shown === 0);
    }"""
if _R12_MASK_OLD in shell:
    shell = shell.replace(_R12_MASK_OLD, _R12_MASK_NEW, 1); print('r12 band rows: ok')
else:
    print('r12 band rows: MISSING')

# 2. doubts: raised and dropped, or raised under the alarm floor. He sees them only in the result.
_R12_D_OLD = """      if (e.state === 'suspected' && _lk) {
        ENG.firstClass = ENG.firstClass || {};
        if (!ENG.firstClass[_lk]) ENG.firstClass[_lk] = e.errorClass;"""
_R12_D_NEW = """      if (e.state === 'suspected' && _lk) {
        ENG.firstClass = ENG.firstClass || {};
        if (!ENG.firstClass[_lk]) ENG.firstClass[_lk] = e.errorClass;
        if ((e.confidence || 0) >= 0.60) noteDoubt(_lk, e.errorClass, e.confidence);"""
if _R12_D_OLD in shell:
    shell = shell.replace(_R12_D_OLD, _R12_D_NEW, 1); print('r12 note doubt: ok')
else:
    print('r12 note doubt: MISSING')

_R12_D2_OLD = """        ENG.recentWrong.push(e.timeMs || Date.now());
        engineWrong(_lk, e.errorClass, e.confidence, false);"""
_R12_D2_NEW = """        ENG.recentWrong.push(e.timeMs || Date.now());
        clearDoubt(_lk);
        engineWrong(_lk, e.errorClass, e.confidence, false);"""
if _R12_D2_OLD in shell:
    shell = shell.replace(_R12_D2_OLD, _R12_D2_NEW, 1); print('r12 clear doubt on confirm: ok')
else:
    print('r12 clear doubt on confirm: MISSING')

_R12_D3_OLD = """  function cardRank(cls) { return cls === 'skipped_passage' ? 2 : 1; }"""
_R12_D3_NEW = """  /* what the engine heard and could not stand behind: no sound, no card, no mark.
     it is not a mistake and it is never counted as one; it waits in the result. */
  M.doubts = M.doubts || [];
  function noteDoubt(key, cls, conf) {
    var i = idxOf(key);
    var el = i >= 0 ? M.queue[i] : null;
    for (var q = 0; q < M.doubts.length; q++) {
      if (M.doubts[q].key === key) { if ((conf || 0) > M.doubts[q].conf) M.doubts[q].conf = conf; return; }
    }
    M.doubts.push({ key: key, cls: cls, conf: conf || 0,
                    verse: key.slice(0, key.lastIndexOf(':')),
                    text: el ? wordText(el) : '' });
  }
  function clearDoubt(key) {
    for (var q = M.doubts.length - 1; q >= 0; q--) if (M.doubts[q].key === key) M.doubts.splice(q, 1);
  }
  function cardRank(cls) { return cls === 'skipped_passage' ? 2 : 1; }"""
if _R12_D3_OLD in shell:
    shell = shell.replace(_R12_D3_OLD, _R12_D3_NEW, 1); print('r12 doubt store: ok')
else:
    print('r12 doubt store: MISSING')


# ================= ROUND TWELVE b: the doubt list on the result sheet =================
_R12B_CSS = """
.dwrap{margin-top:14px;padding-top:12px;border-top:1px solid rgba(244,238,220,.10);}
.dwrap .dh{font-family:'Almarai',sans-serif;font-size:12px;line-height:18px;font-weight:700;color:var(--cream-60);}
.dwrap .drow{display:flex;align-items:baseline;gap:8px;padding:5px 0;}
.dwrap .dw{font-family:'Amiri',serif;font-size:17px;line-height:26px;color:var(--cream-60);}
.dwrap .dm{font-family:'Almarai',sans-serif;font-size:11px;line-height:18px;color:var(--cream-40);}
.dwrap .dn{font-family:'Almarai',sans-serif;font-size:11px;line-height:18px;color:var(--cream-40);margin-top:6px;}
"""
if '.dwrap{' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _R12B_CSS + '</style>', 1); print('r12b doubt css: ok')

_R12B_HELP_OLD = """  function cardRank(cls) { return cls === 'skipped_passage' ? 2 : 1; }"""
_R12B_HELP_NEW = """  function doubtRows() {
    var out = [];
    (M.doubts || []).forEach(function (d) {
      for (var i = 0; i < M.mistakes.length; i++) if (M.mistakes[i].key === d.key) return;
      out.push(d);
    });
    return out;
  }
  /* never a verdict: these are words the engine heard and could not stand behind */
  function doubtBlock(list) {
    if (!list || !list.length) return '';
    if (!VP) { try { buildVersePage(); } catch (e) {} }
    var rows = list.map(function (d) {
      var p = (d.verse || '').split(':');
      var sn = +p[0], ayah = p[1] || '1';
      return '<div class="drow" data-jump="' + d.key + '">' +
        '<span class="dw">' + (d.text || '') + '</span>' +
        '<span class="dm">' + (NAMES[sn] ? ('سورة ' + NAMES[sn] + ' · ') : '') + 'الآية ' + ar(ayah) + '</span></div>';
    }).join('');
    return '<div class="dwrap"><div class="dh">كلمات شكّ فيها</div>' + rows +
      '<div class="dn">سمعها المحرك ولم يتأكد منها، وليست محسوبة عليك.</div></div>';
  }
  function cardRank(cls) { return cls === 'skipped_passage' ? 2 : 1; }"""
if _R12B_HELP_OLD in shell:
    shell = shell.replace(_R12B_HELP_OLD, _R12B_HELP_NEW, 1); print('r12b doubt helpers: ok')
else:
    print('r12b doubt helpers: MISSING')

_R12B_EMPTY_OLD = """      box.innerHTML = '<div class="empty">مفيش كلمة اتقفشت غلط.</div>';
      return;"""
_R12B_EMPTY_NEW = """      box.innerHTML = '<div class="empty">مفيش كلمة اتقفشت غلط.</div>' + doubtBlock(doubtRows());
      return;"""
if _R12B_EMPTY_OLD in shell:
    shell = shell.replace(_R12B_EMPTY_OLD, _R12B_EMPTY_NEW, 1); print('r12b empty sheet: ok')
else:
    print('r12b empty sheet: MISSING')

_R12B_ROWS_OLD = """        '<span class="ch">' + IC.chev + '</span></div>';
    }).join('');"""
_R12B_ROWS_NEW = """        '<span class="ch">' + IC.chev + '</span></div>';
    }).join('') + doubtBlock(doubtRows());"""
if _R12B_ROWS_OLD in shell:
    shell = shell.replace(_R12B_ROWS_OLD, _R12B_ROWS_NEW, 1); print('r12b sheet rows: ok')
else:
    print('r12b sheet rows: MISSING')

# a new take starts with no doubts
_R12B_CLR_OLD = """    M.idx = 0; M.hints = 0; M.mistakes = []; M.pausedKey = null; M.summary = null;
    closeErr(); setHints();"""
_R12B_CLR_NEW = """    M.idx = 0; M.hints = 0; M.mistakes = []; M.doubts = []; M.pausedKey = null; M.summary = null;
    closeErr(); setHints();"""
if _R12B_CLR_OLD in shell:
    shell = shell.replace(_R12B_CLR_OLD, _R12B_CLR_NEW, 1); print('r12b reset doubts: ok')
else:
    print('r12b reset doubts: MISSING')


# ================= ROUND THIRTEEN: the mark keeps clear of the ornament =================
_R13_CSS = """
/* the ayah number is part of the line, not part of the word: it paints above the error
   mark, and the mark stops short of the ornament's edge so the two never collide. */
.page .w.end{position:relative;z-index:3;}
.page .w.err::before{left:-2px;right:-2px;}
"""
if '.page .w.end{position:relative;z-index:3;}' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _R13_CSS + '</style>', 1); print('r13 ornament css: ok')


# ================= ROUND FOURTEEN: مسح clears today, and the settings controls look like controls =================
_R14_OLD = """  $('#btn-reset').addEventListener('click', function () {
    mem.sessions = mem.sessions.filter(function (s) { return s.day !== dayKey(); });
    save(); renderSettings();
  });"""
_R14_NEW = """  /* today means all three of today's stores: the takes, the ayah set behind the home count,
     and the mistake log behind the wird card. Nothing older, and no settings. */
  $('#btn-reset').addEventListener('click', function () {
    var d = dayKey();
    mem.sessions = (mem.sessions || []).filter(function (s) { return s.day !== d; });
    mem.mistakeLog = (mem.mistakeLog || []).filter(function (m) { return m.day !== d; });
    if (mem.today && mem.today.day === d) mem.today = { day: d, ayahs: {} };
    mem.lastByMode = {};
    save();
    try { renderSettings(); renderHome(); renderWird(); } catch (e) {}
    var btn = $('#btn-reset');
    if (btn) {
      btn.textContent = 'اتمسح';
      setTimeout(function () { btn.textContent = 'مسح'; }, 1400);
    }
  });"""
if _R14_OLD in shell:
    shell = shell.replace(_R14_OLD, _R14_NEW, 1); print('r14 reset clears today: ok')
else:
    print('r14 reset clears today: MISSING')

_R14_CSS = """
/* every control on the settings screen is the same pill: the reset button was inheriting a
   narrow box and its own inline padding, so the word touched the edge. */
#btn-reset{flex:0 0 auto;min-width:84px;height:48px;padding:0 20px;border-radius:24px;
  font-family:'Almarai',sans-serif;font-size:15px;line-height:18px;color:var(--cream);
  background:var(--cream-08);border:1px solid var(--cream-20);}
#screen-settings .scroll{padding-bottom:28px;}
"""
if '#btn-reset{flex:0 0 auto;min-width:84px' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _R14_CSS + '</style>', 1); print('r14 reset pill: ok')


# ================= ROUND FIFTEEN: installable on a phone =================
_R15_HEAD_OLD = """<title>\u0631\u062a\u0651\u0644</title>"""
_R15_HEAD_NEW = """<title>\u0631\u062a\u0651\u0644</title>
<link rel="manifest" href="./manifest.json">
<meta name="theme-color" content="#0F2F1D">
<link rel="apple-touch-icon" href="./icon-192.png">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">"""
if _R15_HEAD_OLD in proto:
    proto = proto.replace(_R15_HEAD_OLD, _R15_HEAD_NEW, 1); print('r15 manifest link: ok')
else:
    print('r15 manifest link: MISSING')

_R15_REG = """<script>
/* the shell is precached and the engine's models are kept after the first load;
   registration is skipped on file:// where there is no service worker to have */
if ('serviceWorker' in navigator && location.protocol.indexOf('http') === 0) {
  window.addEventListener('load', function () {
    navigator.serviceWorker.register('./sw.js').catch(function () {});
  });
}
</script>
"""
if 'serviceWorker.register' not in proto:
    proto = proto.replace('</body>', _R15_REG + '</body>', 1); print('r15 sw registration: ok')
else:
    print('r15 sw registration: already')

# the split points were taken before proto grew: recompute them, or the bundle lands inside the app script
i = proto.rindex('<script id="rattil-shell">')
j = proto.index('</script>', i)


# ================= ROUND SIXTEEN: tell him he can install it, once, in our own clothes =================
_R16_CSS = """
/* the install card is a card on the home screen, not a banner over the page:
   it never sits on the record button and it can be dismissed for good. */
#install-card{display:none;background:var(--green-raised);border:1px solid var(--green-line);
  border-radius:var(--r-lg);padding:16px 18px;gap:12px;flex-direction:column;}
#install-card.on{display:flex;}
#install-card .ih{display:flex;align-items:center;gap:10px;}
#install-card .im{width:22px;height:22px;flex:0 0 auto;opacity:.85;}
#install-card .it{font-family:'Amiri',serif;font-weight:700;font-size:18px;line-height:26px;color:var(--cream);}
#install-card .is{font-family:'Almarai',sans-serif;font-size:12px;line-height:19px;color:var(--cream-60);}
#install-card .ib{display:flex;gap:8px;}
#install-card .ib button{flex:1;height:44px;border-radius:22px;font-family:'Almarai',sans-serif;
  font-size:14px;font-weight:700;cursor:pointer;}
#install-card .go{background:var(--cream);color:#14110c;border:1px solid var(--cream);}
#install-card .no{background:none;color:var(--cream-60);border:1px solid var(--cream-20);}
#install-card .steps{display:flex;flex-direction:column;gap:6px;margin-top:2px;}
#install-card .st{display:flex;align-items:center;gap:8px;font-family:'Almarai',sans-serif;
  font-size:12px;line-height:19px;color:var(--cream-60);}
#install-card .st b{color:var(--cream);font-weight:700;}
#install-card .st svg{flex:0 0 auto;opacity:.8;}
"""
if '#install-card{' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _R16_CSS + '</style>', 1); print('r16 install css: ok')

_R16_JS = """
  /* ---- install: our own prompt, once, never a browser banner ---- */
  var INSTALL = { ev: null, done: false };
  function standalone() {
    try {
      return (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) ||
             navigator.standalone === true;
    } catch (e) { return false; }
  }
  function iosSafari() {
    var ua = navigator.userAgent || '';
    var ios = /iPad|iPhone|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
    var webkit = /WebKit/.test(ua) && !/CriOS|FxiOS|EdgiOS/.test(ua);
    return ios && webkit;
  }
  function installSeen() { try { return localStorage.getItem('rattil.install') === 'no'; } catch (e) { return false; } }
  function installHide() { var c = $('#install-card'); if (c) c.classList.remove('on'); }
  function installShow() {
    var c = $('#install-card'); if (!c || INSTALL.done) return;
    if (standalone() || installSeen()) return;
    var canPrompt = !!INSTALL.ev, ios = iosSafari();
    if (!canPrompt && !ios) return;
    var steps = c.querySelector('.steps'), btns = c.querySelector('.ib');
    if (canPrompt) { if (steps) steps.style.display = 'none'; if (btns) btns.style.display = 'flex'; }
    else { if (steps) steps.style.display = 'flex'; if (btns) btns.style.display = 'none'; }
    c.classList.add('on');
  }
  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault();
    INSTALL.ev = e;
    installShow();
  });
  window.addEventListener('appinstalled', function () {
    INSTALL.done = true; installHide();
    try { localStorage.setItem('rattil.install', 'no'); } catch (e) {}
  });
  function buildInstallCard() {
    var home = $('#screen-home .scroll');
    if (!home || $('#install-card')) return;
    var card = D.createElement('div');
    card.id = 'install-card';
    card.innerHTML =
      '<div class="ih"><img class="im" src="' + MARK_URI + '" alt="">' +
        '<div><div class="it">\\u062b\\u0628\\u0651\\u062a\\u0647\\u0627 \\u0639\\u0644\\u0649 \\u0634\\u0627\\u0634\\u062a\\u0643</div>' +
        '<div class="is">\\u062a\\u0641\\u062a\\u062d\\u0647\\u0627 \\u0645\\u0646 \\u0627\\u0644\\u0634\\u0627\\u0634\\u0629 \\u0627\\u0644\\u0631\\u0626\\u064a\\u0633\\u064a\\u0629 \\u0632\\u064a \\u0623\\u064a \\u062a\\u0637\\u0628\\u064a\\u0642\\u060c \\u0648\\u062a\\u0634\\u062a\\u063a\\u0644 \\u0645\\u0646 \\u063a\\u064a\\u0631 \\u0625\\u0646\\u062a\\u0631\\u0646\\u062a \\u0628\\u0639\\u062f \\u0623\\u0648\\u0644 \\u0645\\u0631\\u0629.</div></div></div>' +
      '<div class="steps">' +
        '<div class="st"><b>\\u0661</b> \\u0627\\u0636\\u063a\\u0637 \\u0632\\u0631 \\u0627\\u0644\\u0645\\u0634\\u0627\\u0631\\u0643\\u0629 \\u0641\\u064a \\u0627\\u0644\\u0633\\u0627\\u0641\\u0627\\u0631\\u064a</div>' +
        '<div class="st"><b>\\u0662</b> \\u0627\\u062e\\u062a\\u0627\\u0631 \\u0625\\u0636\\u0627\\u0641\\u0629 \\u0625\\u0644\\u0649 \\u0627\\u0644\\u0634\\u0627\\u0634\\u0629 \\u0627\\u0644\\u0631\\u0626\\u064a\\u0633\\u064a\\u0629</div>' +
      '</div>' +
      '<div class="ib"><button class="go" type="button">\\u062b\\u0628\\u0651\\u062a\\u0647\\u0627</button>' +
        '<button class="no" type="button">\\u0645\\u0634 \\u062f\\u0644\\u0648\\u0642\\u062a\\u064a</button></div>';
    home.appendChild(card);
    card.querySelector('.go').addEventListener('click', function () {
      if (!INSTALL.ev) return;
      INSTALL.ev.prompt();
      INSTALL.ev.userChoice.then(function (r) {
        INSTALL.done = true; installHide();
        if (r && r.outcome === 'dismissed') { try { localStorage.setItem('rattil.install', 'no'); } catch (e) {} }
      });
    });
    card.querySelector('.no').addEventListener('click', function () {
      installHide();
      try { localStorage.setItem('rattil.install', 'no'); } catch (e) {}
    });
  }
"""
_R16_ANCHOR = """  /* ---------------- wiring ---------------- */"""
if _R16_ANCHOR in shell:
    shell = shell.replace(_R16_ANCHOR, _R16_JS + "\n" + _R16_ANCHOR, 1); print('r16 install js: ok')
else:
    print('r16 install js: MISSING')

_R16_HOME_OLD = """  function updateHome() {"""
_R16_HOME_NEW = """  function updateHome() {
    try { buildInstallCard(); installShow(); } catch (e) {}"""
if _R16_HOME_OLD in shell:
    shell = shell.replace(_R16_HOME_OLD, _R16_HOME_NEW, 1); print('r16 install on home: ok')
else:
    print('r16 install on home: MISSING')


# ================= ROUND SEVENTEEN: the doubt list is this take's, named, sorted =================
# 1. a new take starts with no doubts (the earlier patch only cleared the page-level reset)
_R17_OLD = """    stopListening();
    M.idx = 0; M.hints = 0; M.mistakes = []; M.pausedKey = null; M.summary = null;
    ENG.recited = {};"""
_R17_NEW = """    stopListening();
    M.idx = 0; M.hints = 0; M.mistakes = []; M.doubts = []; M.pausedKey = null; M.summary = null;
    ENG.recited = {};"""
if _R17_OLD in shell:
    shell = shell.replace(_R17_OLD, _R17_NEW, 1); print('r17 doubts cleared per take: ok')
else:
    print('r17 doubts cleared per take: MISSING')

# 2. every word of the mushaf by its key, so a doubt can name itself even off the current page
_R17_HELP_OLD = """  M.doubts = M.doubts || [];"""
_R17_HELP_NEW = """  M.doubts = M.doubts || [];
  var KEYTEXT = null;
  function buildKeyText() {
    if (KEYTEXT) return KEYTEXT;
    KEYTEXT = {};
    try {
      var count = {};
      for (var n = 1; n <= 604; n++) {
        var rows = PAGES[n] || [];
        for (var r = 0; r < rows.length; r++) {
          var idxs = rows[r][3] || [];
          for (var k = 0; k < idxs.length; k++) {
            var c = CELLS[idxs[k]];
            if (!c || !c[0]) continue;
            var v = String(c[0]);
            count[v] = (count[v] || 0) + 1;
            KEYTEXT[v + ':' + count[v]] = { text: c[3] || '', page: n };
          }
        }
      }
    } catch (e) { KEYTEXT = {}; }
    return KEYTEXT;
  }
  function wordTextOf(key) {
    var i = idxOf(key);
    if (i >= 0) return wordText(M.queue[i]);
    var m = buildKeyText()[key];
    return m ? String(m.text).replace(/[\\u06DD\\u0660-\\u0669]/g, '').trim() : '';
  }
  function doubtPage(key) {
    var i = idxOf(key);
    if (i >= 0) return mem.page;
    var m = buildKeyText()[key];
    return m ? m.page : mem.page;
  }"""
if _R17_HELP_OLD in shell:
    shell = shell.replace(_R17_HELP_OLD, _R17_HELP_NEW, 1); print('r17 key text map: ok')
else:
    print('r17 key text map: MISSING')

_R17_NOTE_OLD = """    M.doubts.push({ key: key, cls: cls, conf: conf || 0,
                    verse: key.slice(0, key.lastIndexOf(':')),
                    text: el ? wordText(el) : '' });"""
_R17_NOTE_NEW = """    M.doubts.push({ key: key, cls: cls, conf: conf || 0,
                    verse: key.slice(0, key.lastIndexOf(':')),
                    text: el ? wordText(el) : wordTextOf(key),
                    page: doubtPage(key) });"""
if _R17_NOTE_OLD in shell:
    shell = shell.replace(_R17_NOTE_OLD, _R17_NOTE_NEW, 1); print('r17 doubt keeps its page: ok')
else:
    print('r17 doubt keeps its page: MISSING')

# 3. named, deduped by word, sorted by page then ayah then word
_R17_ROWS_OLD = """  function doubtRows() {
    var out = [];
    (M.doubts || []).forEach(function (d) {
      for (var i = 0; i < M.mistakes.length; i++) if (M.mistakes[i].key === d.key) return;
      out.push(d);
    });
    return out;
  }"""
_R17_ROWS_NEW = """  function doubtRows() {
    var out = [], seen = {};
    (M.doubts || []).forEach(function (d) {
      if (!d || !d.key || seen[d.key]) return;
      for (var i = 0; i < M.mistakes.length; i++) if (M.mistakes[i].key === d.key) return;
      if (!d.text) d.text = wordTextOf(d.key);
      if (!d.text) return;                 /* a doubt that cannot name its word is not shown */
      if (d.page == null) d.page = doubtPage(d.key);
      seen[d.key] = 1;
      out.push(d);
    });
    out.sort(function (a, b) {
      var pa = a.page || 0, pb = b.page || 0;
      if (pa !== pb) return pa - pb;
      var ka = String(a.key).split(':').map(Number), kb = String(b.key).split(':').map(Number);
      for (var i = 0; i < 3; i++) if ((ka[i] || 0) !== (kb[i] || 0)) return (ka[i] || 0) - (kb[i] || 0);
      return 0;
    });
    return out;
  }"""
if _R17_ROWS_OLD in shell:
    shell = shell.replace(_R17_ROWS_OLD, _R17_ROWS_NEW, 1); print('r17 doubt rows sorted: ok')
else:
    print('r17 doubt rows sorted: MISSING')

# 4. the errors section's empty line does not sit above the doubts
_R17_EMPTY_OLD = """      box.innerHTML = '<div class="empty">مفيش كلمة اتقفشت غلط.</div>' + doubtBlock(doubtRows());
      return;"""
_R17_EMPTY_NEW = """      var _d0 = doubtRows();
      box.innerHTML = (_d0.length ? '' : '<div class="empty">مفيش كلمة اتقفشت غلط.</div>') + doubtBlock(_d0);
      return;"""
if _R17_EMPTY_OLD in shell:
    shell = shell.replace(_R17_EMPTY_OLD, _R17_EMPTY_NEW, 1); print('r17 empty section: ok')
else:
    print('r17 empty section: MISSING')


# ================= ROUND EIGHTEEN: doubts go to a drawer, never to a screen =================
# 1. nothing renders them: the sheet shows what was caught, and nothing that implies doubt
_R18_A = """    }).join('') + doubtBlock(doubtRows());"""
_R18_B = """    }).join('');"""
if _R18_A in shell:
    shell = shell.replace(_R18_A, _R18_B, 1); print('r18 sheet: doubts not rendered: ok')
else:
    print('r18 sheet: doubts not rendered: MISSING')

_R18_C = """      var _d0 = doubtRows();
      box.innerHTML = (_d0.length ? '' : '<div class="empty">مفيش كلمة اتقفشت غلط.</div>') + doubtBlock(_d0);
      return;"""
_R18_D = """      box.innerHTML = '<div class="empty">مفيش كلمة اتقفشت غلط.</div>';
      return;"""
if _R18_C in shell:
    shell = shell.replace(_R18_C, _R18_D, 1); print('r18 empty state restored: ok')
else:
    print('r18 empty state restored: MISSING')

# 2. they are still collected, and now they survive the session, for looking at later
_R18_NOTE_OLD = """    M.doubts.push({ key: key, cls: cls, conf: conf || 0,
                    verse: key.slice(0, key.lastIndexOf(':')),
                    text: el ? wordText(el) : wordTextOf(key),
                    page: doubtPage(key) });"""
_R18_NOTE_NEW = """    var _d = { key: key, cls: cls, conf: +(conf || 0).toFixed(2),
               verse: key.slice(0, key.lastIndexOf(':')),
               text: el ? wordText(el) : wordTextOf(key),
               page: doubtPage(key), at: Date.now() };
    M.doubts.push(_d);
    /* the drawer: never shown to him, kept so a "you missed my mistake" can be answered with
       what the engine actually heard. Capped, newest kept. */
    try {
      mem.doubtLog = mem.doubtLog || [];
      mem.doubtLog.push(_d);
      if (mem.doubtLog.length > 200) mem.doubtLog = mem.doubtLog.slice(-200);
      save();
    } catch (e) {}"""
if _R18_NOTE_OLD in shell:
    shell = shell.replace(_R18_NOTE_OLD, _R18_NOTE_NEW, 1); print('r18 doubts persisted: ok')
else:
    print('r18 doubts persisted: MISSING')

# 3. a take that has not locked yet cannot accuse him: no checker events before the first lock
_R18_LOCK_OLD = """      if (e.state === 'locked' && e.observed && e.observed[0] && e.observed[0].word) {"""
_R18_LOCK_NEW = """      if (e.state === 'locked' && e.observed && e.observed[0] && e.observed[0].word) {
      ENG.lockedOnce = true;"""
if _R18_LOCK_OLD in shell:
    shell = shell.replace(_R18_LOCK_OLD, _R18_LOCK_NEW, 1); print('r18 lock flag: ok')
else:
    print('r18 lock flag: MISSING')

_R18_CHK_OLD = """    if (e.type === 'checker') {
      ENG.checkers++;"""
_R18_CHK_NEW = """    if (e.type === 'checker') {
      ENG.checkers++;
      /* the first second of a take has no lock to judge against: nothing to say yet */
      if (!ENG.lockedOnce) { ENG.earlyCheckers = (ENG.earlyCheckers || 0) + 1; return; }"""
if _R18_CHK_OLD in shell:
    shell = shell.replace(_R18_CHK_OLD, _R18_CHK_NEW, 1); print('r18 no flags before the lock: ok')
else:
    print('r18 no flags before the lock: MISSING')

_R18_RESET_OLD = """    M.idx = 0; M.hints = 0; M.mistakes = []; M.doubts = []; M.pausedKey = null; M.summary = null;
    ENG.recited = {};"""
_R18_RESET_NEW = """    M.idx = 0; M.hints = 0; M.mistakes = []; M.doubts = []; M.pausedKey = null; M.summary = null;
    ENG.lockedOnce = false; ENG.earlyCheckers = 0;
    ENG.recited = {};"""
if _R18_RESET_OLD in shell:
    shell = shell.replace(_R18_RESET_OLD, _R18_RESET_NEW, 1); print('r18 lock flag reset: ok')
else:
    print('r18 lock flag reset: MISSING')


# ================= ROUND NINETEEN: the first minute =================
_R19_CSS = """
#intro{position:fixed;inset:0;z-index:95;display:none;flex-direction:column;justify-content:center;
  background:var(--green);padding:calc(var(--section) + 18px) 24px calc(var(--section) + 6px);}
#intro.on{display:flex;}
#intro .imk{width:58px;height:58px;display:block;margin:0 auto 14px;opacity:.95;}
#intro h1{font-family:'Amiri',serif;font-weight:700;font-size:30px;line-height:44px;color:var(--cream);
  text-align:center;margin:0 0 6px;}
#intro p{font-family:'Almarai',sans-serif;font-size:14px;line-height:24px;color:var(--cream-60);
  text-align:center;margin:0 0 4px;}
#intro .body{flex:0 0 auto;display:flex;flex-direction:column;justify-content:center;align-items:center;gap:2px;}
#intro .sp{flex:0 0 auto;height:22px;}
#intro .go{height:52px;border-radius:26px;background:var(--cream);color:#14110c;border:0;
  font-family:'Almarai',sans-serif;font-size:16px;font-weight:700;width:100%;cursor:pointer;}
#intro .ex{height:46px;border-radius:23px;background:none;color:var(--cream);
  border:1px solid var(--cream-20);font-family:'Almarai',sans-serif;font-size:14px;width:100%;
  margin-top:10px;cursor:pointer;}
#intro .sk{background:none;border:0;color:var(--cream-60);font-family:'Almarai',sans-serif;
  font-size:13px;line-height:20px;padding:14px 8px 4px;width:100%;cursor:pointer;text-decoration:underline;
  text-underline-offset:4px;}
#coach{position:fixed;z-index:70;display:none;background:var(--cream);color:#14110c;
  font-family:'Almarai',sans-serif;font-size:13px;font-weight:700;line-height:18px;
  padding:8px 14px;border-radius:16px;box-shadow:0 6px 18px rgba(0,0,0,.28);}
#coach.on{display:block;}
#coach::after{content:'';position:absolute;bottom:-6px;right:50%;transform:translateX(50%) rotate(45deg);
  width:12px;height:12px;background:var(--cream);border-radius:2px;}
"""
if '#intro{' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _R19_CSS + '</style>', 1); print('r19 intro css: ok')

_R19_JS = """
  /* ---- the first minute: one screen, one button, and a skip that goes straight in ---- */
  var DEMO_SRC = '';        /* set when the demo recording ships; empty means no demo button */
  function onboarded() { return mem.onboarded === 1; }
  function showCoach() {
    var c = $('#coach'); var mic = $('#btn-mic');
    if (!c || !mic || mem.coached) return;
    var r = mic.getBoundingClientRect();
    c.textContent = 'دوس واقرأ';
    c.style.left = Math.max(10, r.left + r.width / 2 - 46) + 'px';
    c.style.top = (r.top - 44) + 'px';
    c.classList.add('on');
    mem.coached = true; save();
    setTimeout(function () { c.classList.remove('on'); }, 5200);
  }
  function enterApp() {
    mem.onboarded = 1; save();
    var i = $('#intro'); if (i) i.classList.remove('on');
    show('memo');
    setTimeout(function () {
      drawPage(mem.page); resetMemo();
      setTimeout(function () { showCoach(); }, 500);
    }, 60);
  }
  function buildIntro() {
    /* the opening owns the screen until it is gone; nothing may build the intro underneath it */
    if (typeof OPEN !== 'undefined' && !OPEN.done && D.getElementById('opener')) return;
    if (!$('#coach')) { var _c = D.createElement('div'); _c.id = 'coach'; D.body.appendChild(_c); }
    if ($('#intro')) return;
    var el = D.createElement('div');
    el.id = 'intro';
    el.innerHTML =
      '<div class="body"><img class="imk" src="' + MARK_URI + '" alt="">' +
      '<h1>رتّل</h1>' +
      '<p>اقرأ الصفحة من حفظك، والمصحف بيسمعك ويمشي معاك.</p>' +
      '<p>الكلمة اللي تغلط فيها بتتحط عليها علامة على طول، وفي الآخر بتلاقي كل اللي غلطت فيه.</p>' +
      '<p>وبعد أول مرة بتشتغل من غير إنترنت.</p></div>' +
      '<div class="sp"></div>' +
      '<button class="go" type="button">يلا</button>' +
      (DEMO_SRC ? '<button class="ex" type="button">شوف مثال</button>' : '') +
      '<button class="sk" type="button">تخطي</button>';
    D.body.appendChild(el);
    el.querySelector('.go').addEventListener('click', enterApp);
    el.querySelector('.sk').addEventListener('click', enterApp);
    var ex = el.querySelector('.ex');
    if (ex) ex.addEventListener('click', function () { enterApp(); });
    if (!onboarded()) el.classList.add('on');
  }
  function replayIntro() {
    mem.onboarded = 0; mem.coached = false; save();
    buildIntro();
    var i = $('#intro'); if (i) i.classList.add('on');
  }
"""
_R19_ANCHOR = """  /* ---------------- wiring ---------------- */"""
if _R19_ANCHOR in shell:
    shell = shell.replace(_R19_ANCHOR, _R19_JS + "\n" + _R19_ANCHOR, 1); print('r19 intro js: ok')
else:
    print('r19 intro js: MISSING')

_R19_HOME_OLD = """  function updateHome() {
    try { buildInstallCard(); installShow(); } catch (e) {}"""
_R19_HOME_NEW = """  function updateHome() {
    try { buildIntro(); } catch (e) {}
    try { buildInstallCard(); installShow(); } catch (e) {}"""
if _R19_HOME_OLD in shell:
    shell = shell.replace(_R19_HOME_OLD, _R19_HOME_NEW, 1); print('r19 intro on boot: ok')
else:
    print('r19 intro on boot: MISSING')

# a row in settings brings it back
_R19_SET_OLD = """           '<div class="srow"><span class="k">بيانات النهارده</span>' +"""
_R19_SET_NEW = """           '<div class="srow"><span class="k">شوف الشرح تاني</span>' +
            '<button class="ctl" id="btn-intro" style="min-width:84px;height:48px;padding:0 20px;border-radius:24px">افتح</button></div>' +
           '<div class="srow"><span class="k">بيانات النهارده</span>' +"""
if _R19_SET_OLD in shell:
    shell = shell.replace(_R19_SET_OLD, _R19_SET_NEW, 1); print('r19 settings row: ok')
else:
    print('r19 settings row: MISSING')

_R19_WIRE_OLD = """  $('#btn-reset').addEventListener('click', function () {"""
_R19_WIRE_NEW = """  document.addEventListener('click', function (e) {
    var b = e.target.closest ? e.target.closest('#btn-intro') : null;
    if (b) { try { replayIntro(); } catch (err) {} }
  });
  $('#btn-reset').addEventListener('click', function () {"""
if _R19_WIRE_OLD in shell:
    shell = shell.replace(_R19_WIRE_OLD, _R19_WIRE_NEW, 1); print('r19 settings wiring: ok')
else:
    print('r19 settings wiring: MISSING')


# ================= ROUND TWENTY: the opening, on his clip =================
_OPENER_URI = "data:audio/mpeg;base64,//vQbAAP8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/70mz/j/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA//vSbP+P8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/+9Js/4/wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/70mz/j/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA//vSbP+P8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/+9Js/4/wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/70mz/j/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA//vSbP+P8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAKoJpWVlHFiSNgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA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AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/70mz/j/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA//vSbP+P8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/+9Js/4/wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/70mz/j/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA//vSbP+P8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/+9Js/4/wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=="
_R20_CSS = """
#opener{position:fixed;inset:0;z-index:90;display:none;background:var(--green);
  flex-direction:column;align-items:center;justify-content:center;gap:10px;}
#opener.on{display:flex;}
#opener .stack{display:flex;flex-direction:column;align-items:flex-start;}
#opener span{display:block;font-family:'Amiri',serif;font-weight:700;color:var(--cream);
  font-size:58px;line-height:76px;opacity:0;transform:translateY(10px);
  transition:opacity .5s ease,transform .5s ease;}
#opener span.in{opacity:1;transform:none;}
#opener.out{opacity:0;transition:opacity .3s ease;}
"""
if '#opener{' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _R20_CSS + '</style>', 1); print('r20 opener css: ok')

_R20_JS = """
  /* the opening: his clip, three words landing with it, a tap cuts it, and if the audio
     will not play it still runs, silent, and still gets out of the way. */
  var _OPENER_URI = "data:audio/mpeg;base64,//vQbAAP8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/70mz/j/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA//vSbP+P8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/+9Js/4/wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/70mz/j/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA//vSbP+P8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/+9Js/4/wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/70mz/j/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA//vSbP+P8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAKoJpWVlHFiSNgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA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AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/70mz/j/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA//vSbP+P8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/+9Js/4/wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/70mz/j/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA//vSbP+P8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/+9Js/4/wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA==";
  var OPEN = { done: false, timer: null, audio: null };
  function openerEnd() {
    if (OPEN.done) return;
    OPEN.done = true;
    var o = D.getElementById('opener');
    if (OPEN.audio) { try { OPEN.audio.pause(); } catch (e) {} }
    /* the words leave first. nothing of the intro exists until they are gone, so no frame
       can ever hold both sets of type. the colour never changes, so it still reads as one move. */
    var S = window.__OPEN_SLOW || 1;   /* 1 in every real launch; a slowed capture sets it */
    if (o) o.classList.add('out');
    setTimeout(function () {
      /* the words go; the green stays. the app behind must never flash through the gap. */
      if (o) { var st = o.querySelector('.stack'); if (st) st.remove(); o.classList.remove('out'); }
      setTimeout(function () {
        try { buildIntro(); } catch (e) {}
        setTimeout(function () { if (o) { o.classList.remove('on'); o.style.display = 'none'; } }, 400);
      }, 280 * S);
    }, 340 * S);
  }
  function runOpener() {
    if (OPEN.done || !mem || mem.onboarded === 1) return;
    var o = D.createElement('div');
    o.id = 'opener';
    o.innerHTML = '<div class="stack">' +
                  '<span>\\u0648\\u064e\\u0631\\u064e\\u062a\\u0651\\u0650\\u0644</span>' +
                  '<span>\\u0671\\u0644\\u0642\\u064f\\u0631\\u0652\\u0621\\u064e\\u0627\\u0646</span>' +
                  '<span>\\u062a\\u064e\\u0631\\u0652\\u062a\\u0650\\u064a\\u0644\\u064b\\u0627</span></div>';
    D.body.appendChild(o);
    o.classList.add('on');
    o.addEventListener('click', openerEnd);
    var words = o.querySelectorAll('span');
    var t = [300, 1050, 2200];
    words.forEach(function (w, i) { setTimeout(function () { w.classList.add('in'); }, t[i]); });
    setTimeout(openerEnd, 5200);
    if (_OPENER_URI) {
      try {
        var a = new Audio(_OPENER_URI);
        OPEN.audio = a;
        a.play()['catch'](function () {});
      } catch (e) {}
    }
  }
"""
_R20_ANCHOR = """  /* ---------------- wiring ---------------- */"""
if _R20_ANCHOR in shell:
    shell = shell.replace(_R20_ANCHOR, _R20_JS + "\n" + _R20_ANCHOR, 1); print('r20 opener js: ok')
else:
    print('r20 opener js: MISSING')

_R20_BOOT_OLD = """    try { buildIntro(); } catch (e) {}"""
_R20_BOOT_NEW = """    try {
      if (!OPEN.done && !D.getElementById('opener') && !onboarded()) runOpener();
      else buildIntro();
    } catch (e) { try { buildIntro(); } catch (e2) {} }"""
if _R20_BOOT_OLD in shell:
    shell = shell.replace(_R20_BOOT_OLD, _R20_BOOT_NEW, 1); print('r20 opener on boot: ok')
else:
    print('r20 opener on boot: MISSING')


# ================= ROUND TWENTY-ONE: the demo =================
_DEMO_A = "data:audio/mp4;base64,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"
_DEMO_B = "data:audio/mp4;base64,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SQAAAT4AAAE+AAABTwAAATgAAAE2AAABPgAAATYAAAFfAAABIQAAAUMAAAFKAAABQAAAAUAAAAFGAAABSQAAATsAAAFTAAABKAAAAUYAAAElAAABQwAAATwAAAE/AAABTQAAAUEAAAFMAAABNgAAAUUAAAE1AAABTgAAATsAAAFFAAABGQAAAeYAAAFNAAAA5AAAAS8AAAFMAAABJgAAAVEAAAE2AAABRQAAASwAAAFIAAABWAAAATkAAAE6AAABRwAAAU4AAAE7AAABSwAAAUEAAAE3AAABMwAAAVgAAAEtAAABRAAAATIAAAFEAAABNAAAAUwAAAG7AAAA3AAAATsAAAFBAAABNgAAAUsAAAEzAAABRgAAAT4AAAFJAAABTwAAASIAAAE3AAABPgAAAUcAAAFCAAABVwAAAdAAAADbAAABGgAAATcAAAE3AAABNwAAAWoAAAEhAAABOAAAAWAAAAEgAAABUgAAAVIAAAEZAAABSAAAASgAAAFZAAABXAAAATUAAAEwAAABMAAAAcMAAAEEAAABLQAAATAAAAFMAAABLgAAAVMAAAE9AAABIQAAATYAAAFiAAABJQAAAeUAAAFYAAAA5AAAASkAAAE3AAABGwAAATcAAAFHAAABRgAAAS8AAAFDAAABUgAAAUEAAAE0AAABTAAAAT4AAAE7AAABQAAAAToAAAFAAAABRAAAAUUAAAE9AAABPAAAATsAAAFPAAABPwAAAU8AAAEZAAABYgAAATAAAAE7AAABTAAAAUAAAAEzAAABRAAAAUsAAAE9AAAB6wAAAP4AAAEQAAAB4QAAAYsAAAF0AAABbAAAAXAAAAFbAAAA3QAAAPgAAAEcAAABSQAAAUwAAAE3AAABRwAAAT0AAAFNAAABKQAAAU0AAAE9AAABugAAAYcAAADsAAAA+gAAAR8AAAE8AAABNgAAAT4AAAE5AAABSgAAAUMAAAEuAAABUQAAAToAAAFAAAABdQAAAR0AAAEvAAABRwAAAUMAAAHrAAABAwAAAOsAAAFDAAABawAAATkAAAEyAAABUgAAAS8AAAEsAAABWAAAAUMAAAEzAAABcQAAARQAAAFXAAABcQAAARwAAAErAAABVwAAARQAAAFBAAABTwAAASsAAAFQAAABQwAAAUUAAAEmAAABUQAAAUwAAAE3AAABMQAAAUcAAAFNAAABNwAAAUEAAAFCAAABRQAAATcAAAFAAAABOwAAAU4AAAE3AAABNgAAAU4AAAEzAAABUQAAASwAAAFZAAABMQAAAUcAAAFOAAABLgAAAVQAAAEoAAABUgAAATYAAAEzAAABVwAAASsAAAFQAAABMgAAAUcAAAFFAAABPgAAAUEAAAE+AAABQwAAAUAAAAFGAAABNgAAAU0AAAE8AAABMAAAAVkAAAEnAAABQAAAAUcAAAFNAAABMgAAAUcAAAFDAAABPwAAAUQAAAEnAAABUgAAAUYAAAFGAAABMwAAAUsAAAE0AAABVgAAATEAAAEvAAABTgAAATQAAAE8AAABSAAAAUEAAAFSAAAAFHN0Y28AAAAAAAAAAQAAACwAAAAac2dwZAEAAAByb2xsAAAAAgAAAAH//wAAABxzYmdwAAAAAHJvbGwAAAABAAABmAAAAAEAAABidWR0YQAAAFptZXRhAAAAAAAAACFoZGxyAAAAAAAAAABtZGlyYXBwbAAAAAAAAAAAAAAAAC1pbHN0AAAAJal0b28AAAAdZGF0YQAAAAEAAAAATGF2ZjYyLjEyLjEwMw=="
A = _DEMO_A; B = _DEMO_B
_D21_CSS = """
#demojoin{position:fixed;inset:0;z-index:60;display:none;background:var(--green);
  align-items:center;justify-content:center;padding:0 40px;opacity:0;transition:opacity .6s ease;}
#demojoin.on{display:flex;}
#demojoin.in{opacity:1;}
#demojoin p{font-family:'Amiri',serif;font-size:22px;line-height:40px;color:var(--cream);
  text-align:center;margin:0;opacity:0;transition:opacity .5s ease;}
#demojoin p.in{opacity:1;}
"""
if '#demojoin{' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _D21_CSS + '</style>', 1); print('r21 join css: ok')

_D21_JS = """
  /* ---- the demo: two real takes, the engine on both, and a designed move between them ---- */
  var DEMO_A = "%(A)s";
  var DEMO_B = "%(B)s";
  var DEMO = { running: false, pageA: 494, pageB: 311, audio: null };
  function demoFile(uri) {
    var bin = atob(uri.split(',')[1]), arr = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
    return new File([arr], 'take.m4a', { type: 'audio/mp4' });
  }
  function startDemo() {
    if (DEMO.running || !DEMO_A) return;
    DEMO.running = true;
    try { enterApp(); } catch (e) {}
    try { show('memo'); } catch (e) {}
    setTimeout(function () { demoHalf('a'); }, 160);
  }
  function demoHalf(which) {
    var uri = which === 'a' ? DEMO_A : DEMO_B;
    var page = which === 'a' ? DEMO.pageA : DEMO.pageB;
    stopFile(); stopListening();
    mem.page = page; save();
    try { drawPage(page); resetMemo(); } catch (e) {}
    if (!window.TilawaWeb) { cap('المحرك مش محمّل'); DEMO.running = false; return; }
    var tok = ++ENG.startToken;
    ENG.loading = true; ENG.route = 'demo';
    cap('بنجهّز المحرك…');
    getTilawa().then(function (t) {
      if (tok !== ENG.startToken) return null;
      return decodeTo16k(demoFile(uri)).then(function (pcm) { return { t: t, pcm: pcm }; });
    }).then(function (r) {
      if (!r || tok !== ENG.startToken) return;
      /* half A recites from ayah 68 on a page that starts at 62: a declared whole-page passage
         would expect 62 and flag every word, so the first half runs free, exactly as probed.
         half B is his own page take, where the declared passage is right. */
      var s = (which === 'a') ? r.t.startFreeRecitation(levelPolicy()) : startTake(r.t);
      ENG.session = s; s.subscribe(onEngineEvent);
      ENG.loading = false; ENG.running = true; M.timer = 1; setMicState(true);
      cap('سامعك، ابدأ');
      var a = new Audio(uri);
      DEMO.audio = a;
      try { a.play()['catch'](function () {}); } catch (e) {}
      demoFeed(r.pcm, s, which);
    })['catch'](function () {
      if (tok !== ENG.startToken) return;
      ENG.loading = false; ENG.running = false; M.timer = null; setMicState(false);
      cap('مش عارف أقرا التسجيل'); DEMO.running = false;
    });
  }
  function demoFeed(pcm, s, which) {
    var i = 0, CHUNK = 1600, STEP = 100;
    ENG.fileTimer = setInterval(function () {
      if (ENG.session !== s) { stopFile(); return; }
      if (i >= pcm.length) {
        stopFile(); ENG.running = false; M.timer = null; setMicState(false);
        try { s.end(); } catch (e) {}
        if (DEMO.audio) { try { DEMO.audio.pause(); } catch (e) {} }
        if (which === 'a') setTimeout(demoJoin, 800);
        else setTimeout(function () { try { finish(); } catch (e) {} DEMO.running = false; }, 900);
        return;
      }
      var chunk = pcm.subarray(i, Math.min(i + CHUNK, pcm.length)); i += CHUNK;
      try { s.pushAudio(chunk, 16000); } catch (e) {}
    }, STEP);
  }
  function demoJoin() {
    var el = D.getElementById('demojoin');
    if (!el) {
      el = D.createElement('div'); el.id = 'demojoin';
      el.innerHTML = '<p>وهذا التطبيق نفسه على تلاوة حقيقية فيها خطأ.</p>';
      D.body.appendChild(el);
    }
    var line = el.querySelector('p');
    el.classList.add('on');
    setTimeout(function () { el.classList.add('in'); }, 20);          /* the green arrives */
    setTimeout(function () { if (line) line.classList.add('in'); }, 720);  /* then the words, on solid green */
    setTimeout(function () {
      if (line) line.classList.remove('in');
      setTimeout(function () { el.classList.remove('in'); }, 400);
      setTimeout(function () { el.classList.remove('on'); demoHalf('b'); }, 1000);
    }, 2600);
  }
""" % {'A': A, 'B': B}
_D21_ANCHOR = """  /* ---------------- wiring ---------------- */"""
if _D21_ANCHOR in shell:
    shell = shell.replace(_D21_ANCHOR, _D21_JS + "\n" + _D21_ANCHOR, 1); print('r21 demo js: ok')
else:
    print('r21 demo js: MISSING')

if "var DEMO_SRC = '';" in shell:
    shell = shell.replace("var DEMO_SRC = '';", "var DEMO_SRC = 'demo';", 1); print('r21 demo button: ok')
else:
    print('r21 demo button: MISSING')

_D21_BTN_OLD = """    if (ex) ex.addEventListener('click', function () { enterApp(); });"""
_D21_BTN_NEW = """    if (ex) ex.addEventListener('click', function () { startDemo(); });"""
if _D21_BTN_OLD in shell:
    shell = shell.replace(_D21_BTN_OLD, _D21_BTN_NEW, 1); print('r21 demo button wiring: ok')
else:
    print('r21 demo button wiring: MISSING')


# ================= ROUND TWENTY-TWO b: one mistake, one box =================
_R22B_OLD = """  function engineWrong(key, cls, conf, provisional) {"""
_R22B_NEW = """  function engineWrong(key, cls, conf, provisional) {
    /* a suspected word never paints while a missing-ayah card owns the screen: it puts a second
       box on the page for one mistake, and what follows a skip is usually a false flag. */
    if (provisional && ENG.cardRank >= 2) return;"""
if _R22B_OLD in shell:
    shell = shell.replace(_R22B_OLD, _R22B_NEW, 1); print('r22b one box: ok')
else:
    print('r22b one box: MISSING')


# ================= ROUND TWENTY-THREE: every launch, and the demo within reach =================
_R23_OPEN_OLD = """  function runOpener() {
    if (OPEN.done || !mem || mem.onboarded === 1) return;"""
_R23_OPEN_NEW = """  function runOpener() {
    /* every launch, first or fifth: he asked for the opening each time he comes in */
    if (OPEN.done) return;"""
if _R23_OPEN_OLD in shell:
    shell = shell.replace(_R23_OPEN_NEW and _R23_OPEN_OLD, _R23_OPEN_NEW, 1); print('r23 opener every launch: ok')
else:
    print('r23 opener every launch: MISSING')

# the sound, attached to the first tap if the browser refuses it before one, and never silent unexplained
_R23_SOUND_OLD = """    if (_OPENER_URI) {
      try {
        var a = new Audio(_OPENER_URI);
        OPEN.audio = a;
        a.play()['catch'](function () {});
      } catch (e) {}
    }"""
_R23_SOUND_NEW = """    if (_OPENER_URI) {
      try {
        var a = new Audio(_OPENER_URI);
        OPEN.audio = a;
        var once = function (ev) {
          if (OPEN.played) return;
          try { a.currentTime = 0; } catch (e) {}
          a.play().then(function () { OPEN.played = true; hideTapHint(); },
                        function () {}); 
          D.removeEventListener('pointerdown', once, true);
        };
        D.addEventListener('pointerdown', once, true);
        a.play().then(function () { OPEN.played = true; hideTapHint(); },
          function () { showTapHint(); });   /* blocked before a gesture: say so, do not sit silent */
      } catch (e) {}
    }
  }
  function showTapHint() {
    var o = D.getElementById('opener');
    if (!o || o.querySelector('.taphint')) return;
    var h = D.createElement('div');
    h.className = 'taphint';
    h.textContent = '\u062f\u0648\u0633 \u0641\u064a \u0623\u064a \u0645\u0643\u0627\u0646 \u0644\u062a\u0633\u0645\u0639 \u0627\u0644\u0627\u0641\u062a\u062a\u0627\u062d\u064a\u0629';
    o.appendChild(h);
  }
  function hideTapHint() {
    var h = D.querySelector('#opener .taphint');
    if (h) h.remove();"""
if _R23_SOUND_OLD in shell:
    shell = shell.replace(_R23_SOUND_OLD, _R23_SOUND_NEW, 1); print('r23 opener sound fallback: ok')
else:
    print('r23 opener sound fallback: MISSING')

_R23_CSS = """
#opener .taphint{position:absolute;bottom:64px;left:0;right:0;text-align:center;
  font-family:'Almarai',sans-serif;font-size:13px;line-height:20px;color:var(--cream60);}
"""
if '.taphint' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _R23_CSS + '</style>', 1); print('r23 tap hint css: ok')

# a row in settings that opens the demo directly, so it is not buried in the folder
_R23_ROW_OLD = """            '<button class="ctl" id="btn-intro" style="min-width:84px;height:48px;padding:0 20px;border-radius:24px">\u0627\u0641\u062a\u062d</button></div>' +"""
_R23_ROW_NEW = """            '<button class="ctl" id="btn-intro" style="min-width:84px;height:48px;padding:0 20px;border-radius:24px">\u0627\u0641\u062a\u062d</button></div>' +
           (DEMO_SRC ? '<div class="srow"><span class="k">\u0634\u0648\u0641 \u0627\u0644\u0645\u062b\u0627\u0644</span>' +
            '<button class="ctl" id="btn-demo" style="min-width:84px;height:48px;padding:0 20px;border-radius:24px">\u0634\u063a\u0651\u0644</button></div>' : '') +"""
if _R23_ROW_OLD in shell:
    shell = shell.replace(_R23_ROW_OLD, _R23_ROW_NEW, 1); print('r23 settings demo row: ok')
else:
    print('r23 settings demo row: MISSING')

_R23_WIRE_OLD = """  document.addEventListener('click', function (e) {"""
_R23_WIRE_NEW = """  document.addEventListener('click', function (e) {
    var dm = e.target.closest ? e.target.closest('#btn-demo') : null;
    if (dm) { try { show('memo'); } catch (x) {} startDemo(); return; }"""
if _R23_WIRE_OLD in shell:
    shell = shell.replace(_R23_WIRE_OLD, _R23_WIRE_NEW, 1); print('r23 demo row wiring: ok')
else:
    print('r23 demo row wiring: MISSING')


# ================= ROUND TWENTY-THREE b =================
# the opening runs on every launch, not only the first
_R23B_BOOT_OLD = """      if (!OPEN.done && !D.getElementById('opener') && !onboarded()) runOpener();
      else buildIntro();"""
_R23B_BOOT_NEW = """      if (!OPEN.done && !D.getElementById('opener')) runOpener();
      else buildIntro();   /* buildIntro shows itself only when the intro is still due */"""
if _R23B_BOOT_OLD in shell:
    shell = shell.replace(_R23B_BOOT_OLD, _R23B_BOOT_NEW, 1); print('r23b opener on every boot: ok')
else:
    print('r23b opener on every boot: MISSING')

# a tap that starts the sound is not a tap that cuts: the clip gets to play
_R23B_TAP_OLD = """    o.addEventListener('click', openerEnd);"""
_R23B_TAP_NEW = """    o.addEventListener('click', function () {
      /* the first tap starts the clip; it does not also cancel it. after that, a tap cuts. */
      if (!OPEN.played && OPEN.audio) { return; }
      openerEnd();
    });"""
if _R23B_TAP_OLD in shell:
    shell = shell.replace(_R23B_TAP_NEW and _R23B_TAP_OLD, _R23B_TAP_NEW, 1); print('r23b tap starts sound: ok')
else:
    print('r23b tap starts sound: MISSING')


# ================= ROUND TWENTY-FOUR: the download says what it is doing, the card loses its dead band, and التطبيق is masculine =================
_R24_DL_OLD = """    cap('\u0628\u0646\u062c\u0647\u0651\u0632 \u0627\u0644\u0645\u062d\u0631\u0643\u2026');"""
_R24_DL_NEW = """    cap('\u0628\u0646\u062c\u0647\u0651\u0632 \u0627\u0644\u0645\u062d\u0631\u0643\u2026');
    /* the download is visible from the moment he presses, not only when a progress tick happens to land */
    try {
      if (!ENG.tilawa && !DL.failed) { dlShow(); if (DL.sub) DL.sub.textContent = '\u0628\u064a\u0628\u062f\u0623 \u0627\u0644\u062a\u0646\u0632\u064a\u0644\u2026'; if (DL.fill) DL.fill.style.width = '0%'; }
    } catch (e) {}"""
if _R24_DL_OLD in shell:
    shell = shell.replace(_R24_DL_OLD, _R24_DL_NEW, 1); print('r24 download visible: ok')
else:
    print('r24 download visible: MISSING')

_R24_READY_OLD = """      cap('\u0633\u0627\u0645\u0639\u0643\u060c \u0627\u0628\u062f\u0623');
      D.title = 'engine-ready';"""
_R24_READY_NEW = """      try { dlHide(); } catch (e) {}
      cap('\u0633\u0627\u0645\u0639\u0643\u060c \u0627\u0628\u062f\u0623');
      D.title = 'engine-ready';"""
if _R24_READY_OLD in shell:
    shell = shell.replace(_R24_READY_OLD, _R24_READY_NEW, 1); print('r24 download hides on ready: ok')
else:
    print('r24 download hides on ready: MISSING')

# التطبيق is masculine
_R24_PR1_OLD = r"\u062b\u0628\u0651\u062a\u0647\u0627 \u0639\u0644\u0649 \u0634\u0627\u0634\u062a\u0643"
_R24_PR1_NEW = r"\u062b\u0628\u0651\u062a \u0627\u0644\u062a\u0637\u0628\u064a\u0642 \u0639\u0644\u0649 \u0634\u0627\u0634\u062a\u0643"
if _R24_PR1_OLD in shell:
    shell = shell.replace(_R24_PR1_OLD, _R24_PR1_NEW, 1); print('r24 install title: ok')
else:
    print('r24 install title: MISSING')
_R24_PR2_OLD = r"\u062a\u0641\u062a\u062d\u0647\u0627 \u0645\u0646 \u0627\u0644\u0634\u0627\u0634\u0629"
_R24_PR2_NEW = r"\u062a\u0641\u062a\u062d\u0647 \u0645\u0646 \u0627\u0644\u0634\u0627\u0634\u0629"
if _R24_PR2_OLD in shell:
    shell = shell.replace(_R24_PR2_OLD, _R24_PR2_NEW, 1); print('r24 install body: ok')
else:
    print('r24 install body: MISSING')
# the button label: the only remaining ثبّتها that is a button
_R24_PR3_OLD = r">\u062b\u0628\u0651\u062a\u0647\u0627</button>"
_R24_PR3_NEW = r">\u062b\u0628\u0651\u062a\u0647</button>"
if _R24_PR3_OLD in shell:
    shell = shell.replace(_R24_PR3_OLD, _R24_PR3_NEW, 1); print('r24 install button: ok')
else:
    print('r24 install button: MISSING')

_R24_CSS = """
/* the top card is text and a button. the thumbnail was decoration that could not be read at that size. */
#thumb{display:none!important;}
#screen-home .cont{max-height:200px!important;padding:16px 16px!important;gap:10px!important;
  justify-content:center!important;}
"""
if 'the top card is text and a button' not in FIX_CSS:
    FIX_CSS = FIX_CSS.replace('</style>', _R24_CSS + '</style>', 1); print('r24 home card css: ok')


# ================= ROUND TWENTY-FIVE =================
_R25_ERR_OLD = """      cap('\u0627\u0644\u0645\u0627\u064a\u0643 \u0645\u0634 \u0634\u063a\u0627\u0644: ' + why + ' \u2014 \u0627\u0633\u062a\u062e\u062f\u0645 \u00ab\u0645\u0641\u064a\u0634 \u0645\u0627\u064a\u0643\u061f \u0627\u0631\u0641\u0639 \u062a\u0633\u062c\u064a\u0644\u00bb \u062a\u062d\u062a');"""
_R25_ERR_NEW = """      /* the engine's raw message is english: never let it into the arabic caption */
      if (/[A-Za-z]{3,}/.test(String(why))) why = '\u0645\u0634 \u0639\u0627\u0631\u0641 \u0623\u0641\u062a\u062d \u0627\u0644\u0645\u0627\u064a\u0643';
      cap('\u0627\u0644\u0645\u0627\u064a\u0643 \u0645\u0634 \u0634\u063a\u0627\u0644: ' + why + ' \u2014 \u0627\u0633\u062a\u062e\u062f\u0645 \u00ab\u0645\u0641\u064a\u0634 \u0645\u0627\u064a\u0643\u061f \u0627\u0631\u0641\u0639 \u062a\u0633\u062c\u064a\u0644\u00bb \u062a\u062d\u062a');"""
if _R25_ERR_OLD in shell:
    shell = shell.replace(_R25_ERR_OLD, _R25_ERR_NEW, 1); print('r25 no latin in caption: ok')
else:
    print('r25 no latin in caption: MISSING')

_R25_COACH_OLD = """  function dlShow() { var b = dlPanel(); if (b) b.classList.add('on'); }"""
_R25_COACH_NEW = """  function dlShow() {
    var b = dlPanel(); if (b) b.classList.add('on');
    var c = document.getElementById('coach'); if (c) c.classList.remove('on');
  }"""
if _R25_COACH_OLD in shell:
    shell = shell.replace(_R25_COACH_OLD, _R25_COACH_NEW, 1); print('r25 coach off the panel: ok')
else:
    print('r25 coach off the panel: MISSING')

_R25_SHOWCOACH_OLD = """    var c = $('#coach'); var mic = $('#btn-mic');
    if (!c || !mic || mem.coached) return;"""
_R25_SHOWCOACH_NEW = """    var c = $('#coach'); var mic = $('#btn-mic');
    if (!c || !mic || mem.coached) return;
    if (ENG.loading || (document.getElementById('dlbox') && document.getElementById('dlbox').classList.contains('on'))) return;"""
if _R25_SHOWCOACH_OLD in shell:
    shell = shell.replace(_R25_SHOWCOACH_OLD, _R25_SHOWCOACH_NEW, 1); print('r25 coach waits for the panel: ok')
else:
    print('r25 coach waits for the panel: MISSING')


# ================= ROUND TWENTY-FIVE b: exact strings from the built shell =================
_R25B_A_OLD = "function dlShow() { if (!DL.userWaiting) return; var b = dlPanel(); if (b) b.classList.add('on'); }"
_R25B_A_NEW = ("function dlShow() { var b = dlPanel(); if (b) b.classList.add('on'); "
               "var c = document.getElementById('coach'); if (c) c.classList.remove('on'); }")
if _R25B_A_OLD in shell:
    shell = shell.replace(_R25B_A_OLD, _R25B_A_NEW, 1); print('r25b coach off the panel: ok')
else:
    print('r25b coach off the panel: MISSING')

import re as _re
_m = _re.search(r"cap\('[^']*' \+ why \+ '[^']*'\);", shell)
if _m:
    shell = shell.replace(_m.group(0),
      "if (/[A-Za-z]{3,}/.test(String(why))) why = '\u0645\u0634 \u0639\u0627\u0631\u0641 \u0623\u0641\u062a\u062d \u0627\u0644\u0645\u0627\u064a\u0643';\n      " + _m.group(0), 1)
    print('r25b no latin in caption: ok')
else:
    print('r25b no latin in caption: MISSING')


# ================= ROUND TWENTY-FIVE c =================
_A25 = "cap('\u0627\u0644\u0645\u0627\u064a\u0643 \u0645\u0634 \u0634\u063a\u0627\u0644: ' + why);"
_B25 = ("if (/[A-Za-z]{3,}/.test(String(why))) why = '\u0645\u0634 \u0639\u0627\u0631\u0641 \u0623\u0641\u062a\u062d \u0627\u0644\u0645\u0627\u064a\u0643';\n      "
        "cap('\u0627\u0644\u0645\u0627\u064a\u0643 \u0645\u0634 \u0634\u063a\u0627\u0644: ' + why + ' \u2014 \u0627\u0633\u062a\u062e\u062f\u0645 \u00ab\u0645\u0641\u064a\u0634 \u0645\u0627\u064a\u0643\u061f \u0627\u0631\u0641\u0639 \u062a\u0633\u062c\u064a\u0644\u00bb \u062a\u062d\u062a');")
if _A25 in shell:
    shell = shell.replace(_A25, _B25, 1); print('r25c no latin in caption: ok')
else:
    print('r25c no latin in caption: MISSING')


# ================= ROUND TWENTY-SIX: the demo row in the real settings markup, and the coach stays off the panel =================
_A26 = """           '<div class="srow"><span class="k">\u0648\u0636\u0639 \u0627\u0644\u0645\u0639\u0644\u0651\u0645"""
_B26 = """           (DEMO_SRC ? '<div class="srow"><span class="k">\u0634\u0648\u0641 \u0627\u0644\u0645\u062b\u0627\u0644</span>' +
             '<button class="ctl" id="btn-demo" style="min-width:84px;height:48px;padding:0 20px;border-radius:24px">\u0634\u063a\u0651\u0644</button></div>' : '') +
           '<div class="srow"><span class="k">\u0648\u0636\u0639 \u0627\u0644\u0645\u0639\u0644\u0651\u0645"""
if _A26 in shell:
    shell = shell.replace(_A26, _B26, 1); print('r26 settings demo row (real markup): ok')
else:
    print('r26 settings demo row (real markup): MISSING')

# dlShow: keep the userWaiting guard, and get the tooltip off the panel
_A26B = "function dlShow() { var b = dlPanel(); if (b) b.classList.add('on'); var c = document.getElementById('coach'); if (c) c.classList.remove('on'); }"
_B26B = ("function dlShow() { if (!DL.userWaiting) return; var b = dlPanel(); if (b) b.classList.add('on'); "
         "var c = document.getElementById('coach'); if (c) c.classList.remove('on'); }")
if _A26B in shell:
    shell = shell.replace(_A26B, _B26B, 1); print('r26 dlShow guard + coach: ok')
else:
    print('r26 dlShow guard + coach: MISSING')


# ================= ROUND TWENTY-SEVEN =================
_A27 = "           (DEMO_SRC ? '<div class=\"srow\">"
_B27 = "           (true ? '<div class=\"srow\">"
if _A27 in shell:
    shell = shell.replace(_A27, _B27, 1); print('r27 demo row unconditional: ok')
else:
    print('r27 demo row unconditional: MISSING')

_A27B = """  function dlFail() {
    dlShow();"""
_B27B = """  function dlFail() {
    var _co = document.getElementById('coach'); if (_co) _co.classList.remove('on');
    dlShow();"""
if _A27B in shell:
    shell = shell.replace(_A27B, _B27B, 1); print('r27 coach off on failure: ok')
else:
    print('r27 coach off on failure: MISSING')

_A27C = """  function dlAsk() {
    DL.userWaiting = true;"""
_B27C = """  function dlAsk() {
    DL.userWaiting = true;
    var _co2 = document.getElementById('coach'); if (_co2) _co2.classList.remove('on');"""
if _A27C in shell:
    shell = shell.replace(_A27C, _B27C, 1); print('r27 coach off on ask: ok')
else:
    print('r27 coach off on ask: MISSING')


# ================= ROUND TWENTY-EIGHT: the coach returns once the panel is gone =================
_A28 = "function dlHide() { if (DL.box) DL.box.classList.remove('on'); }"
_B28 = ("function dlHide() { if (DL.box) DL.box.classList.remove('on'); "
        "try { if (typeof showCoach === 'function' && !mem.coached) setTimeout(showCoach, 400); } catch (e) {} }")
if _A28 in shell:
    shell = shell.replace(_A28, _B28, 1); print('r28 coach returns: ok')
else:
    print('r28 coach returns: MISSING')


# ================= ROUND TWENTY-NINE: count every byte the engine actually pulls =================
_R29_JS = """
  /* the sdk reports progress per stage, so the bar hit 100% with ~37MB still coming down.
     count every byte the engine pulls instead: model, reference and the ort runtime. */
  var DLF = { bytes: 0, total: 61700000, seen: {} }; window.__DLF = DLF;   /* 61.7MB = model 24.87 + ref 8.52 + ort 28.31 + mjs */
  (function () {
    if (window.__dlfWrapped) return;
    window.__dlfWrapped = 1;
    var _f = window.fetch;
    window.fetch = function (u, o) {
      var url = (typeof u === 'string') ? u : ((u && u.url) || '');
      var pr = _f.apply(this, arguments);
      if (!/tilawa\.dev\/v3\//.test(url)) return pr;
      return pr.then(function (res) {
        try {
          var cl = +(res.headers.get('content-length') || 0);
          if (cl && !DLF.seen[url]) { DLF.seen[url] = 1; if (cl > 1000000) DLF.total = Math.max(DLF.total, DLF.bytes + cl); }
          var r2 = res.clone();
          if (r2.body && r2.body.getReader) {
            var rd = r2.body.getReader();
            (function pump() {
              rd.read().then(function (x) {
                if (x.done) return;
                DLF.bytes += (x.value && x.value.length) || 0;
                if (DLF.total < DLF.bytes) DLF.total = DLF.bytes;
                try { dlLive(); } catch (e) {}
                pump();
              }, function () {});
            })();
          } else if (cl) { DLF.bytes += cl; }
        } catch (e) {}
        return res;
      });
    };
  })();
  function dlLive() {
    if (!DL.box || !DL.box.classList.contains('on')) return;
    var mb = function (n) { var v = (n / 1048576).toFixed(1).split('.'); return ar(v[0]) + '\\u066b' + ar(v[1]); };
    var pct = DLF.total ? Math.round(Math.min(1, DLF.bytes / DLF.total) * 100) : 0;
    if (DL.fill) DL.fill.style.width = pct + '%';
    if (DL.sub) DL.sub.textContent = mb(DLF.bytes) + ' \\u0645\\u0646 ' + mb(DLF.total) + ' \\u0645\\u064a\\u062c\\u0627 \\u00b7 ' + ar(pct) + '\\u066a';
  }
"""
_R29_ANCHOR = """  /* ---------------- wiring ---------------- */"""
if _R29_ANCHOR in shell:
    shell = shell.replace(_R29_ANCHOR, _R29_JS + "\n" + _R29_ANCHOR, 1); print('r29 byte counter: ok')
else:
    print('r29 byte counter: MISSING')

# say the size before it starts
_A29 = "if (DL.sub && !DL.total) DL.sub.textContent = '\u0628\u0646\u062c\u0647\u0651\u0632 \u0627\u0644\u0645\u062d\u0631\u0643\u2026';"
_B29 = "if (DL.sub && !DL.total) DL.sub.textContent = '\u0627\u0644\u0645\u062d\u0631\u0643 \u0666\u0662 \u0645\u064a\u062c\u0627\u060c \u0628\u064a\u0646\u0632\u0644 \u0645\u0631\u0629 \u0648\u0627\u062d\u062f\u0629 \u0628\u0633 \u0648\u064a\u0641\u0636\u0644 \u0645\u062d\u0641\u0648\u0638';"
if _A29 in shell:
    shell = shell.replace(_A29, _B29, 1); print('r29 size up front: ok')
else:
    print('r29 size up front: MISSING')


# ================= ROUND THIRTY: the size before it starts, and a caption that fits the hosted case =================
_A30 = r"      cap('\u0627\u0644\u0645\u0627\u064a\u0643 \u0645\u062d\u062a\u0627\u062c \u0627\u0644\u0635\u0641\u062d\u0629 \u062a\u062a\u0641\u062a\u062d \u0645\u0646 \u0645\u0644\u0641 \u0627\u0644\u062a\u0634\u063a\u064a\u0644 \u0627\u0644\u0644\u064a \u062c\u0646\u0628 \u0627\u0644\u0628\u0631\u0646\u0627\u0645\u062c\u060c \u0645\u0634 \u0628\u0627\u0644\u062f\u0628\u0644 \u0643\u0644\u064a\u0643 \u0639\u0644\u0649 \u0627\u0644\u0635\u0641\u062d\u0629');"
_B30 = ("      cap(location.protocol === 'file:'\n"
        "        ? '\u0627\u0644\u0645\u0627\u064a\u0643 \u0645\u062d\u062a\u0627\u062c \u0627\u0644\u0635\u0641\u062d\u0629 \u062a\u062a\u0641\u062a\u062d \u0645\u0646 \u0645\u0644\u0641 \u0627\u0644\u062a\u0634\u063a\u064a\u0644 \u0627\u0644\u0644\u064a \u062c\u0646\u0628 \u0627\u0644\u0628\u0631\u0646\u0627\u0645\u062c\u060c \u0645\u0634 \u0628\u0627\u0644\u062f\u0628\u0644 \u0643\u0644\u064a\u0643 \u0639\u0644\u0649 \u0627\u0644\u0635\u0641\u062d\u0629'\n"
        "        : '\u0627\u0644\u0645\u0627\u064a\u0643 \u0645\u062d\u062a\u0627\u062c \u0644\u064a\u0646\u0643 \u0628\u064a\u0628\u062f\u0623 \u0628\u0640 https \u2014 \u0627\u0641\u062a\u062d \u0627\u0644\u0644\u064a\u0646\u0643 \u0627\u0644\u0644\u064a \u0627\u062a\u0646\u0634\u0631\u060c \u0645\u0634 \u0645\u0644\u0641 \u0639\u0644\u0649 \u0627\u0644\u062c\u0647\u0627\u0632');")
if _A30 in shell:
    shell = shell.replace(_A30, _B30, 1); print('r30 secure-context caption: ok')
else:
    print('r30 secure-context caption: MISSING')

_A30B = r"""      else if (why === 'insecure-context') why = '\u0627\u0642\u0641\u0644 \u0627\u0644\u0635\u0641\u062d\u0629 \u0648\u0627\u0641\u062a\u062d\u0647\u0627 \u0645\u0646 \u0645\u0644\u0641 \u0627\u0644\u062a\u0634\u063a\u064a\u0644 \u0627\u0644\u0644\u064a \u062c\u0646\u0628\u0647\u0627 (start-mac \u0623\u0648 start-windows)';"""
_B30B = ("      else if (why === 'insecure-context') why = (location.protocol === 'file:'\n"
         "        ? '\u0627\u0642\u0641\u0644 \u0627\u0644\u0635\u0641\u062d\u0629 \u0648\u0627\u0641\u062a\u062d\u0647\u0627 \u0645\u0646 \u0645\u0644\u0641 \u0627\u0644\u062a\u0634\u063a\u064a\u0644 \u0627\u0644\u0644\u064a \u062c\u0646\u0628\u0647\u0627'\n"
         "        : '\u0627\u0641\u062a\u062d \u0627\u0644\u0644\u064a\u0646\u0643 \u0627\u0644\u0644\u064a \u0628\u064a\u0628\u062f\u0623 \u0628\u0640 https');")
if _A30B in shell:
    shell = shell.replace(_A30B, _B30B, 1); print('r30 insecure-context reason: ok')
else:
    print('r30 insecure-context reason: MISSING')

# the press-time line carries the size, not a bare "starting"
_A30C = r"if (DL.sub && !DL.total) DL.sub.textContent = '\u0628\u064a\u0628\u062f\u0623 \u0627\u0644\u062a\u0646\u0632\u064a\u0644\u2026';"
_B30C = r"if (DL.sub && !DL.total) DL.sub.textContent = '\u0627\u0644\u0645\u062d\u0631\u0643 \u0666\u0662 \u0645\u064a\u062c\u0627\u060c \u0628\u064a\u0646\u0632\u0644 \u0645\u0631\u0629 \u0648\u0627\u062d\u062f\u0629 \u0628\u0633 \u0648\u064a\u0641\u0636\u0644 \u0645\u062d\u0641\u0648\u0638';"
if _A30C in shell:
    shell = shell.replace(_A30C, _B30C, 1); print('r30 size line at press: ok')
else:
    print('r30 size line at press: MISSING')


# ================= ROUND THIRTY b: ascii-anchored, arabic written plainly =================
import re as _re30
_pat = r"if \(!window\.isSecureContext\) \{\n      cap\('[^']*'\);"
_rep = ("if (!window.isSecureContext) {\n      cap(location.protocol === 'file:'\n"
        "        ? 'المايك محتاج الصفحة تتفتح من ملف التشغيل اللي جنب البرنامج، مش بالدبل كليك على الصفحة'\n"
        "        : 'المايك محتاج لينك بيبدأ بـ https — افتح اللينك اللي اتنشر، مش ملف على الجهاز');")
shell, _n1 = _re30.subn(_pat, _rep, shell, count=1)
print('r30b secure caption:', 'ok' if _n1 else 'MISSING')

_pat2 = r"else if \(why === 'insecure-context'\) why = '[^']*';"
_rep2 = ("else if (why === 'insecure-context') why = (location.protocol === 'file:'\n"
         "        ? 'اقفل الصفحة وافتحها من ملف التشغيل اللي جنبها'\n"
         "        : 'افتح اللينك اللي بيبدأ بـ https');")
shell, _n2 = _re30.subn(_pat2, _rep2, shell, count=1)
print('r30b insecure reason:', 'ok' if _n2 else 'MISSING')

_pat3 = r"if \(DL\.sub && !DL\.total\) DL\.sub\.textContent = '[^']*';"
_rep3 = "if (DL.sub && !DL.total) DL.sub.textContent = 'المحرك ٦٢ ميجا، بينزل مرة واحدة بس ويفضل محفوظ';"
shell, _n3 = _re30.subn(_pat3, _rep3, shell, count=1)
print('r30b size line:', 'ok' if _n3 else 'MISSING')


# ================= ROUND THIRTY c: the press line carries the size =================
import re as _re31
_pat = r"if \(DL\.sub\) DL\.sub\.textContent = '[^']*';"
_rep = "if (DL.sub) DL.sub.textContent = 'المحرك ٦٢ ميجا، بينزل مرة واحدة بس ويفضل محفوظ';"
shell, _n = _re31.subn(_pat, _rep, shell, count=1)
print('r30c size at press:', 'ok' if _n else 'MISSING')

# ================= ROUND THIRTY-ONE: the download panel cannot be dropped again =================
# The panel used to arrive through one exact-string patch (_DL_OLD -> _DL_NEW). A later round
# added a `threads:` line inside getTilawa(), that patch stopped matching, it printed
# "dl panel: MISSING" and the build carried on with the whole block gone — dlAsk() called,
# nothing defined, mic dead. restore() places the block from a stable anchor; verify() refuses
# to write a shell that is missing any of it.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dl_restore
shell, _dl_note = dl_restore.restore(shell)
print('dl panel (round 31):', _dl_note)

out = (proto[:i]
       + '<script>/* Tilawa engine bundle, esbuild IIFE, global TilawaWeb */\n' + bundle + '\n</script>\n'
       + FIX_CSS + shell + proto[j:])

dl_restore.verify(out, 'final html')
open(OUT, 'w', encoding='utf-8').write(out)
print('wrote', OUT, round(os.path.getsize(OUT) / 1048576, 2), 'MB')
