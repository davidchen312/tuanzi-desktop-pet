/* 手机同步页：轮询电脑状态，发回操作 */
(function () {
  'use strict';

  var dot = document.getElementById('dot');
  var sub = document.getElementById('sub');
  var detail = document.getElementById('detail');
  var flash = document.getElementById('flash');
  var buttons = {
    feed: document.getElementById('btnFeed'),
    clean: document.getElementById('btnClean'),
    pat: document.getElementById('btnPat'),
    play: document.getElementById('btnPlay')
  };

  var state = null;
  var online = false;
  var busy = false;
  var flashTimer = 0;

  function showFlash(text) {
    if (!flash) return;
    flash.textContent = text;
    flash.classList.add('show');
    clearTimeout(flashTimer);
    flashTimer = setTimeout(function () { flash.classList.remove('show'); }, 1600);
  }

  function render() {
    dot.classList.toggle('on', online);
    dot.classList.toggle('off', !online);
    if (!online) {
      sub.textContent = '连接中…（电脑上的绵绵要开着）';
    } else if (state && state.sleeping) {
      sub.textContent = '她睡着了（22:00–08:00）';
    } else if (state && state.playRemaining > 0) {
      sub.textContent = '她想陪你玩！';
    } else if (state && state.hungry) {
      sub.textContent = '她饿了，喂点东西吧';
    } else if (state && state.dirty) {
      sub.textContent = '她脏了，洗个澡吧';
    } else {
      sub.textContent = '状态很好，正在陪你';
    }

    if (state) {
      detail.innerHTML = '<strong>饱食 ' + Math.round((state.hunger || 0) * 100) + '%</strong> · 清洁 '
        + Math.round((state.clean || 0) * 100) + '% · 礼物盒 ' + (state.gifts || 0) + ' · 玩具 ' + (state.toys || 0);
    }

    var asleep = !!(state && state.sleeping);
    buttons.feed.disabled = busy || !online || asleep || !state || !state.hungry;
    buttons.clean.disabled = busy || !online || asleep || !state || !state.dirty;
    buttons.pat.disabled = busy || !online || asleep;
    buttons.play.disabled = busy || !online || asleep;
  }

  function fetchState() {
    fetch('api/state', { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error('http');
      return r.json();
    }).then(function (s) {
      state = s;
      online = true;
      render();
    }).catch(function () {
      online = false;
      render();
    });
  }

  function act(action) {
    if (!online || busy || (state && state.sleeping)) return;
    busy = true;
    render();
    fetch('api/action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: action })
    }).then(function (r) {
      if (!r.ok) throw new Error('http');
      return r.json();
    }).then(function () {
      showFlash('已同步到电脑');
      setTimeout(fetchState, 320);
    }).catch(function () {
      showFlash('没连上电脑，再试试');
      setTimeout(fetchState, 300);
    }).then(function () {
      busy = false;
      render();
    });
  }

  Object.keys(buttons).forEach(function (key) {
    buttons[key].addEventListener('click', function () {
      act(buttons[key].getAttribute('data-action') || key);
    });
  });

  setInterval(fetchState, 700);
  fetchState();
})();

/* 临时布局调试：?debug=1 时输出盒子尺寸 */
(function () {
  if (!new URLSearchParams(location.search).has('debug')) return;
  setTimeout(function () {
    var lines = ['innerWidth=' + window.innerWidth + ' dpr=' + window.devicePixelRatio];
    ['.wrap', '.pet-card', '.pet-card iframe', '.status-card', '.actions', '.actions button', '.foot'].forEach(function (sel) {
      var el = document.querySelector(sel);
      if (!el) return;
      var r = el.getBoundingClientRect();
      lines.push(sel + ' => x=' + Math.round(r.x) + ' w=' + Math.round(r.width) + ' y=' + Math.round(r.y) + ' h=' + Math.round(r.height));
    });
    var pre = document.createElement('pre');
    pre.id = 'debug-layout';
    pre.style.cssText = 'font-size:10px;background:#fff;color:#000;white-space:pre-wrap;';
    pre.textContent = lines.join('\n');
    document.body.appendChild(pre);
  }, 800);
})();
