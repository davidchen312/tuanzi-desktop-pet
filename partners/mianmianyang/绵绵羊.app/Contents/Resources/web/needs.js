/* 绵绵羊 · 需求状态机
 * 纯逻辑，不碰 DOM：每 10 分钟饿、每 30 分钟脏、每 5 分钟想玩。
 * 实时页面和 needs-check.html 的自动验收共用这一份代码。
 */
(function (global) {
  'use strict';

  var DEFAULTS = {
    hungerMs: 10 * 60 * 1000,   // 饿
    dirtyMs: 30 * 60 * 1000,    // 脏
    playMs: 5 * 60 * 1000,      // 想陪你玩
    clickWindowMs: 2200         // 连续点击的判定窗口
  };

  function clamp01(n) {
    return n < 0 ? 0 : n > 1 ? 1 : n;
  }

  function Needs(opts) {
    opts = opts || {};
    this.hungerMs = opts.hungerMs || DEFAULTS.hungerMs;
    this.dirtyMs = opts.dirtyMs || DEFAULTS.dirtyMs;
    this.playMs = opts.playMs || DEFAULTS.playMs;
    this.clickWindowMs = opts.clickWindowMs == null ? DEFAULTS.clickWindowMs : opts.clickWindowMs;

    var now = opts.now == null ? 0 : opts.now;
    this.startedAt = now;
    this.fedAt = now;
    this.cleanedAt = now;
    this.nextPlayAt = now + this.playMs;

    this.hungry = false;
    this.dirty = false;
    this.cleanClicks = 0;
    this.lastCleanClickAt = -Infinity;
  }

  Needs.prototype.hungerFraction = function (now) {
    return clamp01(1 - (now - this.fedAt) / this.hungerMs);
  };

  Needs.prototype.cleanFraction = function (now) {
    return clamp01(1 - (now - this.cleanedAt) / this.dirtyMs);
  };

  /* 推进时间，返回这一拍发生的事件 */
  Needs.prototype.update = function (now) {
    var result = {
      hungryStarted: false,
      dirtyStarted: false,
      playDue: false,
      hungry: false,
      dirty: false,
      hunger: this.hungerFraction(now),
      clean: this.cleanFraction(now)
    };

    var hungryNow = result.hunger <= 0;
    var dirtyNow = result.clean <= 0;

    if (hungryNow && !this.hungry) {
      this.hungry = true;
      result.hungryStarted = true;
    } else if (!hungryNow) {
      this.hungry = false;
    }

    if (dirtyNow && !this.dirty) {
      this.dirty = true;
      this.cleanClicks = 0;
      result.dirtyStarted = true;
    } else if (!dirtyNow) {
      this.dirty = false;
      this.cleanClicks = 0;
    }

    if (now >= this.nextPlayAt) {
      this.nextPlayAt = now + this.playMs;
      result.playDue = true;
    }

    result.hungry = this.hungry;
    result.dirty = this.dirty;
    return result;
  };

  /* 一次点击：饿了先喂，脏了连续擦，否则就是摸摸头 */
  Needs.prototype.click = function (now) {
    if (this.hungry) {
      this.fedAt = now;
      this.hungry = false;
      return { action: 'fed' };
    }

    if (this.dirty) {
      if (now - this.lastCleanClickAt > this.clickWindowMs) {
        this.cleanClicks = 0;
      }
      this.cleanClicks = Math.min(4, this.cleanClicks + 1);
      this.lastCleanClickAt = now;

      if (this.cleanClicks >= 4) {
        this.cleanedAt = now;
        this.dirty = false;
        this.cleanClicks = 0;
        return { action: 'cleaned' };
      }
      return { action: 'cleaning', clicks: this.cleanClicks, remaining: 4 - this.cleanClicks };
    }

    return { action: 'pat' };
  };

  /* 用肥皂擦一下：不受连点窗口限制，擦满 4 下就干净 */
  Needs.prototype.rub = function (now) {
    if (!this.dirty) return { action: 'none' };
    this.lastCleanClickAt = now;
    this.cleanClicks = Math.min(4, this.cleanClicks + 1);
    if (this.cleanClicks >= 4) {
      this.cleanedAt = now;
      this.dirty = false;
      this.cleanClicks = 0;
      return { action: 'cleaned' };
    }
    return { action: 'rubbing', clicks: this.cleanClicks, remaining: 4 - this.cleanClicks };
  };

  Needs.prototype.state = function (now) {
    return {
      hunger: this.hungerFraction(now),
      clean: this.cleanFraction(now),
      hungry: this.hungry,
      dirty: this.dirty,
      cleanClicks: this.cleanClicks
    };
  };

  global.SheepNeeds = {
    Needs: Needs,
    DEFAULTS: DEFAULTS
  };
})(typeof window !== 'undefined' ? window : globalThis);
