/* 绵绵羊 · 动画、需求与互动
 * 单一时钟渲染：所有姿态由 render(t) 计算，因此实时播放和 ?t= 定格截图完全一致。
 * 需求（饿 / 脏 / 想玩）由 needs.js 的纯状态机驱动。
 */
(function () {
  'use strict';

  var Audio = window.SheepAudio;
  var Needs = window.SheepNeeds && window.SheepNeeds.Needs;
  var q = new URLSearchParams(location.search);
  var bridge = (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.sheep) || null;
  var nativeMode = !!bridge;
  var freezeSec = q.has('t') ? parseFloat(q.get('t')) : null;
  var freezeT = freezeSec === null || isNaN(freezeSec) ? null : Math.max(0, freezeSec * 1000);
  var pose = q.get('pose') || null;
  var remoteMode = q.get('remote') === '1';
  var sleepEnabled = q.get('sleep') !== '0';
  var staticMode = freezeT !== null || !!pose;
  var speed = Math.max(1, parseFloat(q.get('speed')) || 1);
  var disablePlay = q.get('play') === '0';
  if (q.get('bg') === '1' || (q.get('bg') !== '0' && !nativeMode)) {
    document.body.classList.add('browser');
  }
  (q.get('hide') || '').split(',').forEach(function (id) {
    var node = document.getElementById(id);
    if (node) node.style.display = 'none';
  });

  var CYCLE = 8000;
  var FIRST = 2000;
  var STRETCH_MS = 1900;
  var BLINK_MS = 420;
  var DANCE_MS = 4200;
  var DISCO_MS = 10000;
  var CLONE_MS = 10000;
  var VISIT_TIMEOUT = 6000;
  var TALENT_MS = 12000;
  var BEEP_REPEAT = 30000;
  var CRY_GAP = 4200;
  var HUNGRY_LEAD = 2000;

  var el = {
    stage: document.getElementById('stage'),
    petSvg: document.getElementById('petSvg'),
    pet: document.getElementById('pet'),
    body: document.getElementById('body'),
    petScene: document.getElementById('petScene'),
    cloneLayer: document.getElementById('cloneLayer'),
    head: document.getElementById('head'),
    earL: document.getElementById('earL'),
    earR: document.getElementById('earR'),
    eyeL: document.getElementById('eyeL'),
    eyeR: document.getElementById('eyeR'),
    lidL: document.querySelector('#eyeL .lid'),
    lidR: document.querySelector('#eyeR .lid'),
    lashL: document.querySelector('#eyeL .lash'),
    lashR: document.querySelector('#eyeR .lash'),
    mouthLine: document.getElementById('mouthLine'),
    mouthOpen: document.getElementById('mouthOpen'),
    blushes: document.getElementById('blushes'),
    legFL: document.getElementById('legFrontL'),
    legFR: document.getElementById('legFrontR'),
    legBL: document.getElementById('legBackL'),
    legBR: document.getElementById('legBackR'),
    tail: document.getElementById('tail'),
    mangoA: document.getElementById('mangoA'),
    mangoB: document.getElementById('mangoB'),
    mangoC: document.getElementById('mangoC'),
    dirt: document.getElementById('dirt'),
    faceBase: document.getElementById('faceBase'),
    facePurple: document.getElementById('facePurple'),
    faceRed: document.getElementById('faceRed'),
    sunglasses: document.getElementById('sunglasses'),
    discoLights: document.getElementById('discoLights'),
    teaCup: document.getElementById('teaCup'),
    teaCupShake: document.getElementById('teaCupShake'),
    items: document.getElementById('items'),
    bubble: document.getElementById('bubble'),
    bubbleText: document.getElementById('bubbleText'),
    bubbleClone: document.getElementById('bubbleClone'),
    bubbleCloneText: document.getElementById('bubbleCloneText'),
    hearts: document.getElementById('hearts'),
    hint: document.getElementById('soundHint'),
    statusBar: document.getElementById('statusBar'),
    hungerFill: document.getElementById('hungerFill'),
    cleanFill: document.getElementById('cleanFill'),
    cleanPips: document.getElementById('cleanPips')
  };

  var MANGO_BASE = {
    A: { x: 163, y: 158 },
    B: { x: 197, y: 155 },
    C: { x: 182, y: 130 }
  };

  var state = {
    loadAt: performance.now(),
    muted: q.get('mute') === '1',
    ctx: null,
    needs: null,
    stretchAt: -1,
    nextStretch: FIRST,
    patStart: -1,
    blinkStart: -1,
    blinkNext: 2600 + Math.random() * 2200,
    twitchStart: -1,
    twitchNext: 4200 + Math.random() * 2600,
    tailNext: 3200 + Math.random() * 2600,
    tailStart: -1,
    message: null,
    bubbleText: '',
    bubbleOn: false,
    nextCryAt: 0,
    cryAt: -1,
    playUntil: 0,
    playGiftGiven: false,
    danceAt: null,
    discoAt: null,
    discoSeq: 0,
    remoteDiscoSeq: 0,
    discoVisible: false,
    cloneScene: false,
    cloneStart: 0,
    cloneSeq: 0,
    cloneHearts: false,
    visitActive: false,
    visitStart: 0,
    visitRemote: null,
    visitName: '',
    visitLastAt: 0,
    visitBubbleUntil: 0,
    visitHearts: false,
    talentAt: null,
    talentSeq: 0,
    talentTea: false,
    talentTune: false,
    sleeping: false,
    sleepStart: 0,
    sleepOffset: 0,
    sleepForced: false,
    sleepDemoUntil: 0,
    nextSleepCheck: 0,
    mangoOffer: null,
    mangoTimer: 0,
    mangoHidden: false,
    walking: false,
    walkStart: 0,
    walkFacing: 1,
    danceSeq: 0,
    toysOpened: 0,
    remoteDanceSeq: 0,
    alertCount: 0,
    lastAlertAt: -1e9,
    nextHungryBeepAt: 0,
    nextDirtyBeepAt: 0,
    faceTint: '',
    drag: null,
    lastRubPoint: null,
    dirtOn: null,
    hintShown: false,
    frame: 0
  };

  function post(msg) {
    if (!bridge) return;
    try { bridge.postMessage(msg); } catch (e) { /* 忽略 */ }
  }

  function round(n) { return Math.round(n * 1000) / 1000; }
  function setT(node, s) { if (node) node.setAttribute('transform', s); }
  function smooth(x) {
    x = x < 0 ? 0 : x > 1 ? 1 : x;
    return x * x * (3 - 2 * x);
  }
  function interp(t, keys) {
    if (t <= keys[0][0]) return keys[0][1];
    for (var i = 0; i < keys.length - 1; i++) {
      var a = keys[i], b = keys[i + 1];
      if (t <= b[0]) {
        var span = b[0] - a[0] || 1;
        return a[1] + (b[1] - a[1]) * smooth((t - a[0]) / span);
      }
    }
    return keys[keys.length - 1][1];
  }
  function nowT() { return performance.now() - state.loadAt; }

  function needTime(t) {
    if (state.sleeping) return state.sleepStart - state.sleepOffset;
    return t - state.sleepOffset;
  }

  /* ---------------- 作息：22:00 睡觉，08:00 起床 ---------------- */
  function inSleepWindow() {
    var d = new Date();
    var minutes = d.getHours() * 60 + d.getMinutes();
    return minutes >= 22 * 60 || minutes < 8 * 60;
  }

  function enterSleep(t, silent, forced) {
    if (state.sleeping) return;
    state.sleeping = true;
    state.sleepStart = t;
    state.sleepForced = !!forced;
    state.sleepDemoUntil = 0;
    state.nextSleepCheck = t + 1000;
    state.stretchAt = -1;
    state.danceAt = null;
    state.walking = false;
    state.walkFacing = 1;
    state.discoAt = null;
    state.talentAt = null;
    state.talentTea = false;
    state.talentTune = false;
    state.nextStretch = t + 6000;
    if (!silent) showMessage('晚安～', 2200, 9);
    post({ type: 'sleep', active: true });
    updateStatusBar(needTime(t));
  }

  function wakeUp(t, silent) {
    if (!state.sleeping) return;
    var duration = Math.max(0, t - state.sleepStart);
    state.sleepOffset += duration;
    state.sleeping = false;
    state.sleepForced = false;
    state.sleepDemoUntil = 0;
    state.nextSleepCheck = t + 1000;
    state.nextStretch = t + 1200;
    if (!silent) showMessage('早安～', 2200, 9);
    post({ type: 'sleep', active: false });
    if (state.needs) state.needs.update(needTime(t));
    updateStatusBar(needTime(t));
  }

  function checkSleep(t, force, silent) {
    if (!sleepEnabled || staticMode || remoteMode) return;
    if (state.sleepForced) return;
    if (!force && t < state.nextSleepCheck) return;
    state.nextSleepCheck = t + 1000;
    var should = inSleepWindow();
    if (should && !state.sleeping) enterSleep(t, silent !== false, false);
    else if (!should && state.sleeping) wakeUp(t, silent !== false);
  }

  /* ---------------- 姿态 ---------------- */
  function stretchPose(dt) {
    return {
      lift: interp(dt, [[0, 0], [140, -1.5], [360, -5], [1050, -5], [1300, 1.4], [1650, 0], [1900, 0]]),
      sy: interp(dt, [[0, 1], [140, 0.955], [360, 1.06], [1050, 1.05], [1300, 0.988], [1650, 1], [1900, 1]]),
      sx: interp(dt, [[0, 1], [140, 1.045], [360, 0.965], [1050, 0.975], [1300, 1.01], [1650, 1], [1900, 1]]),
      headRot: interp(dt, [[0, 0], [160, 3], [380, -7], [1050, -7], [1320, 2], [1680, 0], [1900, 0]]),
      headLift: interp(dt, [[0, 0], [160, 2], [380, -8], [1050, -8], [1320, 1], [1680, 0], [1900, 0]]),
      frontL: interp(dt, [[0, 0], [160, 5], [380, -13], [1050, -13], [1340, 5], [1680, 0], [1900, 0]]),
      frontR: interp(dt, [[0, 0], [160, 4], [380, -8], [1050, -8], [1340, 4], [1680, 0], [1900, 0]]),
      squint: interp(dt, [[0, 0], [300, 0], [480, 0.82], [1000, 0.82], [1180, 0], [1900, 0]]),
      mouth: interp(dt, [[0, 0], [280, 0], [420, 1], [1000, 1], [1160, 0], [1900, 0]]),
      earRot: interp(dt, [[0, 0], [200, 0], [400, 9], [1000, 9], [1300, 0], [1900, 0]]),
      mangoBob: interp(dt, [[0, 0], [300, 0], [480, 4], [720, -2], [980, 0.5], [1200, 0], [1900, 0]]),
      tail: interp(dt, [[0, 0], [400, -9], [700, 9], [1000, -6], [1300, 0], [1900, 0]])
    };
  }

  var ZERO = {
    lift: 0, sy: 1, sx: 1, headRot: 0, headLift: 0, frontL: 0, frontR: 0,
    squint: 0, mouth: 0, earRot: 0, mangoBob: 0, tail: 0
  };

  function patPose(dt) {
    return {
      hop: interp(dt, [[0, 0], [90, -9], [180, 1.5], [270, -3], [380, 0], [800, 0]]),
      squint: interp(dt, [[0, 0], [60, 0.55], [300, 0.45], [520, 0], [800, 0]]),
      blush: interp(dt, [[0, 0], [80, 1], [380, 1], [720, 0], [900, 0]]),
      perk: interp(dt, [[0, 0], [70, -7], [240, -4], [480, 0], [900, 0]]),
      mango: interp(dt, [[0, 0], [70, -3], [150, 1.5], [260, 0], [800, 0]])
    };
  }

  var PAT_ZERO = { hop: 0, squint: 0, blush: 0, perk: 0, mango: 0 };

  function bump(d, start, dur) {
    var u = (d - start) / dur;
    if (u <= 0 || u >= 1) return 0;
    return Math.sin(u * Math.PI);
  }

  /* 散步：窗口移动时在窗口里迈腿 */
  function walkPose(d) {
    var phase = d / 560;
    var s = Math.sin(phase * Math.PI * 2);
    var s2 = Math.sin(phase * Math.PI * 2 + Math.PI);
    return {
      bob: Math.abs(s) * 1.6,
      frontL: 15 * s,
      frontR: 15 * s2,
      backL: 11 * s2,
      backR: 11 * s,
      headTilt: 1.4 * s,
      ear: 3.2 * s,
      tail: Math.sin(phase * Math.PI * 2 + 0.6) * 5,
      facing: state.walkFacing || 1
    };
  }

  /* 迪斯科：左右摇摆 + 前脚点地 + 头顶彩灯 */
  function discoPose(d) {
    var beat = d / 500;
    var s = Math.sin(beat * Math.PI * 2);
    var s2 = Math.sin(beat * Math.PI * 2 + Math.PI);
    var point = Math.max(0, Math.sin((d / 2000) * Math.PI * 2));
    return {
      x: Math.sin(d / 700) * 5,
      bob: Math.abs(s) * 2,
      bodyLean: Math.sin(d / 700) * 5,
      headTilt: -Math.sin(d / 700) * 8,
      frontL: 24 * s + 22 * point,
      frontR: 24 * s2 - 12 * point,
      backL: 12 * s2,
      backR: 12 * s,
      ear: 6 * s,
      tail: Math.sin(d / 200) * 8,
      happy: 0.15
    };
  }

  /* 点击分身：两只迷你绵绵先打招呼，再抱一下 */
  function clonePose(d) {
    var hugIn = smooth(Math.max(0, Math.min(1, (d - 3200) / 1100)));
    var hugOut = smooth(Math.max(0, Math.min(1, (d - 7600) / 1000)));
    var hug = hugIn * (1 - hugOut);
    var sway = Math.sin(d / 520) * 0.7;
    return {
      hug: hug,
      mainX: 28 * hug,
      cloneX: -28 * hug,
      mainLean: 5 * hug + sway,
      cloneLean: -5 * hug - sway,
      opacity: Math.min(1, d / 350) * (1 - smooth(Math.max(0, Math.min(1, (d - 9200) / 700))))
    };
  }

  /* 串门：朋友的小羊来家里，两只先打招呼，再靠近抱一下 */
  function talentPose(d) {
    function clamp01(v) { return Math.max(0, Math.min(1, v)); }
    var behind = smooth(clamp01((d - 120) / 600)) * (1 - smooth(clamp01((d - 7000) / 500)));
    var stand = smooth(clamp01((d - 1700) / 800)) * (1 - smooth(clamp01((d - 11200) / 500)));
    var hipIn = smooth(clamp01((d - 3400) / 350)) * (1 - smooth(clamp01((d - 5500) / 350)));
    var hip = Math.sin((d - 3400) / 220) * 9 * hipIn;
    var jumpIn = smooth(clamp01((d - 5400) / 250)) * (1 - smooth(clamp01((d - 7200) / 250)));
    var jump = Math.abs(Math.sin((d - 5400) / 160)) * 24 * jumpIn;
    var tea = smooth(clamp01((d - 7100) / 500)) * (1 - smooth(clamp01((d - 11000) / 600)));
    var armBehind = behind * (1 - tea);
    var armTea = tea;
    var frontL = -55 * armBehind - 18 * armTea + Math.sin(d / 180) * 3;
    var frontR = -55 * armBehind - 18 * armTea + Math.sin(d / 180 + 1.1) * 3;
    var frontLift = -78 * armBehind - 62 * armTea + Math.sin(d / 210) * 2;
    var x = Math.sin(d / 600) * 4 + (jumpIn ? Math.sin((d - 5400) / 300) * 8 : 0);
    return {
      x: x,
      hop: jump,
      stand: -10 * stand,
      hip: hip,
      headTilt: -4 * stand + Math.sin(d / 500) * 2,
      headLift: 4 * stand,
      frontL: frontL,
      frontR: frontR,
      frontLift: frontLift,
      backL: -4 * stand + Math.sin(d / 160 + 1) * 2 * jumpIn,
      backR: -4 * stand + Math.sin(d / 160) * 2 * jumpIn,
      ear: 5 * Math.sin(d / 250),
      tail: Math.sin(d / 120) * 8,
      tea: tea,
      teaShake: Math.sin(d / 80) * 7 * tea,
      happy: 0.2 + 0.2 * stand
    };
  }

  function visitPose(d) {
    var hugIn = smooth(Math.max(0, Math.min(1, (d - 2600) / 1100)));
    var hugOut = smooth(Math.max(0, Math.min(1, (d - 6200) / 1000)));
    var hug = hugIn * (1 - hugOut);
    return {
      hug: hug,
      mainX: 24 * hug,
      visitorX: -24 * hug,
      mainLean: 4 * hug,
      visitorLean: -4 * hug
    };
  }

  /* 开心舞：跳两下 → 转一圈 → 前脚抬两下 → 后脚抬两下 */
  function dancePose(d) {
    var jump = -14 * bump(d, 60, 240)
             - 14 * bump(d, 340, 240)
             - 5 * bump(d, 700, 950);
    var spinX = 1;
    if (d > 700 && d < 1650) {
      var u = (d - 700) / 950;
      spinX = Math.cos(u * Math.PI * 2); // 1 → 0 → -1 → 0 → 1，一圈
    }
    var front = 28 * (bump(d, 1700, 420) + bump(d, 2200, 420));
    var back = 24 * (bump(d, 2700, 420) + bump(d, 3200, 420));
    var lean = -2.6 * bump(d, 1700, 1000) + 2.2 * bump(d, 2700, 1000);
    var headTilt = -4 * bump(d, 1700, 1000) + 3 * bump(d, 2700, 1000);
    var headLift = -3 * bump(d, 700, 950);
    var ear = 7 * (bump(d, 60, 240) + bump(d, 340, 240));
    return {
      jump: jump,
      spinX: spinX,
      front: front,
      back: back,
      bodyLean: lean,
      headTilt: headTilt,
      headLift: headLift,
      ear: ear,
      tail: Math.sin(d / 110) * 8,
      happy: 0.3
    };
  }

  function blinkFactor(t) {
    if (staticMode || state.blinkStart < 0) return 0;
    return interp(t - state.blinkStart, [[0, 0], [75, 1], [220, 1], [360, 0], [BLINK_MS, 0]]);
  }

  function twitchFactor(t) {
    if (staticMode || state.twitchStart < 0) return 0;
    return interp(t - state.twitchStart, [[0, 0], [70, 1], [190, 1], [330, 0], [420, 0]]);
  }

  function tailWag(t) {
    if (staticMode || state.tailStart < 0) return 0;
    var d = t - state.tailStart;
    if (d < 0 || d > 900) return 0;
    return Math.sin(d / 900 * Math.PI * 3) * (1 - d / 900) * 6;
  }

  function setBubble(text) {
    if (!el.bubble || !el.bubbleText) return;
    var want = !!text;
    if (want === state.bubbleOn && (!want || text === state.bubbleText)) return;

    if (want) {
      if (text !== state.bubbleText) {
        el.bubbleText.textContent = text;
        el.bubble.classList.remove('show');
        void el.bubble.offsetWidth;
        el.bubble.classList.add('show');
      } else {
        el.bubble.classList.add('show');
      }
      state.bubbleText = text;
      state.bubbleOn = true;
    } else {
      el.bubble.classList.remove('show');
      state.bubbleText = '';
      state.bubbleOn = false;
    }
  }

  function applyFaceTint(kind) {
    if (state.faceTint === kind) return;
    state.faceTint = kind;
    if (el.facePurple) el.facePurple.style.opacity = kind === 'purple' ? '0.8' : '0';
    if (el.faceRed) el.faceRed.style.opacity = kind === 'red' ? '0.8' : '0';
    document.body.classList.toggle('face-purple', kind === 'purple');
    document.body.classList.toggle('face-red', kind === 'red');
  }

  function render(t) {
    var needs = state.needs || { hungry: false, dirty: false };
    var sleeping = !!state.sleeping;
    var hungry = !!needs.hungry;
    var dirty = !!needs.dirty;
    var br = Math.sin((t / 3400) * Math.PI * 2);
    var discoDt = state.discoAt == null ? -1 : t - state.discoAt;
    var disco = (discoDt >= 0 && discoDt <= DISCO_MS) ? discoPose(discoDt) : null;
    var cloneT = state.cloneScene ? t - state.cloneStart : -1;
    var clone = cloneT >= 0 ? clonePose(cloneT) : null;
    var visitT = state.visitActive ? t - state.visitStart : -1;
    var visit = visitT >= 0 ? visitPose(visitT) : null;
    var talentT = state.talentAt == null ? -1 : t - state.talentAt;
    var talent = (talentT >= 0 && talentT <= TALENT_MS) ? talentPose(talentT) : null;
    var danceDt = state.danceAt == null ? -1 : t - state.danceAt;
    var dance = (danceDt >= 0 && danceDt <= DANCE_MS && !disco && !clone) ? dancePose(danceDt) : null;
    var walkDt = state.walking ? t - state.walkStart : -1;
    var walk = (walkDt >= 0 && !dance && !disco && !clone) ? walkPose(walkDt) : null;
    var stretchDt = state.stretchAt >= 0 ? t - state.stretchAt : -1;
    var p = (!dance && !walk && !disco && !clone && !visit && !talent && !sleeping && stretchDt >= 0 && stretchDt <= STRETCH_MS) ? stretchPose(stretchDt) : ZERO;
    var patDt = state.patStart >= 0 ? t - state.patStart : -1;
    var pat = (patDt >= 0 && patDt <= 900) ? patPose(patDt) : PAT_ZERO;
    var blink = blinkFactor(t);
    var twitch = twitchFactor(t);
    var bob = br * 1.1;
    var sleepBob = sleeping ? Math.sin(t / 2600) * 0.8 : 0;
    document.body.classList.toggle('sleeping', sleeping);

    /* 饿的时候稍微耷拉一点，肚子还咕噜咕噜 */
    var slump = hungry ? 0.988 : 1;
    var rumble = hungry ? Math.sin(t / 260) * 0.004 : 0;

    var petX = sleeping ? 0 : (talent ? talent.x : (disco ? disco.x : 0));
    var petY = bob + pat.hop + (dance ? dance.jump : 0) + (walk ? walk.bob : 0) + (disco ? disco.bob : 0) + (sleeping ? 6 + sleepBob : 0) + (talent ? talent.hop : 0);
    var petTransform;
    if (talent) {
      petTransform = 'translate(' + round(petX) + ' ' + round(petY) + ') translate(175 260) rotate(' + round(talent.stand) + ') translate(-175 -260)';
    } else {
      petTransform = 'translate(' + round(petX) + ' ' + round(petY) + ')';
    }
    var face = 1;
    if (dance) face *= dance.spinX;
    if (walk) face *= walk.facing;
    if (face !== 1) {
      petTransform += ' translate(130 200) scale(' + round(face) + ' 1) translate(-130 -200)';
    }
    setT(el.pet, petTransform);

    if (visit) {
      setT(el.petScene,
        'translate(' + round(-55 + visit.mainX) + ' 20) translate(130 260) scale(-0.5 0.5) rotate(' + round(visit.mainLean) + ') translate(-130 -260)');
      if (el.cloneLayer) {
        el.cloneLayer.style.opacity = '1';
        setT(el.cloneLayer,
          'translate(' + round(55 + visit.visitorX) + ' 20) translate(130 260) scale(0.5 0.5) rotate(' + round(visit.visitorLean) + ') translate(-130 -260)');
      }
      if (!state.visitHearts && visitT >= 2800) {
        state.visitHearts = true;
        var vr = el.stage.getBoundingClientRect();
        spawnAt('♥', vr.left + vr.width / 2, vr.top + vr.height * 0.6, 4);
        playChirp();
      }
      if (el.bubbleClone) el.bubbleClone.classList.toggle('show', t < state.visitBubbleUntil);
    } else if (clone) {
      setT(el.petScene,
        'translate(' + round(-55 + clone.mainX) + ' 20) translate(130 260) scale(-0.5 0.5) rotate(' + round(clone.mainLean) + ') translate(-130 -260)');
      if (el.cloneLayer) {
        el.cloneLayer.style.opacity = String(round(clone.opacity));
        setT(el.cloneLayer,
          'translate(' + round(55 + clone.cloneX) + ' 20) translate(130 260) scale(0.5 0.5) rotate(' + round(clone.cloneLean) + ') translate(-130 -260)');
      }
      if (!state.cloneHearts && cloneT >= 4200) {
        state.cloneHearts = true;
        var hr = el.stage.getBoundingClientRect();
        spawnAt('♥', hr.left + hr.width / 2, hr.top + hr.height * 0.6, 4);
        playChirp();
      }
      if (el.bubbleClone) el.bubbleClone.classList.toggle('show', cloneT < 3500);
    } else {
      setT(el.petScene, 'translate(0 0)');
      if (el.bubbleClone) el.bubbleClone.classList.remove('show');
    }

    var sy = p.sy * (1 + br * 0.01) * slump;
    var sx = p.sx * (1 - br * 0.006) + rumble;
    setT(el.body,
      'translate(135 248) rotate(' + round(disco ? disco.bodyLean : (dance ? dance.bodyLean : (walk ? walk.facing * 1.2 : 0))) + ') scale(' + round(sx) + ' ' + round(sy) + ') translate(-135 -248) ' +
      'translate(0 ' + round(p.lift) + ')');

    var headRot = p.headRot + br * 0.6 + (hungry ? 2.2 : 0) + (dance ? dance.headTilt : 0) + (walk ? walk.headTilt : 0) + (disco ? disco.headTilt : 0);
    var headLift = p.headLift + bob * 0.4 + (hungry ? 1.6 : 0) + (dance ? dance.headLift : 0);
    setT(el.head,
      'translate(102 168) rotate(' + round(headRot) + ') translate(-102 -168) ' +
      'translate(0 ' + round(headLift) + ')');

    setT(el.earL, 'rotate(' + round(-24 - p.earRot * 0.6 + twitch * -7 + pat.perk - (dance ? dance.ear : 0) - (walk ? walk.ear : 0) - (disco ? disco.ear : 0) - (sleeping ? 8 : 0) - (talent ? talent.ear : 0)) + ' 54 112)');
    setT(el.earR, 'rotate(' + round(24 + p.earRot * 0.6 + twitch * 7 - pat.perk + (dance ? dance.ear : 0) + (walk ? walk.ear : 0) + (disco ? disco.ear : 0) + (sleeping ? 8 : 0) + (talent ? talent.ear : 0)) + ' 150 110)');

    var frontL = p.frontL + (dance ? dance.front : 0) + (walk ? walk.frontL : 0) + (disco ? disco.frontL : 0) + (sleeping ? 10 : 0) + (talent ? talent.frontL : 0);
    var frontR = p.frontR + (dance ? dance.front : 0) + (walk ? walk.frontR : 0) + (disco ? disco.frontR : 0) + (sleeping ? 10 : 0) + (talent ? talent.frontR : 0);
    setT(el.legFL, 'translate(97 232) rotate(' + round(frontL) + ') translate(-97 -232) translate(0 ' + round(p.lift * 0.08 + (talent ? talent.frontLift : 0)) + ')');
    setT(el.legFR, 'translate(122 236) rotate(' + round(frontR) + ') translate(-122 -236) translate(0 ' + round(p.lift * 0.08 + (talent ? talent.frontLift : 0)) + ')');
    setT(el.legBL, 'rotate(' + round(p.frontL * -0.18 + (dance ? dance.back : 0) + (walk ? walk.backL : 0) + (disco ? disco.backL : 0) - (sleeping ? 6 : 0) + (talent ? talent.backL : 0)) + ' 162 230)');
    setT(el.legBR, 'rotate(' + round(p.frontR * -0.18 + (dance ? dance.back : 0) + (walk ? walk.backR : 0) + (disco ? disco.backR : 0) - (sleeping ? 6 : 0) + (talent ? talent.backR : 0)) + ' 188 232)');

    var wag = p.tail + tailWag(t) + Math.sin(t / 1100) * 1.2 + (dance ? dance.tail : 0) + (walk ? walk.tail : 0) + (disco ? disco.tail : 0) + (talent ? talent.tail : 0);
    setT(el.tail, 'rotate(' + round(wag) + ' 210 196)');

    var mangoDance = dance ? Math.sin(danceDt / 150) * 1.2 : (disco ? Math.sin(discoDt / 150) * 1.4 : 0);
    setT(el.mangoA, 'translate(' + MANGO_BASE.A.x + ' ' + round(MANGO_BASE.A.y + p.mangoBob * 0.85 + pat.mango + mangoDance) + ')');
    setT(el.mangoB, 'translate(' + MANGO_BASE.B.x + ' ' + round(MANGO_BASE.B.y + p.mangoBob * 1.0 + pat.mango + mangoDance) + ')');
    setT(el.mangoC, 'translate(' + MANGO_BASE.C.x + ' ' + round(MANGO_BASE.C.y + p.mangoBob * 1.15 + pat.mango * 0.8 + mangoDance) + ')');

    /* 眼睛：眯眼 + 眨眼 + 饿了没精神 */
    var squint = Math.min(1, p.squint + pat.squint + (hungry ? 0.26 : 0) + (dance ? dance.happy : 0) + (disco ? disco.happy : 0) + (sleeping ? 1 : 0) + (talent ? talent.happy : 0));
    var eyeScale = Math.max(0.12, 1 - 0.8 * squint);
    setT(el.eyeL, 'translate(84 114) scale(1 ' + round(eyeScale) + ') translate(-84 -114)');
    setT(el.eyeR, 'translate(124 114) scale(1 ' + round(eyeScale) + ') translate(-124 -114)');
    var sleepBlink = sleeping ? 1 : blink;
    var lidOffset = -30 * (1 - sleepBlink);
    setT(el.lidL, 'translate(0 ' + round(lidOffset) + ')');
    setT(el.lidR, 'translate(0 ' + round(lidOffset) + ')');
    if (el.lashL) el.lashL.setAttribute('opacity', round(sleepBlink > 0.35 ? Math.min(1, (sleepBlink - 0.35) * 2.2) : 0));
    if (el.lashR) el.lashR.setAttribute('opacity', round(sleepBlink > 0.35 ? Math.min(1, (sleepBlink - 0.35) * 2.2) : 0));

    /* 哭的时候嘴一开一合 */
    var cryOpen = 0;
    if (hungry && !sleeping && state.cryAt >= 0) {
      var cd = t - state.cryAt;
      if (cd >= 0 && cd < 1300) cryOpen = Math.max(0, Math.sin((cd / 1300) * Math.PI * 3)) * 0.55;
    }
    var mouth = Math.max(p.mouth, cryOpen);
    if (el.mouthLine) el.mouthLine.setAttribute('opacity', round(1 - mouth));
    if (el.mouthOpen) {
      el.mouthOpen.setAttribute('opacity', round(mouth));
      setT(el.mouthOpen, 'translate(102 148) scale(1 ' + round(0.4 + 0.6 * mouth) + ') translate(-102 -148)');
    }

    var blush = 0.55 + 0.12 * (squint > 0.2 ? 1 : 0) + 0.35 * pat.blush - (hungry ? 0.08 : 0) + (dance ? 0.15 : 0) + (disco ? 0.15 : 0) + (talent ? 0.15 : 0);
    if (el.blushes) el.blushes.setAttribute('opacity', round(Math.min(1, blush)));

    /* 脏污淡入淡出 */
    if (el.dirt) {
      var target = dirty ? 1 : 0;
      if (state.dirtOn !== target) {
        state.dirtOn = target;
        if (staticMode) el.dirt.style.transition = 'none';
        el.dirt.style.opacity = String(target);
      }
    }

    var discoOn = !!disco;
    if (state.discoVisible !== discoOn) {
      state.discoVisible = discoOn;
      if (el.sunglasses) el.sunglasses.style.opacity = discoOn ? '1' : '0';
      if (el.discoLights) el.discoLights.style.opacity = discoOn ? '1' : '0';
    }

    /* 脸的颜色：想玩（红）优先，其次饿/脏（紫） */
    var playActive = !sleeping && t < state.playUntil;
    applyFaceTint(sleeping ? 'none' : (playActive ? 'red' : (hungry || dirty ? 'purple' : 'none')));

    if (el.teaCup) {
      el.teaCup.style.opacity = (talent && talent.tea > 0.05) ? '1' : '0';
      if (el.teaCupShake && talent) {
        setT(el.teaCupShake, 'translate(112 205) rotate(' + round(talent.teaShake) + ')');
      }
    }

    /* 气泡：临时消息优先，其次才是伸懒腰的「咩～」 */
    var text = null;
    if (state.message && t < state.message.until) {
      text = state.message.text;
    } else if (sleeping) {
      text = 'Zzz…';
    } else if (mouth > 0.16) {
      text = '咩～';
    }
    setBubble(text);
  }

  /* ---------------- 状态条 ---------------- */
  function updateStatusBar(t) {
    if (!state.needs) return;
    var s = state.needs.state(needTime(t));
    if (el.hungerFill) el.hungerFill.style.width = (s.hunger * 100).toFixed(1) + '%';
    if (el.cleanFill) el.cleanFill.style.width = (s.clean * 100).toFixed(1) + '%';
    document.body.classList.toggle('needs-hungry', s.hungry);
    document.body.classList.toggle('needs-dirty', s.dirty);
    if (el.cleanPips) {
      var pips = el.cleanPips.children;
      for (var i = 0; i < pips.length; i++) {
        pips[i].classList.toggle('on', i < s.cleanClicks);
      }
    }
  }

  /* ---------------- 声音 ---------------- */
  function ensureAudio() {
    if (!Audio || !Audio.supported) return null;
    try {
      if (!state.ctx) state.ctx = new Audio.AudioContext();
      if (state.ctx.state === 'suspended') state.ctx.resume().catch(function () {});
    } catch (e) {
      return null;
    }
    return state.ctx;
  }

  function audioReady() {
    return state.ctx && state.ctx.state === 'running';
  }

  function playBleat(delaySec) {
    if (state.muted) return;
    var ctx = ensureAudio();
    if (!ctx || ctx.state !== 'running') { showHint(); return; }
    try {
      Audio.scheduleBleat(ctx, ctx.currentTime + Math.max(0, delaySec), { level: 0.85 });
    } catch (e) { /* 声音失败不影响动画 */ }
  }

  function playCry() {
    if (state.muted) return;
    var ctx = ensureAudio();
    if (!ctx || ctx.state !== 'running') { showHint(); return; }
    var pitches = [1.07, 1.0, 0.92];
    try {
      for (var i = 0; i < pitches.length; i++) {
        Audio.scheduleBleat(ctx, ctx.currentTime + 0.02 + i * 0.48, {
          level: 0.62,
          pitch: pitches[i]
        });
      }
    } catch (e) { /* 忽略 */ }
  }

  function playChirp(delaySec) {
    if (state.muted) return;
    var ctx = ensureAudio();
    if (!ctx || ctx.state !== 'running') return;
    try {
      Audio.scheduleChirp(ctx, ctx.currentTime + 0.01 + (delaySec || 0), { level: 0.7 });
    } catch (e) { /* 忽略 */ }
  }

  function playSparkle() {
    playChirp(0);
    playChirp(0.11);
  }

  function playTune() {
    if (state.muted) return;
    var ctx = ensureAudio();
    if (!ctx || ctx.state !== 'running') return;
    try { Audio.scheduleTune(ctx, ctx.currentTime + 0.02, { level: 0.13 }); } catch (e) { /* 忽略 */ }
  }

  function playAlert(kind) {
    if (staticMode) return;
    state.alertCount++;
    post({ type: 'needs', event: 'alert', kind: kind, t: Math.round(nowT()) });
    if (state.muted) return;
    var t = nowT();
    if (t - state.lastAlertAt < 700) return;
    state.lastAlertAt = t;
    var ctx = ensureAudio();
    if (!ctx || ctx.state !== 'running') { showHint(); return; }
    try {
      Audio.scheduleBeep(ctx, ctx.currentTime + 0.02, { level: 0.32 });
    } catch (e) { /* 忽略 */ }
  }

  function showHint() {
    if (staticMode || state.hintShown || state.muted || !el.hint) return;
    state.hintShown = true;
    el.hint.classList.add('show');
  }

  function hideHint() {
    if (el.hint) el.hint.classList.remove('show');
  }

  /* ---------------- 消息 ---------------- */
  function showMessage(text, ms, priority) {
    var t = nowT();
    var pr = priority == null ? 1 : priority;
    if (state.message && t < state.message.until && pr < state.message.priority) return false;
    state.message = { text: text, until: t + ms, priority: pr };
    return true;
  }

  /* ---------------- 需求事件 ---------------- */
  function onHungryStart(t) {
    state.nextCryAt = t + HUNGRY_LEAD;
    state.nextHungryBeepAt = t + BEEP_REPEAT;
    playAlert('hungry');
    showMessage('饿啦…旁边有吃的！', 2300, 3);
    spawnFoods(false);
    post({ type: 'needs', event: 'hungry', t: Math.round(t) });
  }

  function onDirtyStart(t) {
    state.nextDirtyBeepAt = t + BEEP_REPEAT;
    playAlert('dirty');
    showMessage('好脏…用肥皂擦擦', 2600, 3);
    spawnSoap(false);
    post({ type: 'needs', event: 'dirty', t: Math.round(t) });
  }

  function onPlayDue(t, manual) {
    showMessage('能陪我玩吗？', 5200, 8);
    state.playUntil = t + 5200;
    state.playGiftGiven = false;
    state.patStart = t;
    spawnHearts(1);
    playAlert('play');
    post({ type: 'needs', event: 'play', t: Math.round(t), manual: !!manual });
  }

  function cry(t) {
    state.cryAt = t;
    showMessage('咩咩咩…', 1800, 2);
    playCry();
  }

  /* ---------------- 互动 ---------------- */
  function triggerStretch(at, manual) {
    if (state.danceAt != null && nowT() - state.danceAt < DANCE_MS) return;
    state.stretchAt = at;
    post({ type: 'stretch', at: Math.round(at), manual: !!manual });
    var delay = (at + 230 - nowT()) / 1000;
    if (!state.needs || !state.needs.hungry) {
      playBleat(delay);
    }
  }

  function startDance(reason) {
    if (staticMode || state.sleeping || state.talentAt != null) return false;
    var t = nowT();
    if (state.danceAt != null && t - state.danceAt < DANCE_MS) return false;
    state.danceAt = t;
    state.danceSeq = (state.danceSeq || 0) + 1;
    state.stretchAt = -1;
    if (state.nextStretch < t + DANCE_MS + 700) {
      state.nextStretch = t + DANCE_MS + 700;
    }
    spawnParticles('✨', 4, 'sparkle', 12);
    post({ type: 'needs', event: 'dance', reason: reason, t: Math.round(t) });
    return true;
  }

  function spawnHearts(n) {
    spawnParticles('♥', n, 'heart', 13);
  }

  function spawnSparkles(n) {
    spawnParticles('✨', n, 'sparkle', 12);
  }

  function spawnParticles(char, n, cls, baseSize) {
    if (!el.hearts) return;
    for (var i = 0; i < n; i++) {
      var h = document.createElement('span');
      h.className = cls;
      h.textContent = char;
      h.style.left = (34 + Math.random() * 20) + '%';
      h.style.top = (24 + Math.random() * 12) + '%';
      h.style.setProperty('--dx', (Math.random() * 26 - 13) + 'px');
      h.style.fontSize = (baseSize + Math.random() * 5) + 'px';
      h.style.animationDelay = (i * 60) + 'ms';
      el.hearts.appendChild(h);
      (function (node) {
        setTimeout(function () { node.remove(); }, 1500);
      })(h);
    }
  }


  /* ---------------- 食物与肥皂 ---------------- */
  var FOOD_EMOJI = ['🍎', '🥕', '🍓', '🍙', '🍇'];
  var FOOD_SLOTS = [
    { left: 10, top: 34 },
    { left: 82, top: 30 },
    { left: 12, top: 56 },
    { left: 81, top: 54 }
  ];
  var SOAP_SLOT = { left: 12, top: 79 };
  var TOYS = [
    { id: 'ingot', emoji: '🪙', name: '金元宝' },
    { id: 'lollipop', emoji: '🍭', name: '棒棒糖' },
    { id: 'rose', emoji: '🌹', name: '玫瑰花' },
    { id: 'bear', emoji: '🧸', name: '小熊玩偶' },
    { id: 'car', emoji: '🚗', name: '汽车玩具' }
  ];
  var INGOT_SVG = '<svg class="toy-svg" viewBox="0 0 48 32" aria-hidden="true">' +
    '<path d="M4 21 C4 15 12 12 24 12 C36 12 44 15 44 21 C44 26 36 28 24 28 C12 28 4 26 4 21 Z" fill="#F5C64F" stroke="#C98A12" stroke-width="1.2"/>' +
    '<path d="M6 22 C10 26 38 26 42 22 C37 27 11 27 6 22 Z" fill="#D99A1E" opacity="0.7"/>' +
    '<path d="M12 16 C15 10 20 8 24 8 C28 8 33 10 36 16 C31 13 28 13 24 13 C20 13 17 13 12 16 Z" fill="#FFE9A0" opacity="0.9"/>' +
    '<ellipse cx="17" cy="19" rx="4" ry="2" fill="#FFF4C2" opacity="0.55"/>' +
    '</svg>';
  var GIFT_COLORS = ['purple', 'brown', 'gold'];
  var GIFT_SLOTS = [
    { left: 20, top: 72 },
    { left: 50, top: 76 },
    { left: 80, top: 72 },
    { left: 34, top: 64 },
    { left: 66, top: 64 }
  ];
  var rectTimer = 0;

  function postItemRectsSoon() {
    if (!bridge) return;
    if (rectTimer) clearTimeout(rectTimer);
    rectTimer = setTimeout(postItemRects, 16);
  }

  function postItemRects() {
    if (!bridge || !el.items) return;
    var rects = [];
    var nodes = el.items.querySelectorAll('.item');
    for (var i = 0; i < nodes.length; i++) {
      var node = nodes[i];
      if (node.classList.contains('gone')) continue;
      var r = node.getBoundingClientRect();
      rects.push({ x: round(r.left), y: round(r.top), w: round(r.width), h: round(r.height) });
    }
    post({ type: 'items', rects: rects });
  }

  function shuffle(list) {
    for (var i = list.length - 1; i > 0; i--) {
      var j = Math.floor(Math.random() * (i + 1));
      var tmp = list[i];
      list[i] = list[j];
      list[j] = tmp;
    }
    return list;
  }

  function makeItem(kind, emoji, slot, index) {
    var node = document.createElement('div');
    node.className = 'item ' + kind;
    node.textContent = emoji;
    node.style.left = slot.left + '%';
    node.style.top = slot.top + '%';
    node.style.animationDelay = ((index || 0) * 70) + 'ms';
    node._slot = slot;
    node.addEventListener('pointerdown', function (e) { startItemDrag(e, node); });
    node.addEventListener('animationend', postItemRectsSoon);
    if (el.items) el.items.appendChild(node);
    return node;
  }

  function spawnFoods(deterministic) {
    clearItems('food');
    if (!el.items || !state.needs || !state.needs.hungry) return;
    var slots = FOOD_SLOTS.slice();
    var foods = FOOD_EMOJI.slice();
    if (!deterministic) {
      shuffle(slots);
      shuffle(foods);
    }
    var count = Math.min(3, slots.length);
    for (var i = 0; i < count; i++) {
      makeItem('food', foods[i % foods.length], slots[i], i);
    }
    postItemRectsSoon();
    setTimeout(postItemRectsSoon, 500);
  }

  function spawnSoap(deterministic) {
    clearItems('soap');
    if (!el.items || !state.needs || !state.needs.dirty) return;
    makeItem('soap', '🧼', SOAP_SLOT, 0);
    postItemRectsSoon();
    setTimeout(postItemRectsSoon, 500);
  }

  function clearItems(kind) {
    if (!el.items) return;
    var nodes = Array.prototype.slice.call(el.items.querySelectorAll('.item'));
    nodes.forEach(function (node) {
      if (kind && !node.classList.contains(kind)) return;
      if (node.classList.contains('gone')) return;
      node.classList.add('gone');
      node.style.pointerEvents = 'none';
      setTimeout(function () {
        if (node.parentNode) node.parentNode.removeChild(node);
      }, 290);
    });
    postItemRectsSoon();
  }

  function pointIn(r, x, y, pad) {
    pad = pad || 0;
    return !!r && r.width > 0 &&
      x >= r.left - pad && x <= r.right + pad &&
      y >= r.top - pad && y <= r.bottom + pad;
  }

  function faceContains(x, y) {
    var node = el.faceBase || el.head;
    if (!node) return false;
    return pointIn(node.getBoundingClientRect(), x, y, 8);
  }

  function petContains(x, y) {
    if (el.pet) {
      var r = el.pet.getBoundingClientRect();
      if (r.width > 0) return pointIn(r, x, y, 4);
    }
    var body = el.body ? el.body.getBoundingClientRect() : null;
    var head = el.head ? el.head.getBoundingClientRect() : null;
    return pointIn(body, x, y, 4) || pointIn(head, x, y, 4);
  }

  function startItemDrag(e, node) {
    if (staticMode || state.drag || state.sleeping) return;
    var isSoap = node.classList.contains('soap');
    if (isSoap && (!state.needs || !state.needs.dirty)) return;
    if (!isSoap && (!state.needs || !state.needs.hungry)) return;
    if (e.button != null && e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();

    var stageRect = el.stage.getBoundingClientRect();
    var r = node.getBoundingClientRect();
    var cx = r.left + r.width / 2;
    var cy = r.top + r.height / 2;
    state.drag = {
      node: node,
      kind: isSoap ? 'soap' : 'food',
      grabX: e.clientX - cx,
      grabY: e.clientY - cy,
      stageLeft: stageRect.left,
      stageTop: stageRect.top
    };
    state.lastRubPoint = { x: e.clientX, y: e.clientY };
    node.classList.add('dragging');
    node.style.left = (cx - stageRect.left) + 'px';
    node.style.top = (cy - stageRect.top) + 'px';
    post({ type: 'itemDrag', active: true });
    window.addEventListener('pointermove', onItemMove, { passive: false });
    window.addEventListener('pointerup', onItemUp);
    window.addEventListener('pointercancel', onItemUp);
  }

  function onItemMove(e) {
    var d = state.drag;
    if (!d) return;
    e.preventDefault();
    d.node.style.left = (e.clientX - d.stageLeft - d.grabX) + 'px';
    d.node.style.top = (e.clientY - d.stageTop - d.grabY) + 'px';
    if (d.kind === 'soap') maybeRub(e);
  }

  function maybeRub(e) {
    if (!state.needs || !state.needs.dirty) return;
    if (!petContains(e.clientX, e.clientY)) {
      state.lastRubPoint = { x: e.clientX, y: e.clientY };
      return;
    }
    var last = state.lastRubPoint;
    if (!last) { state.lastRubPoint = { x: e.clientX, y: e.clientY }; return; }
    var dx = e.clientX - last.x;
    var dy = e.clientY - last.y;
    if (Math.sqrt(dx * dx + dy * dy) < 24) return;
    state.lastRubPoint = { x: e.clientX, y: e.clientY };
    rubSoap(e.clientX, e.clientY);
  }

  function rubSoap(x, y) {
    if (!state.needs || state.sleeping) return;
    var res = state.needs.rub(needTime(nowT()));
    if (res.action === 'none') return;
    updateStatusBar(nowT());
    if (res.action === 'cleaned') {
      clearItems('soap');
      state.patStart = nowT();
      showMessage('干净啦！✨', 2800, 7);
      spawnAt('✨', x, y, 6);
      playSparkle();
      post({ type: 'needs', event: 'cleaned-soap', t: Math.round(nowT()) });
      spawnGift('bath');
      startDance('bath');
    } else {
      showMessage('再擦 ' + res.remaining + ' 下～', 1300, 6);
      playSwish();
      spawnAt('🫧', x, y, 2);
    }
  }

  function onItemUp(e) {
    var d = state.drag;
    window.removeEventListener('pointermove', onItemMove);
    window.removeEventListener('pointerup', onItemUp);
    window.removeEventListener('pointercancel', onItemUp);
    if (!d) return;
    post({ type: 'itemDrag', active: false });
    var node = d.node;
    node.classList.remove('dragging');
    if (d.kind === 'food') {
      if (state.needs && state.needs.hungry && faceContains(e.clientX, e.clientY)) {
        feedFromFood();
      } else {
        if (petContains(e.clientX, e.clientY)) {
          showMessage('要拖到我脸上哦～', 1200, 6);
        }
        returnFoodToSlot(node);
      }
    } else if (!state.needs || !state.needs.dirty) {
      clearItems('soap');
    }
    state.drag = null;
    state.lastRubPoint = null;
    postItemRectsSoon();
  }

  function returnFoodToSlot(node) {
    var slot = node._slot;
    if (!slot) return;
    node.style.transition = 'left .28s ease, top .28s ease';
    node.style.left = slot.left + '%';
    node.style.top = slot.top + '%';
    setTimeout(function () { node.style.transition = ''; }, 300);
  }

  function feedFromFood() {
    if (!state.needs || !state.needs.hungry) return;
    var t = nowT();
    state.needs.fedAt = t;
    state.needs.hungry = false;
    state.nextCryAt = 0;
    clearItems('food');
    updateStatusBar(t);
    state.patStart = t;
    showMessage('吃饱啦～ 谢谢！', 2400, 7);
    spawnHearts(3);
    playChirp();
    post({ type: 'needs', event: 'fed-food', t: Math.round(t) });
    spawnGift('feed');
    startDance('feed');
  }

  function spawnAt(char, x, y, n) {
    if (!el.hearts) return;
    var stageRect = el.stage.getBoundingClientRect();
    for (var i = 0; i < n; i++) {
      var node = document.createElement('span');
      node.className = 'sparkle';
      node.textContent = char;
      node.style.left = (x - stageRect.left + (Math.random() * 20 - 10)) + 'px';
      node.style.top = (y - stageRect.top + (Math.random() * 16 - 8)) + 'px';
      node.style.fontSize = (12 + Math.random() * 5) + 'px';
      node.style.animationDelay = (i * 50) + 'ms';
      el.hearts.appendChild(node);
      (function (n2) { setTimeout(function () { n2.remove(); }, 1200); })(node);
    }
  }

  function playSwish() {
    if (state.muted) return;
    var ctx = ensureAudio();
    if (!ctx || ctx.state !== 'running') return;
    try { Audio.scheduleSwish(ctx, ctx.currentTime + 0.01, { level: 0.45 }); } catch (e) { /* 忽略 */ }
  }


  /* ---------------- 礼物盒 ---------------- */
  function spawnGift(reason, fixedColor, fixedSlot) {
    if (!el.items) return null;
    if (staticMode && reason !== 'pose') return null;

    var existing = el.items.querySelectorAll('.item.gift:not(.gone):not(.open)');
    if (existing.length >= 5) {
      var oldest = existing[0];
      oldest.classList.add('gone');
      oldest.style.pointerEvents = 'none';
      setTimeout(function () {
        if (oldest.parentNode) oldest.parentNode.removeChild(oldest);
        postItemRectsSoon();
      }, 300);
    }

    var color = fixedColor || GIFT_COLORS[Math.floor(Math.random() * GIFT_COLORS.length)];
    var usedSlots = {};
    for (var gi = 0; gi < existing.length; gi++) {
      usedSlots[existing[gi].style.left + '|' + existing[gi].style.top] = true;
    }
    var freeSlots = GIFT_SLOTS.filter(function (slot) {
      return !usedSlots[slot.left + '%|' + slot.top + '%'];
    });
    var slotPool = freeSlots.length ? freeSlots : GIFT_SLOTS;
    var slot = fixedSlot || slotPool[Math.floor(Math.random() * slotPool.length)];
    var node = document.createElement('div');
    node.className = 'item gift gift-' + color;
    node.style.left = slot.left + '%';
    node.style.top = slot.top + '%';
    node.innerHTML = '<div class="gbox"><div class="glid"></div><div class="gribbon"></div><div class="gbow"></div></div>';
    node.addEventListener('pointerdown', function (e) {
      e.preventDefault();
      e.stopPropagation();
      openGift(node);
    });
    node.addEventListener('animationend', postItemRectsSoon);
    el.items.appendChild(node);
    postItemRectsSoon();
    setTimeout(postItemRectsSoon, 600);

    if (!staticMode) {
      setTimeout(function () {
        if (node.parentNode && !node.classList.contains('gone') && !node.classList.contains('open')) {
          showMessage('点开礼物盒～', 1500, 4);
        }
      }, 2800);
    }

    post({
      type: 'needs',
      event: 'gift',
      reason: reason,
      color: color,
      t: Math.round(nowT())
    });
    return node;
  }

  function openGift(node) {
    if (!node || staticMode) return;
    if (node.classList.contains('gone') || node.classList.contains('open')) return;

    node.classList.add('open');
    state.toysOpened = (state.toysOpened || 0) + 1;
    var r = node.getBoundingClientRect();
    var stageRect = el.stage.getBoundingClientRect();
    var x = r.left + r.width / 2;
    var y = r.top + r.height / 2;
    var toy = TOYS[Math.floor(Math.random() * TOYS.length)];

    setTimeout(function () {
      if (node.parentNode) node.parentNode.removeChild(node);
      postItemRectsSoon();
    }, 340);

    spawnToy(toy, x, y);
    spawnAt('✨', x, y, 5);
    showMessage('是' + toy.name + '！', 2400, 7);
    playSparkle();
    post({ type: 'needs', event: 'toy', toy: toy.id, t: Math.round(nowT()) });
  }

  function fillToy(node, toy) {
    if (toy.id === 'ingot') {
      node.className = 'toy toy-ingot';
      node.innerHTML = INGOT_SVG;
    } else {
      node.className = 'toy';
      node.textContent = toy.emoji;
    }
  }

  function spawnToy(toy, x, y) {
    if (!el.items || !toy) return;
    var stageRect = el.stage.getBoundingClientRect();
    var node = document.createElement('div');
    fillToy(node, toy);
    node.style.left = (x - stageRect.left) + 'px';
    node.style.top = (y - stageRect.top) + 'px';
    el.items.appendChild(node);
    setTimeout(function () {
      if (node.parentNode) node.parentNode.removeChild(node);
    }, 4200);
  }

  function spawnToyAtPercent(toy, left, top) {
    if (!el.items || !toy) return;
    var node = document.createElement('div');
    fillToy(node, toy);
    node.style.left = left + '%';
    node.style.top = top + '%';
    el.items.appendChild(node);
  }

  function handleClick() {
    if (staticMode || !state.needs) return;
    if (state.sleeping) {
      showMessage('呼…在睡觉呢', 1600, 6);
      return;
    }
    var t = nowT();
    var result = state.needs.click(needTime(t));
    state.patStart = t;
    post({
      type: 'pat',
      action: result.action,
      clicks: result.clicks || 0
    });

    if (result.action === 'fed') {
      clearItems('food');
      showMessage('吃饱啦～ 谢谢！', 2400, 5);
      spawnHearts(3);
      playChirp();
      state.nextCryAt = 0;
      post({ type: 'needs', event: 'fed', t: Math.round(t) });
      spawnGift('feed');
      startDance('feed');
    } else if (result.action === 'cleaned') {
      clearItems('soap');
      showMessage('干净啦！✨', 2800, 5);
      spawnSparkles(6);
      playSparkle();
      post({ type: 'needs', event: 'cleaned', t: Math.round(t) });
      spawnGift('bath');
      startDance('bath');
    } else if (result.action === 'cleaning') {
      showMessage('再点 ' + result.remaining + ' 下就干净啦～', 1800, 5);
      spawnHearts(1);
      playChirp();
    } else {
      var discoing = state.discoAt != null && t - state.discoAt < DISCO_MS;
      var dancing = state.danceAt != null && t - state.danceAt < DANCE_MS;
      if (!state.cloneScene && !state.visitActive && !state.walking && !discoing && !dancing && state.talentAt == null && !(state.playUntil > t)) {
        if (beginCloneScene(t, false)) {
          updateStatusBar(t);
          return;
        }
      }
      if (state.playUntil > t && !state.playGiftGiven) {
        state.playGiftGiven = true;
        spawnGift('play');
        startDance('play');
        showMessage('好呀～一起玩！', 2200, 9);
      }
      spawnHearts(3);
      playChirp();
    }
    updateStatusBar(t);
  }

  function startDisco() {
    if (staticMode || remoteMode) return;
    if (state.sleeping) { showMessage('呼…在睡觉呢', 1400, 5); return; }
    var t = nowT();
    if (state.talentAt != null) endTalentShow(t);
    state.discoAt = t;
    state.discoSeq = (state.discoSeq || 0) + 1;
    state.walking = false;
    state.walkFacing = 1;
    state.danceAt = null;
    state.stretchAt = -1;
    state.nextStretch = Math.max(state.nextStretch, t + DISCO_MS + 1500);
    showMessage('迪斯科时间！', 1800, 8);
    post({ type: 'needs', event: 'disco', t: Math.round(t) });
  }

  function mangoArt() {
    return '<svg viewBox="-28 -34 56 62" aria-hidden="true">' +
      '<defs><linearGradient id="mangoOfferGrad" x1="0.1" y1="0" x2="0.5" y2="1">' +
      '<stop offset="0" stop-color="#FFD86E"/><stop offset="0.55" stop-color="#FFB13B"/><stop offset="1" stop-color="#F08A2A"/>' +
      '</linearGradient></defs>' +
      '<g transform="rotate(-12)">' +
      '<path d="M 0 -21 C 8 -20 14 -13 14 -4 C 14 6 9 15 2 20 C -1 22 -4 21 -6 19 C -12 13 -15 5 -15 -3 C -15 -12 -8 -20 0 -21 Z" fill="url(#mangoOfferGrad)" stroke="#E07A2C" stroke-width="1.4"/>' +
      '<path d="M -11 -2 C -9 7 -5 13 1 16 C -5 17 -11 10 -11 -2 Z" fill="#E06E28" opacity="0.4"/>' +
      '<path d="M -6 -9 C -4 0 -3 8 1 14" stroke="#E06E28" stroke-width="1.1" fill="none" opacity="0.3"/>' +
      '<ellipse cx="-5" cy="-8" rx="4" ry="8" transform="rotate(-22 -5 -8)" fill="#FFF6CE" opacity="0.6"/>' +
      '<path d="M 1 -20 C 4 -27 12 -28 16 -24 C 13 -17 6 -15 1 -20 Z" fill="#7FC77F" stroke="#4E9A55" stroke-width="1.2"/>' +
      '<path d="M 0 -20 L 2 -24" stroke="#8A5A3B" stroke-width="2" stroke-linecap="round"/>' +
      '<circle cx="7" cy="9" r="3" fill="#FF9DB9" opacity="0.4"/>' +
      '</g></svg>';
  }

  function restoreMango() {
    if (!state.mangoHidden) return;
    state.mangoHidden = false;
    if (el.mangoB) el.mangoB.style.opacity = '1';
  }

  function spawnMangoOffer(silent) {
    if (remoteMode || !el.items || state.mangoOffer) return false;
    var node = document.createElement('div');
    node.className = 'item mango-offer';
    node.innerHTML = mangoArt();
    node.addEventListener('pointerdown', function (e) {
      e.preventDefault();
      e.stopPropagation();
      collectMango(node);
    });
    node.addEventListener('animationend', postItemRectsSoon);
    el.items.appendChild(node);
    state.mangoOffer = node;
    state.mangoHidden = true;
    if (el.mangoB) {
      if (staticMode) el.mangoB.style.transition = 'none';
      el.mangoB.style.opacity = '0';
    }
    if (!silent) {
      showMessage('给你一个芒果～', 2600, 8);
      spawnHearts(2);
      playChirp();
      post({ type: 'needs', event: 'mango-give', t: Math.round(nowT()) });
      state.mangoTimer = setTimeout(function () { retractMango(false); }, 30000);
    }
    postItemRectsSoon();
    setTimeout(postItemRectsSoon, 500);
    return true;
  }

  function collectMango(node) {
    if (!node || state.mangoOffer !== node) return;
    clearTimeout(state.mangoTimer);
    state.mangoTimer = 0;
    state.mangoOffer = null;
    node.classList.add('taken');
    node.style.pointerEvents = 'none';
    restoreMango();
    showMessage('收下啦，谢谢绵绵！', 2400, 8);
    spawnHearts(3);
    playChirp();
    post({ type: 'needs', event: 'mango-collected', t: Math.round(nowT()) });
    setTimeout(function () {
      if (node.parentNode) node.parentNode.removeChild(node);
      postItemRectsSoon();
    }, 620);
  }

  function retractMango(silent) {
    if (!state.mangoOffer) return;
    clearTimeout(state.mangoTimer);
    state.mangoTimer = 0;
    var node = state.mangoOffer;
    state.mangoOffer = null;
    node.style.pointerEvents = 'none';
    node.classList.add('gone');
    restoreMango();
    if (!silent) showMessage('芒果先放回去啦～', 1500, 4);
    setTimeout(function () {
      if (node.parentNode) node.parentNode.removeChild(node);
      postItemRectsSoon();
    }, 320);
  }

  function fillCloneLayer() {
    if (!el.cloneLayer) return null;
    el.cloneLayer.innerHTML = '';
    var copy = el.pet.cloneNode(true);
    copy.removeAttribute('id');
    var lids = copy.querySelectorAll('.lid');
    for (var i = 0; i < lids.length; i++) {
      lids[i].setAttribute('transform', 'translate(0 -30)');
    }
    el.cloneLayer.appendChild(copy);
    el.cloneLayer.style.opacity = '0';
    return copy;
  }

  function applyVisitorState(copy, s) {
    if (!copy || !s) return;
    var purple = !!(s.hungry || s.dirty);
    var red = (s.playRemaining || 0) > 0;
    var fp = copy.querySelector('#facePurple');
    var fr = copy.querySelector('#faceRed');
    var fb = copy.querySelector('#faceBase');
    var dirt = copy.querySelector('#dirt');
    if (fp) fp.style.opacity = (!red && purple) ? '0.8' : '0';
    if (fr) fr.style.opacity = red ? '0.8' : '0';
    if (fb) fb.style.stroke = red ? '#E86E83' : (purple ? '#B98BE0' : '#E8B7C8');
    if (dirt) dirt.style.opacity = s.dirty ? '1' : '0';

    var sleepy = !!s.sleeping;
    var eyeL = copy.querySelector('#eyeL');
    var eyeR = copy.querySelector('#eyeR');
    if (eyeL) setT(eyeL, sleepy ? 'translate(84 114) scale(1 0.12) translate(-84 -114)' : 'translate(84 114) scale(1 1) translate(-84 -114)');
    if (eyeR) setT(eyeR, sleepy ? 'translate(124 114) scale(1 0.12) translate(-124 -114)' : 'translate(124 114) scale(1 1) translate(-124 -114)');
    var visitorLids = copy.querySelectorAll('.lid');
    for (var vi = 0; vi < visitorLids.length; vi++) {
      visitorLids[vi].setAttribute('transform', sleepy ? 'translate(0 0)' : 'translate(0 -30)');
    }
    var visitorLashes = copy.querySelectorAll('.lash');
    for (var vj = 0; vj < visitorLashes.length; vj++) {
      visitorLashes[vj].setAttribute('opacity', sleepy ? '1' : '0');
    }
  }

  function setVisitorBubble(text, duration) {
    if (!el.bubbleClone || !el.bubbleCloneText) return;
    el.bubbleCloneText.textContent = text;
    el.bubbleClone.classList.add('show');
    state.visitBubbleUntil = nowT() + (duration || 3200);
  }

  function startVisitScene(remote, name) {
    if (remoteMode) return;
    var t = nowT();
    if (state.visitActive) {
      updateVisitScene(remote, name);
      return;
    }
    if (state.cloneScene) endCloneScene();
    state.visitActive = true;
    state.visitStart = t;
    state.visitLastAt = t;
    state.visitRemote = remote || {};
    state.visitName = name || '绵绵';
    state.visitHearts = false;
    state.visitBubbleUntil = t + 4200;
    state.stretchAt = -1;
    state.nextStretch = Math.max(state.nextStretch, t + 6000);
    document.body.classList.add('visit-scene');
    var copy = fillCloneLayer();
    applyVisitorState(copy, state.visitRemote);
    if (!state.sleeping) showMessage('欢迎来串门～', 3000, 8);
    setVisitorBubble(state.visitRemote && state.visitRemote.sleeping ? 'Zzz…' : '我来串门啦～', 4200);
    playChirp();
    post({ type: 'needs', event: 'visit-start', t: Math.round(t) });
  }

  function updateVisitScene(remote, name) {
    if (!state.visitActive) {
      startVisitScene(remote, name);
      return;
    }
    state.visitRemote = remote || {};
    state.visitLastAt = nowT();
    if (name) state.visitName = name;
    var copy = el.cloneLayer && el.cloneLayer.firstElementChild;
    applyVisitorState(copy, state.visitRemote);
    if (state.visitRemote.sleeping) {
      setVisitorBubble('Zzz…', 2600);
    } else if (state.visitRemote.message && state.visitRemote.message.text) {
      setVisitorBubble(state.visitRemote.message.text, 2200);
    }
  }

  function endVisitScene() {
    if (!state.visitActive) return;
    state.visitActive = false;
    state.visitRemote = null;
    state.visitHearts = false;
    document.body.classList.remove('visit-scene');
    if (el.bubbleClone) el.bubbleClone.classList.remove('show');
    if (el.cloneLayer) {
      el.cloneLayer.innerHTML = '';
      el.cloneLayer.style.opacity = '0';
    }
    setT(el.petScene, 'translate(0 0)');
    state.nextStretch = Math.max(state.nextStretch, nowT() + 1500);
    post({ type: 'needs', event: 'visit-end', t: Math.round(nowT()) });
  }

  function startTalentShow() {
    if (staticMode || remoteMode) return;
    if (state.sleeping) { showMessage('呼…在睡觉呢', 1400, 5); return; }
    var t = nowT();
    if (state.cloneScene) endCloneScene();
    state.discoAt = null;
    state.danceAt = null;
    state.walking = false;
    state.walkFacing = 1;
    state.stretchAt = -1;
    state.talentAt = t;
    state.talentSeq = (state.talentSeq || 0) + 1;
    state.talentTea = false;
    state.talentTune = false;
    state.nextStretch = t + TALENT_MS + 1500;
    showMessage('看我的才艺！', 1800, 9);
    post({ type: 'needs', event: 'talent-start', t: Math.round(t) });
  }

  function endTalentShow(t) {
    if (state.talentAt == null) return;
    state.talentAt = null;
    state.talentTea = false;
    state.talentTune = false;
    state.nextStretch = t + 1500;
    showMessage('表演完啦～', 1600, 7);
    post({ type: 'needs', event: 'talent-end', t: Math.round(t) });
  }

  function beginCloneScene(startT, silent) {
    if (remoteMode || state.cloneScene) return false;
    if (state.sleeping) {
      if (!silent) showMessage('呼…在睡觉呢', 1400, 5);
      return false;
    }
    if (state.talentAt != null) return false;
    state.cloneScene = true;
    state.cloneStart = startT;
    state.cloneSeq = (state.cloneSeq || 0) + 1;
    state.cloneHearts = false;
    state.stretchAt = -1;
    state.nextStretch = Math.max(state.nextStretch, startT + CLONE_MS + 1200);
    document.body.classList.add('clone-scene');
    if (el.bubbleCloneText) el.bubbleCloneText.textContent = '你好我是绵绵羊';
    if (el.bubbleClone) el.bubbleClone.classList.add('show');
    fillCloneLayer();
    if (!silent) {
      showMessage('你好呀～', 3400, 9);
      playChirp();
      post({ type: 'needs', event: 'clone-start', t: Math.round(startT) });
    }
    return true;
  }

  function endCloneScene() {
    if (!state.cloneScene) return;
    state.cloneScene = false;
    document.body.classList.remove('clone-scene');
    if (el.bubbleClone) el.bubbleClone.classList.remove('show');
    if (el.cloneLayer) {
      el.cloneLayer.innerHTML = '';
      el.cloneLayer.style.opacity = '0';
    }
    setT(el.petScene, 'translate(0 0)');
    state.nextStretch = Math.max(state.nextStretch, nowT() + 1500);
    post({ type: 'needs', event: 'clone-end', t: Math.round(nowT()) });
  }

  function startWalk() {
    if (staticMode || remoteMode || state.walking) return;
    if (state.sleeping) { showMessage('呼…在睡觉呢', 1400, 5); return; }
    if (state.talentAt != null) return;
    var t = nowT();
    state.walking = true;
    state.walkStart = t;
    state.walkFacing = 1;
    state.stretchAt = -1;
    state.nextStretch = Math.max(state.nextStretch, t + 6000);
    post({ type: 'needs', event: 'walk-start', t: Math.round(t) });
  }

  function endWalk() {
    if (!state.walking) return;
    state.walking = false;
    state.walkFacing = 1;
    state.nextStretch = Math.max(state.nextStretch, nowT() + 1500);
    post({ type: 'needs', event: 'walk-end', t: Math.round(nowT()) });
  }

  function phoneFeed() {
    if (staticMode || remoteMode || state.sleeping) return;
    if (state.needs && state.needs.hungry) feedFromFood();
  }

  function phoneClean() {
    if (staticMode || remoteMode || state.sleeping || !state.needs || !state.needs.dirty) return;
    var t = nowT();
    state.needs.cleanedAt = t;
    state.needs.dirty = false;
    state.needs.cleanClicks = 0;
    clearItems('soap');
    updateStatusBar(t);
    state.patStart = t;
    showMessage('干净啦！✨', 2800, 7);
    spawnSparkles(6);
    playSparkle();
    post({ type: 'needs', event: 'cleaned-phone', t: Math.round(t) });
    spawnGift('bath');
    startDance('bath');
  }

  function phonePlay() {
    if (staticMode || remoteMode || state.sleeping) return;
    var t = nowT();
    if (state.playUntil > t && !state.playGiftGiven) {
      state.playGiftGiven = true;
      spawnGift('play');
      startDance('play');
      showMessage('好呀～一起玩！', 2200, 9);
      state.patStart = t;
      spawnHearts(2);
    } else {
      state.patStart = t;
      spawnHearts(3);
      playChirp();
      post({ type: 'pat', action: 'pat' });
    }
  }

  function stretchNow() {
    if (staticMode) return;
    triggerStretch(nowT(), true);
  }

  function setMuted(v) {
    state.muted = !!v;
    if (state.muted) hideHint();
    post({ type: 'muted', muted: state.muted });
  }

  /* ---------------- 节奏 ---------------- */
  function tickSchedule() {
    if (staticMode) return;
    var t = nowT();

    if (state.cloneScene && t - state.cloneStart >= CLONE_MS) {
      endCloneScene();
    }
    if (state.visitActive && t - state.visitLastAt > VISIT_TIMEOUT) {
      endVisitScene();
    }

    checkSleep(t, false, false);
    if (state.sleeping) {
      if (state.sleepDemoUntil && t >= state.sleepDemoUntil) {
        state.sleepDemoUntil = 0;
        wakeUp(t, false);
      }
      if (state.sleeping) {
        updateStatusBar(needTime(t));
        return;
      }
    }

    if (state.talentAt != null) {
      var talentD = t - state.talentAt;
      if (talentD >= TALENT_MS) {
        endTalentShow(t);
      } else {
        if (!state.talentTea && talentD >= 7100) {
          state.talentTea = true;
          showMessage('好茶摇一摇～', 1600, 8);
        }
        if (!state.talentTune && talentD >= 7600) {
          state.talentTune = true;
          playTune();
          showMessage('🎵 好听吗～', 1900, 8);
          var tr = el.stage.getBoundingClientRect();
          spawnAt('🎵', tr.left + tr.width * 0.72, tr.top + tr.height * 0.36, 3);
          spawnAt('♪', tr.left + tr.width * 0.28, tr.top + tr.height * 0.42, 3);
        }
      }
    }

    if (t >= state.nextStretch) {
      if (state.talentAt != null) {
        state.nextStretch = t + CYCLE;
      } else if (state.visitActive) {
        state.nextStretch = t + CYCLE;
      } else if (state.cloneScene) {
        state.nextStretch = t + CYCLE;
      } else if (state.discoAt != null && t - state.discoAt < DISCO_MS) {
        state.nextStretch = t + CYCLE;
      } else if (state.walking) {
        state.nextStretch = t + CYCLE;
      } else if (state.danceAt != null && t - state.danceAt < DANCE_MS) {
        state.nextStretch = t + CYCLE;
      } else {
        var at = state.nextStretch;
        if (t - at > CYCLE) at = t;
        state.nextStretch = at + CYCLE;
        triggerStretch(at, false);
      }
    }

    if (state.walking && t - state.walkStart > 30000) {
      state.walking = false;
      state.walkFacing = 1;
    }

    var res = state.needs.update(needTime(t));
    if (res.hungryStarted) onHungryStart(t);
    if (res.dirtyStarted) onDirtyStart(t);
    if (res.playDue && !disablePlay) onPlayDue(t, false);

    if (state.needs.hungry) {
      if (!state.nextCryAt || t >= state.nextCryAt) {
        cry(t);
        state.nextCryAt = t + CRY_GAP;
      }
    } else {
      state.nextCryAt = 0;
    }

    if (state.needs.hungry) {
      if (!state.nextHungryBeepAt) {
        state.nextHungryBeepAt = t + BEEP_REPEAT;
      } else if (t >= state.nextHungryBeepAt) {
        playAlert('hungry');
        state.nextHungryBeepAt = t + BEEP_REPEAT;
      }
    } else {
      state.nextHungryBeepAt = 0;
    }

    if (state.needs.dirty) {
      if (!state.nextDirtyBeepAt) {
        state.nextDirtyBeepAt = t + BEEP_REPEAT;
      } else if (t >= state.nextDirtyBeepAt) {
        playAlert('dirty');
        state.nextDirtyBeepAt = t + BEEP_REPEAT;
      }
    } else {
      state.nextDirtyBeepAt = 0;
    }

    updateStatusBar(t);
  }

  function scheduleAmbient(t) {
    if (state.blinkStart < 0 && t >= state.blinkNext) {
      state.blinkStart = t;
      state.blinkNext = t + 2500 + Math.random() * 2600;
    }
    if (state.twitchStart < 0 && t >= state.twitchNext) {
      state.twitchStart = t;
      state.twitchNext = t + 4200 + Math.random() * 3000;
    }
    if (state.tailStart < 0 && t >= state.tailNext) {
      state.tailStart = t;
      state.tailNext = t + 3000 + Math.random() * 2800;
    }
    if (state.blinkStart >= 0 && t - state.blinkStart > BLINK_MS) state.blinkStart = -1;
    if (state.twitchStart >= 0 && t - state.twitchStart > 420) state.twitchStart = -1;
    if (state.tailStart >= 0 && t - state.tailStart > 900) state.tailStart = -1;
    if (state.patStart >= 0 && t - state.patStart > 900) state.patStart = -1;
  }

  /* ---------------- 演示 / 调试 ---------------- */
  function makeHungry() {
    if (staticMode) return;
    var t = nowT();
    var n = state.needs;
    var was = n.hungry;
    n.fedAt = t - n.hungerMs;
    n.update(t);
    if (!was && n.hungry) onHungryStart(t); else state.nextCryAt = t;
    updateStatusBar(t);
  }

  function makeDirty() {
    if (staticMode) return;
    var t = nowT();
    var n = state.needs;
    var was = n.dirty;
    n.cleanedAt = t - n.dirtyMs;
    n.update(t);
    if (!was && n.dirty) onDirtyStart(t);
    updateStatusBar(t);
  }

  function requestPlay() {
    if (staticMode) return;
    onPlayDue(nowT(), true);
  }

  function resetNeeds() {
    if (staticMode) return;
    var t = nowT();
    var n = state.needs;
    n.fedAt = t;
    n.cleanedAt = t;
    n.hungry = false;
    n.dirty = false;
    n.cleanClicks = 0;
    n.lastCleanClickAt = -Infinity;
    n.nextPlayAt = t + n.playMs;
    state.nextCryAt = 0;
    state.playUntil = 0;
    state.playGiftGiven = false;
    state.danceAt = null;
    state.nextHungryBeepAt = 0;
    state.nextDirtyBeepAt = 0;
    state.lastRubPoint = null;
    retractMango(true);
    clearItems();
    showMessage('精神满满！', 2000, 5);
    updateStatusBar(t);
    post({ type: 'needs', event: 'reset', t: Math.round(t) });
  }

  /* ---------------- 宿主桥 ---------------- */
  window.sheepHost = {
    event: function (name, arg) {
      switch (name) {
        case 'pat': handleClick(); break;
        case 'stretchNow': stretchNow(); break;
        case 'mute': setMuted(arg !== false); break;
        case 'toggleMute': setMuted(!state.muted); break;
        case 'unlockAudio': ensureAudio(); if (audioReady()) hideHint(); break;
        case 'makeHungry': makeHungry(); break;
        case 'makeDirty': makeDirty(); break;
        case 'playRequest': requestPlay(); break;
        case 'resetNeeds': resetNeeds(); break;
        case 'phoneFeed': phoneFeed(); break;
        case 'phoneClean': phoneClean(); break;
        case 'phonePlay': phonePlay(); break;
        case 'disco': startDisco(); break;
        case 'giveMango':
          if (staticMode || remoteMode) break;
          if (state.sleeping) { showMessage('呼…在睡觉呢', 1400, 5); break; }
          if (state.mangoOffer) { showMessage('先收下这个嘛～', 1600, 6); break; }
          spawnMangoOffer(false);
          break;
        case 'talentShow': startTalentShow(); break;
        case 'sleepDemo':
          if (staticMode || remoteMode) break;
          if (state.sleeping) wakeUp(nowT(), false);
          enterSleep(nowT(), false, true);
          state.sleepDemoUntil = nowT() + 10000;
          break;
        case 'sleepNow':
          if (staticMode || remoteMode) break;
          enterSleep(nowT(), false, true);
          break;
        case 'wakeNow':
          if (staticMode || remoteMode) break;
          wakeUp(nowT(), false);
          break;
        case 'visitHost': startVisitScene(arg && arg.state, arg && arg.name); break;
        case 'visitGuest': startVisitScene(arg && arg.state, arg && arg.name); break;
        case 'visitEnd': endVisitScene(); break;
        case 'walkStart': startWalk(); break;
        case 'walkEnd': endWalk(); break;
        case 'walkFaceLeft': state.walkFacing = 1; break;
        case 'walkFaceRight': state.walkFacing = -1; break;
        case 'walkDenied': showMessage('现在不想走…', 1600, 4); break;
        default: break;
      }
    },
    setMuted: setMuted,
    state: state
  };

  /* ---------------- 启动 ---------------- */
  function needsOptions() {
    var d = window.SheepNeeds.DEFAULTS;
    return {
      now: 0,
      hungerMs: d.hungerMs / speed,
      dirtyMs: d.dirtyMs / speed,
      playMs: d.playMs / speed
    };
  }

  function setupStatic(t) {
    state.needs = new Needs(needsOptions());
    var needs = state.needs;
    if (pose === 'sleep') {
      state.sleeping = true;
      state.sleepStart = t;
      state.sleepOffset = 0;
      state.sleepForced = true;
      state.nextSleepCheck = 1e9;
    } else if (pose === 'hungry') {
      needs.fedAt = -needs.hungerMs;
      needs.update(t);
      showMessage('咩咩咩…', 1e9, 9);
      spawnFoods(true);
    } else if (pose === 'dirty' || pose === 'clean2') {
      needs.cleanedAt = -needs.dirtyMs;
      needs.update(t);
      if (pose === 'clean2') {
        needs.cleanClicks = 2;
        showMessage('再擦 2 下就干净啦～', 1e9, 9);
      } else {
        showMessage('呜…身上脏脏的', 1e9, 9);
      }
      spawnSoap(true);
    } else if (pose === 'play') {
      state.playUntil = 1e9;
      showMessage('能陪我玩吗？', 1e9, 9);
    } else if (pose === 'gift') {
      spawnGift('pose', 'purple', GIFT_SLOTS[0]);
      spawnGift('pose', 'brown', GIFT_SLOTS[2]);
      spawnGift('pose', 'gold', GIFT_SLOTS[1]);
      showMessage('礼物盒！点开看看～', 1e9, 9);
    } else if (pose === 'talent') {
      state.talentAt = t - 8200;
      state.talentTea = true;
      state.talentTune = true;
      showMessage('好茶摇一摇～', 1e9, 9);
    } else if (pose === 'visit') {
      startVisitScene({ hunger: 0.9, clean: 0.9, hungry: true, dirty: false, playRemaining: 0, message: null }, '绵绵');
      state.visitStart = t - 1200;
      state.visitBubbleUntil = 1e9;
      if (el.bubbleCloneText) el.bubbleCloneText.textContent = '我来串门啦～';
      if (el.bubbleClone) el.bubbleClone.classList.add('show');
      showMessage('欢迎来串门～', 1e9, 9);
    } else if (pose === 'clone') {
      beginCloneScene(t - 2000, true);
      showMessage('你好呀～', 1e9, 9);
    } else if (pose === 'mango') {
      spawnMangoOffer(true);
      showMessage('给你一个芒果～', 1e9, 9);
    } else if (pose === 'disco') {
      state.discoAt = t - 2000;
      state.discoSeq = 1;
      showMessage('迪斯科时间！', 1e9, 9);
    } else if (pose === 'dance') {
      var dancePhase = parseFloat(q.get('d'));
      state.danceAt = t - (isNaN(dancePhase) ? 1900 : dancePhase);
      showMessage('好开心～', 1e9, 9);
    } else if (pose === 'toys') {
      spawnToyAtPercent(TOYS[0], 12, 32);
      spawnToyAtPercent(TOYS[1], 9, 58);
      spawnToyAtPercent(TOYS[2], 88, 32);
      spawnToyAtPercent(TOYS[3], 87, 58);
      spawnToyAtPercent(TOYS[4], 50, 82);
      showMessage('礼物盒里能开出这些～', 1e9, 9);
    }
    state.stretchAt = t >= FIRST ? FIRST + Math.floor((t - FIRST) / CYCLE) * CYCLE : -1;
    updateStatusBar(t);
    render(t);
  }

  function makeRemoteNeeds(s) {
    return {
      hunger: s.hunger == null ? 1 : s.hunger,
      clean: s.clean == null ? 1 : s.clean,
      hungry: !!s.hungry,
      dirty: !!s.dirty,
      cleanClicks: s.cleanClicks || 0,
      hungerFraction: function () { return this.hunger; },
      cleanFraction: function () { return this.clean; },
      state: function () {
        return {
          hunger: this.hunger, clean: this.clean,
          hungry: this.hungry, dirty: this.dirty,
          cleanClicks: this.cleanClicks
        };
      }
    };
  }

  function applyRemoteState(s) {
    if (!s || typeof s !== 'object') return;
    state.needs = makeRemoteNeeds(s);
    state.sleeping = !!s.sleeping;
    var t = nowT();
    state.playUntil = (s.playRemaining || 0) > 0 ? t + s.playRemaining : 0;
    var discoMs = DISCO_MS;
    if ((s.discoRemaining || 0) > 0) {
      if (s.discoSeq !== state.remoteDiscoSeq) {
        state.remoteDiscoSeq = s.discoSeq;
        state.discoAt = t - (discoMs - s.discoRemaining);
      }
    } else {
      state.discoAt = null;
      state.remoteDiscoSeq = s.discoSeq;
    }
    if (s.message) {
      state.message = {
        text: s.message.text,
        until: t + (s.message.remaining || 0),
        priority: 9
      };
    } else {
      state.message = null;
    }
    if ((s.danceRemaining || 0) > 0) {
      if (s.danceSeq !== state.remoteDanceSeq) {
        state.remoteDanceSeq = s.danceSeq;
        state.danceAt = t - (DANCE_MS - s.danceRemaining);
      }
    } else {
      state.danceAt = null;
      state.remoteDanceSeq = s.danceSeq;
    }
    updateStatusBar(t);
  }

  function pollRemote() {
    fetch('../api/state', { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error('http');
      return r.json();
    }).then(function (s) {
      applyRemoteState(s);
      document.documentElement.removeAttribute('data-offline');
    }).catch(function () {
      document.documentElement.setAttribute('data-offline', '1');
    });
  }

  function bootRemote() {
    state.needs = makeRemoteNeeds({ hunger: 1, clean: 1, hungry: false, dirty: false, cleanClicks: 0 });
    state.muted = true;
    state.stretchAt = -1;
    document.documentElement.setAttribute('data-remote', '1');
    updateStatusBar(0);
    var loop = function () {
      var t = nowT();
      scheduleAmbient(t);
      render(t);
      state.frame = requestAnimationFrame(loop);
    };
    state.frame = requestAnimationFrame(loop);
    pollRemote();
    setInterval(pollRemote, 700);
  }

  function boot() {
    if (remoteMode) {
      bootRemote();
      return;
    }
    if (staticMode) {
      document.documentElement.setAttribute('data-freeze', String(freezeSec == null ? 0 : freezeSec));
      setupStatic(freezeT === null ? 0 : freezeT);
      post({ type: 'freeze', t: freezeSec, pose: pose });
      return;
    }

    state.needs = new Needs(needsOptions());
    updateStatusBar(0);
    state.nextSleepCheck = 0;
    if (sleepEnabled) checkSleep(nowT(), true, true);
    post({ type: 'ready', t: Math.round(performance.now()), w: innerWidth, h: innerHeight, muted: state.muted });

    var loop = function () {
      var t = nowT();
      scheduleAmbient(t);
      render(t);
      state.frame = requestAnimationFrame(loop);
    };
    state.frame = requestAnimationFrame(loop);
    setInterval(tickSchedule, 200);

    ensureAudio();
    setTimeout(function () {
      post({ type: 'audio', state: state.ctx ? state.ctx.state : 'none' });
      if (!audioReady()) showHint();
    }, 1200);

    document.addEventListener('pointerdown', function (e) {
      ensureAudio();
      if (audioReady()) hideHint();
      if (window.__logPointers) {
        post({ type: 'pointerdown', x: Math.round(e.clientX), y: Math.round(e.clientY), tag: (e.target && e.target.tagName) || '?' });
      }
    }, { passive: true });

    window.addEventListener('resize', postItemRectsSoon);

    if (!nativeMode) {
      var down = null;
      el.stage.addEventListener('pointerdown', function (e) {
        down = { x: e.clientX, y: e.clientY };
      });
      el.stage.addEventListener('pointerup', function (e) {
        if (down) {
          var dx = e.clientX - down.x, dy = e.clientY - down.y;
          if (Math.sqrt(dx * dx + dy * dy) < 7) handleClick();
        }
        down = null;
      });
      el.stage.addEventListener('pointercancel', function () { down = null; });
    }

    if (el.hint) {
      el.hint.addEventListener('click', function (e) {
        e.stopPropagation();
        ensureAudio();
        if (audioReady()) { hideHint(); playChirp(); }
      });
    }

    window.addEventListener('error', function (e) {
      post({ type: 'error', message: String(e.message || e) });
    });
  }

  window.__sheep = {
    render: render,
    danceMs: DANCE_MS,
    discoMs: DISCO_MS,
    talentMs: TALENT_MS,
    needTime: needTime,
    state: state,
    pat: handleClick,
    stretchNow: stretchNow,
    setMuted: setMuted,
    canWalk: function () {
      if (staticMode || remoteMode || !state.needs) return false;
      var t = nowT();
      var discoing = state.discoAt != null && t - state.discoAt >= 0 && t - state.discoAt < DISCO_MS;
      return !state.walking && !state.drag && !discoing && !state.cloneScene && !state.visitActive && !state.sleeping && state.talentAt == null &&
        !state.needs.hungry && !state.needs.dirty &&
        state.danceAt == null && !(state.playUntil > t);
    },
    makeHungry: makeHungry,
    makeDirty: makeDirty,
    requestPlay: requestPlay,
    resetNeeds: resetNeeds,
    ready: function () {
      var s = state.needs ? state.needs.state(needTime(nowT())) : null;
      return {
        freeze: freezeT,
        pose: pose,
        native: nativeMode,
        stretchAt: state.stretchAt,
        nextStretch: state.nextStretch,
        danceAt: state.danceAt,
        dancing: state.danceAt != null && (nowT() - state.danceAt) >= 0 && (nowT() - state.danceAt) <= DANCE_MS,
        discoAt: state.discoAt,
        discoing: state.discoAt != null && (nowT() - state.discoAt) >= 0 && (nowT() - state.discoAt) <= DISCO_MS,
        discoMs: DISCO_MS,
        mangoOffer: !!state.mangoOffer,
        cloneScene: !!state.cloneScene,
        cloneMs: CLONE_MS,
        visitActive: !!state.visitActive,
        visitName: state.visitName,
        sleeping: !!state.sleeping,
        sleepForced: !!state.sleepForced,
        talentActive: state.talentAt != null && (nowT() - state.talentAt) >= 0 && (nowT() - state.talentAt) <= TALENT_MS,
        talentMs: TALENT_MS,
        audio: state.ctx ? state.ctx.state : 'none',
        muted: state.muted,
        alerts: state.alertCount,
        needs: s
      };
    }
  };

  boot();
})();
