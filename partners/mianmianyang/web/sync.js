/* 桌面端 → 手机同步：每 500ms 把宠物状态交给原生同步服务 */
(function () {
  'use strict';

  var bridge = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.sheep;
  var q = new URLSearchParams(location.search);
  if (!bridge || q.get('remote') === '1') return;

  function publish() {
    var sheep = window.__sheep;
    if (!sheep || !sheep.state) return;
    var s = sheep.state;
    if (!s.needs) return;

    var t = performance.now() - s.loadAt;
    var needT = sheep.needTime ? sheep.needTime(t) : t;
    var n = s.needs;
    var danceMs = sheep.danceMs || 4200;
    var danceRemaining = 0;
    if (s.danceAt != null) {
      var d = t - s.danceAt;
      if (d >= 0 && d < danceMs) danceRemaining = danceMs - d;
    }
    var discoMs = sheep.discoMs || 10000;
    var discoRemaining = 0;
    if (s.discoAt != null) {
      var dd = t - s.discoAt;
      if (dd >= 0 && dd < discoMs) discoRemaining = discoMs - dd;
    }

    var message = null;
    if (s.message && t < s.message.until) {
      message = { text: s.message.text, remaining: Math.max(0, s.message.until - t) };
    }

    var gifts = document.querySelectorAll('.item.gift:not(.gone):not(.open)').length;

    var state = {
      v: 1,
      hunger: n.hungerFraction(needT),
      clean: n.cleanFraction(needT),
      hungry: !!n.hungry,
      dirty: !!n.dirty,
      cleanClicks: n.cleanClicks || 0,
      playRemaining: Math.max(0, s.playUntil - t),
      message: message,
      danceRemaining: Math.round(danceRemaining),
      danceSeq: s.danceSeq || 0,
      discoRemaining: Math.round(discoRemaining),
      discoSeq: s.discoSeq || 0,
      sleeping: !!s.sleeping,
      gifts: gifts,
      toys: s.toysOpened || 0,
      at: Date.now()
    };

    try { bridge.postMessage({ type: 'sync', state: state }); } catch (e) { /* 忽略 */ }
  }

  setInterval(publish, 500);
  publish();
})();
