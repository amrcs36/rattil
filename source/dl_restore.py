#!/usr/bin/env python3
"""The download panel: one authoritative definition, one stable anchor, and a gate.

Why this file exists
--------------------
The panel used to be inserted by a single exact-string patch in build.py
(`_DL_OLD` -> `_DL_NEW`). A later round added a `threads:` line inside
`getTilawa()`, so `_DL_OLD` stopped matching. The patch then printed
"dl panel: MISSING" and the build carried on, writing an index.html in which
`dlAsk()` is called from `startListening()` and `fileStart()` while no DL
block, no dlPanel, no dlShow/dlHide/dlFail exist at all. The mic button throws
`ReferenceError: dlAsk is not defined` and the engine never starts.

Two things changed here:
  * the block is inserted from a stable anchor (`function getTilawa() {`)
    instead of from a copy of getTilawa's body, so it cannot go stale again;
  * `verify()` refuses to let a build finish if any of the panel is missing.

Both are idempotent: if a shell already carries the block, restore() does nothing.
"""
import re

# ---------------------------------------------------------------- the block
# This is the end state of rounds 24-30 for the panel: the box, the live byte
# count wiring, the coach hand-off, the "62 mega, once" line at press time.
DL_BLOCK = r"""  /* ---------------- the download panel ----------------
     one place that says the engine is coming down, how much is left, and what it is.
     (round 31: restored from a stable anchor; see dl_restore.py) */
  var DL = { box: null, fill: null, sub: null, btn: null, failed: false,
             userWaiting: false, total: 0, loaded: 0 };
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
      ENG.tilawa = null; ENG.tilawaPending = null; DL.failed = false;
      getTilawa().then(function () { dlHide(); }, function () { dlFail(); });
    });
    return b;
  }
  function dlShow() {
    if (!DL.userWaiting) return;
    var b = dlPanel(); if (b) b.classList.add('on');
    var c = document.getElementById('coach'); if (c) c.classList.remove('on');
  }
  function dlHide() {
    if (DL.box) DL.box.classList.remove('on');
    try { if (typeof showCoach === 'function' && !mem.coached) setTimeout(showCoach, 400); } catch (e) {}
  }
  function dlFail() {
    DL.failed = true;
    if (!DL.userWaiting) return;
    var b = dlPanel(); if (b) b.classList.add('on');
    if (DL.fill) DL.fill.style.width = '0%';
    if (DL.sub) DL.sub.textContent = 'المحرك مش نزل. اتأكد من النت وجرّب تاني.';
    if (DL.btn) DL.btn.style.display = '';
  }
  function dlTick(p) {
    dlShow();
    /* the sdk reports progress per stage, so its own numbers hit 100% with a third of the
       engine still coming down. when the byte counter from round 29 is loaded, it owns the bar. */
    if (window.__DLF) { try { dlLive(); } catch (e) {} return; }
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
  function dlAsk() {
    DL.userWaiting = true;
    var _co2 = document.getElementById('coach'); if (_co2) _co2.classList.remove('on');
    if (DL.failed) { dlFail(); return; }
    if (ENG.tilawa) return;
    var b = dlPanel(); if (b) b.classList.add('on');
    if (DL.sub && !DL.total) DL.sub.textContent = 'المحرك ٦٢ ميجا، بينزل مرة واحدة بس ويفضل محفوظ';
    if (DL.btn) DL.btn.style.display = 'none';
  }
"""

ANCHOR = '  function getTilawa() {'

# the two lines inside getTilawa that make the panel follow the real download
PROG_OLD = re.compile(r"onProgress: function \(p\) \{ cap\('بنزّل المحرك ' \+ Math\.round\(\(p\.fraction \|\| 0\) \* 100\) \+ '٪'\); \}")
PROG_NEW = "onProgress: function (p) { dlTick(p); }"
THEN_OLD = re.compile(
    r"\}\)\.then\(function \(t\) \{ ENG\.tilawa = t; ENG\.tilawaPending = null; return t; \},\s*\n"
    r"\s*function \(e\) \{ ENG\.tilawaPending = null; throw e; \}\);")
THEN_NEW = ("}).then(function (t) { ENG.tilawa = t; ENG.tilawaPending = null; dlHide(); return t; },\n"
            "              function (e) { ENG.tilawaPending = null; dlFail(); throw e; });")

REQUIRED = ['function dlPanel(', 'function dlShow(', 'function dlHide(', 'function dlFail(',
            'function dlTick(', 'function dlAsk(', 'var DL =', 'function getTilawa(']
REQUIRED_CALLS = ['dlAsk();', 'dlTick(p)', 'dlHide();']


def restore(shell):
    """Insert the panel if it is missing. Returns (shell, note). Idempotent."""
    if 'function dlPanel(' in shell and 'function dlAsk(' in shell:
        return shell, 'present'
    note = []
    if ANCHOR not in shell:
        raise SystemExit('dl_restore: no `%s` in the shell — cannot place the panel' % ANCHOR.strip())
    if shell.count(ANCHOR) != 1:
        raise SystemExit('dl_restore: `%s` appears %d times' % (ANCHOR.strip(), shell.count(ANCHOR)))
    if 'function dlPanel(' not in shell:
        shell = shell.replace(ANCHOR, DL_BLOCK + '\n' + ANCHOR, 1)
        note.append('block inserted')
    # make getTilawa drive the panel: sdk progress ticks, hide on ready, fail on error
    shell, n1 = PROG_OLD.subn(PROG_NEW, shell, count=1)
    if n1:
        note.append('onProgress -> dlTick')
    elif 'onProgress: function (p) { dlTick(p); }' not in shell:
        raise SystemExit('dl_restore: getTilawa has an onProgress I do not recognise')
    shell, n2 = THEN_OLD.subn(THEN_NEW, shell, count=1)
    if n2:
        note.append('then -> dlHide/dlFail')
    elif 'dlHide(); return t;' not in shell:
        raise SystemExit('dl_restore: getTilawa has a .then() I do not recognise')
    return shell, ', '.join(note) or 'already wired'


def verify(shell, where='shell'):
    """Refuse to ship a shell where the mic cannot start. Raises SystemExit."""
    missing = [s for s in REQUIRED if s not in shell]
    missing += [s for s in REQUIRED_CALLS if s not in shell]
    if 'var DLF =' in shell and 'function dlLive(' not in shell:
        missing.append('function dlLive(')
    if missing:
        raise SystemExit('BUILD REFUSED (%s): missing %s' % (where, ', '.join(missing)))
    return True
