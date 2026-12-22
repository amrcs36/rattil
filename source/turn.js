  /* ---- the turn: one leaf, finger-driven, shared by swipe and by detection ---- */
  var TURN = { leaf: null, box: null, w: 1, angle: 0, dir: 0, active: false };
  function turnBox() { return document.querySelector('.screen.on .pagebox'); }
  function turnBegin() {
    var box = turnBox();
    if (!box) return false;
    var holder = box.querySelector('.holder');
    var ps = holder && holder.querySelector('.pagescale');
    if (!holder || !ps) return false;
    var leaf = document.createElement('div');
    leaf.className = 'leaf';
    leaf.appendChild(ps.cloneNode(true));
    holder.appendChild(leaf);
    TURN.leaf = leaf; TURN.box = box; TURN.w = box.clientWidth || 1; TURN.active = true; TURN.angle = 0;
    return true;
  }
  function turnSet(a) {
    if (!TURN.leaf) return;
    TURN.angle = a;
    var m = Math.abs(a);
    TURN.leaf.style.transform = 'rotateY(' + a + 'deg)';
    /* the shadow deepens as the leaf lifts, and a cast shadow falls on the page below */
    TURN.leaf.style.setProperty('--sh', String(Math.min(1, m / 65)));
    TURN.leaf.style.setProperty('--cast', String(Math.min(0.6, m / 160)));
    /* past the halfway mark a page shows its back, not readable text */
    TURN.leaf.style.setProperty('--ink', String(m > 88 ? Math.max(0, 1 - (m - 88) / 22) : 1));
  }
  function turnFinish(commit) {
    var leaf = TURN.leaf;
    TURN.leaf = null; TURN.active = false;
    if (!leaf) return;
    var to = commit ? TURN.dir * 180 : 0;
    leaf.style.transition = 'transform .26s cubic-bezier(.2,.7,.3,1)';
    leaf.style.transform = 'rotateY(' + to + 'deg)';
    leaf.style.setProperty('--sh', '0');
    leaf.style.setProperty('--cast', '0');
    leaf.style.setProperty('--ink', '1');
    setTimeout(function () { if (leaf.parentNode) leaf.parentNode.removeChild(leaf); }, 280);
  }
  /* commit the page under the leaf, keeping the recorder alive */
  function turnCommitTo(np) {
    mem.page = np; save();
    drawPage(np);
    if (ENG.running) resetPageOnly(); else resetMemo();
    var nm = (typeof surahNameOfPage === 'function') ? surahNameOfPage(np) : null;
    var mt = $('#memo-title');
    if (mt && nm) mt.textContent = '\u0633\u0648\u0631\u0629 ' + nm + ' \u00b7 \u0635\u0641\u062d\u0629 ' + ar(TURN.from || np);
    var rp0 = $('#reader-pg'); if (rp0) rp0.textContent = ar(TURN.from || np);
  }
