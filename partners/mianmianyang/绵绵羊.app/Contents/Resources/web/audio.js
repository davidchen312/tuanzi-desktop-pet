/* 绵绵羊 · 声音合成
 * 纯函数式：scheduleBleat / scheduleChirp 只依赖传入的 AudioContext，
 * 因此线上播放和 OfflineAudioContext 验收都能复用同一份代码。
 */
(function (global) {
  'use strict';

  var Ctx = global.AudioContext || global.webkitAudioContext || null;

  function makeNoiseBuffer(ctx, seconds) {
    var len = Math.max(1, Math.floor(ctx.sampleRate * seconds));
    var buf = ctx.createBuffer(1, len, ctx.sampleRate);
    var data = buf.getChannelData(0);
    for (var i = 0; i < len; i++) {
      data[i] = (Math.random() * 2 - 1) * (1 - i / len);
    }
    return buf;
  }

  /* 一声软糯的「咩」：鼻音音头 + 下滑颤音 + /ɛ/ 共振峰 */
  function scheduleBleat(ctx, when, opts) {
    opts = opts || {};
    var level = opts.level == null ? 0.85 : opts.level;
    var pitch = opts.pitch == null ? 1 : opts.pitch;
    var formant = Math.sqrt(pitch);
    var dest = opts.dest || ctx.destination;
    var t0 = Math.max(when == null ? ctx.currentTime + 0.02 : when, ctx.currentTime + 0.005);
    var dur = 0.74;

    /* 总输出：轻微 7.5Hz 振幅颤动，像羊叫 */
    var final = ctx.createGain();
    final.gain.value = level;
    final.connect(dest);
    var trem = ctx.createOscillator();
    trem.type = 'sine';
    trem.frequency.value = 7.5;
    var tremAmt = ctx.createGain();
    tremAmt.gain.value = 0.035;
    trem.connect(tremAmt);
    tremAmt.connect(final.gain);

    /* 颤音 LFO（6.2Hz），让音高有羊味 */
    var lfo = ctx.createOscillator();
    lfo.type = 'sine';
    lfo.frequency.value = 6.2;
    var lfoAmt = ctx.createGain();
    lfoAmt.gain.value = 9; // Hz
    lfo.connect(lfoAmt);

    /* 主振荡器：锯齿波下滑 */
    var osc = ctx.createOscillator();
    osc.type = 'sawtooth';
    osc.frequency.setValueAtTime(390 * pitch, t0);
    osc.frequency.exponentialRampToValueAtTime(318 * pitch, t0 + 0.15);
    osc.frequency.exponentialRampToValueAtTime(262 * pitch, t0 + 0.5);
    osc.frequency.exponentialRampToValueAtTime(236 * pitch, t0 + dur);
    lfoAmt.connect(osc.frequency);

    /* 低八度垫一点厚度 */
    var sub = ctx.createOscillator();
    sub.type = 'triangle';
    sub.frequency.setValueAtTime(196 * pitch, t0);
    sub.frequency.exponentialRampToValueAtTime(160 * pitch, t0 + 0.2);
    sub.frequency.exponentialRampToValueAtTime(120 * pitch, t0 + dur);
    var subGain = ctx.createGain();
    subGain.gain.value = 0.16;

    /* 包络：m 音头轻、元音饱满、尾巴收 */
    var env = ctx.createGain();
    env.gain.setValueAtTime(0, t0);
    env.gain.linearRampToValueAtTime(0.34, t0 + 0.055);
    env.gain.linearRampToValueAtTime(0.30, t0 + 0.42);
    env.gain.linearRampToValueAtTime(0.15, t0 + 0.60);
    env.gain.exponentialRampToValueAtTime(0.001, t0 + dur);

    /* 共振峰：两个带通并联 */
    var f1 = ctx.createBiquadFilter();
    f1.type = 'bandpass';
    f1.frequency.value = 780 * formant;
    f1.Q.value = 1.1;
    var f1g = ctx.createGain();
    f1g.gain.value = 1.0;

    var f2 = ctx.createBiquadFilter();
    f2.type = 'bandpass';
    f2.frequency.value = 1280 * formant;
    f2.Q.value = 2.4;
    var f2g = ctx.createGain();
    f2g.gain.value = 0.5;

    var lp = ctx.createBiquadFilter();
    lp.type = 'lowpass';
    lp.frequency.value = 2500;
    lp.Q.value = 0.6;

    var sum = ctx.createGain();
    sum.gain.value = 1;
    sum.connect(final);

    osc.connect(env);
    sub.connect(subGain);
    subGain.connect(env);
    env.connect(lp);
    lp.connect(f1);
    lp.connect(f2);
    f1.connect(f1g);
    f2.connect(f2g);
    f1g.connect(sum);
    f2g.connect(sum);

    /* m 音头噪声 */
    var noise = ctx.createBufferSource();
    noise.buffer = makeNoiseBuffer(ctx, 0.16);
    var nf = ctx.createBiquadFilter();
    nf.type = 'lowpass';
    nf.frequency.value = 720;
    var ng = ctx.createGain();
    ng.gain.setValueAtTime(0.16, t0);
    ng.gain.exponentialRampToValueAtTime(0.001, t0 + 0.12);
    noise.connect(nf);
    nf.connect(ng);
    ng.connect(sum);

    var stopAt = t0 + dur + 0.05;
    [osc, sub, lfo, trem, noise].forEach(function (n) {
      try { n.start(t0); n.stop(stopAt); } catch (e) { /* 忽略重复 start */ }
    });

    return stopAt;
  }

  /* 肥皂「刷」的一声 */
  function scheduleSwish(ctx, when, opts) {
    opts = opts || {};
    var level = opts.level == null ? 0.4 : opts.level;
    var dest = opts.dest || ctx.destination;
    var t0 = Math.max(when == null ? ctx.currentTime + 0.01 : when, ctx.currentTime + 0.005);
    var dur = 0.2;

    var noise = ctx.createBufferSource();
    noise.buffer = makeNoiseBuffer(ctx, dur);
    var bp = ctx.createBiquadFilter();
    bp.type = 'bandpass';
    bp.frequency.value = 1500;
    bp.Q.value = 0.8;
    var hp = ctx.createBiquadFilter();
    hp.type = 'highpass';
    hp.frequency.value = 600;
    var g = ctx.createGain();
    g.gain.setValueAtTime(0.0001, t0);
    g.gain.linearRampToValueAtTime(level, t0 + 0.03);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);

    noise.connect(bp);
    bp.connect(hp);
    hp.connect(g);
    g.connect(dest);
    noise.start(t0);
    noise.stop(t0 + dur + 0.02);
    return t0 + dur;
  }

  /* 三声「滴滴滴」：饿 / 脏 / 想玩的电脑提示音 */
  function scheduleBeep(ctx, when, opts) {
    opts = opts || {};
    var level = opts.level == null ? 0.5 : opts.level;
    var dest = opts.dest || ctx.destination;
    var t0 = Math.max(when == null ? ctx.currentTime + 0.01 : when, ctx.currentTime + 0.005);
    var out = ctx.createGain();
    out.gain.value = level;
    out.connect(dest);

    var gap = 0.18;
    var dur = 0.1;
    for (var i = 0; i < 3; i++) {
      var t = t0 + i * gap;
      var osc = ctx.createOscillator();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(1180, t);
      var g = ctx.createGain();
      g.gain.setValueAtTime(0.0001, t);
      g.gain.linearRampToValueAtTime(1, t + 0.012);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      osc.connect(g);
      g.connect(out);

      var harm = ctx.createOscillator();
      harm.type = 'triangle';
      harm.frequency.setValueAtTime(2360, t);
      var hg = ctx.createGain();
      hg.gain.value = 0.14;
      harm.connect(hg);
      hg.connect(g);

      osc.start(t);
      harm.start(t);
      osc.stop(t + dur + 0.02);
      harm.stop(t + dur + 0.02);
    }
    return t0 + 2 * gap + dur;
  }

  /* 点击时的小「啾」 */
  function scheduleChirp(ctx, when, opts) {
    opts = opts || {};
    var dest = opts.dest || ctx.destination;
    var t0 = Math.max(when == null ? ctx.currentTime + 0.01 : when, ctx.currentTime + 0.005);
    var out = ctx.createGain();
    out.gain.value = 0.12;
    out.connect(dest);

    [988, 1319].forEach(function (f, i) {
      var t = t0 + i * 0.075;
      var o = ctx.createOscillator();
      o.type = 'sine';
      o.frequency.setValueAtTime(f, t);
      var g = ctx.createGain();
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(1, t + 0.012);
      g.gain.exponentialRampToValueAtTime(0.001, t + 0.13);
      o.connect(g);
      g.connect(out);
      o.start(t);
      o.stop(t + 0.15);
    });
    return t0 + 0.2;
  }

  /* 才艺表演的小旋律：三角波 + 轻巧的八度泛音 */
  function scheduleTune(ctx, when, opts) {
    opts = opts || {};
    var dest = opts.dest || ctx.destination;
    var level = opts.level == null ? 0.13 : opts.level;
    var t = Math.max(when == null ? ctx.currentTime + 0.02 : when, ctx.currentTime + 0.005);
    var out = ctx.createGain();
    out.gain.value = level;
    out.connect(dest);
    var notes = [523.25, 659.25, 783.99, 1046.50, 987.77, 783.99, 659.25, 587.33,
                 523.25, 659.25, 783.99, 880.00, 1046.50, 783.99, 659.25, 523.25];
    for (var i = 0; i < notes.length; i++) {
      var at = t + i * 0.24;
      var osc = ctx.createOscillator();
      osc.type = 'triangle';
      osc.frequency.value = notes[i];
      var g = ctx.createGain();
      g.gain.setValueAtTime(0.0001, at);
      g.gain.linearRampToValueAtTime(1, at + 0.025);
      g.gain.exponentialRampToValueAtTime(0.0001, at + 0.22);
      osc.connect(g);
      g.connect(out);
      osc.start(at);
      osc.stop(at + 0.25);

      var harm = ctx.createOscillator();
      harm.type = 'sine';
      harm.frequency.value = notes[i] * 2;
      var hg = ctx.createGain();
      hg.gain.setValueAtTime(0.0001, at);
      hg.gain.linearRampToValueAtTime(0.18, at + 0.02);
      hg.gain.exponentialRampToValueAtTime(0.0001, at + 0.16);
      harm.connect(hg);
      hg.connect(out);
      harm.start(at);
      harm.stop(at + 0.18);
    }
    return t + notes.length * 0.24;
  }

  global.SheepAudio = {
    supported: !!Ctx,
    AudioContext: Ctx,
    scheduleBleat: scheduleBleat,
    scheduleChirp: scheduleChirp,
    scheduleSwish: scheduleSwish,
    scheduleBeep: scheduleBeep,
    scheduleTune: scheduleTune
  };
})(typeof window !== 'undefined' ? window : globalThis);
