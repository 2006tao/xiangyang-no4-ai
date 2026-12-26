import { campusTime, solarDay } from './solar.js';

function hhmm(minute) {
  const m = Math.floor(minute);
  return String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0');
}

export class CampusClock {
  constructor(onChange) {
    this.onChange = onChange;
    this.mode = 'live';
    this.range = document.querySelector('#time-range');
    this.toggle = document.querySelector('#time-toggle');
    this.play = document.querySelector('#time-play');
    this.live = document.querySelector('#time-live');
    this.range.oninput = () => this.set('manual', this.range.valueAsNumber);
    this.live.onclick = () => this.set('live');
    this.play.onclick = () => this.set(this.mode === 'play' ? 'manual' : 'play');
    document.querySelectorAll('[data-hour]').forEach(btn => {
      btn.onclick = () => {
        const { sunrise, noon, sunset } = this.arc;
        const times = { morning: sunrise + 35, noon, evening: sunset - 25, night: 21 * 60 };
        this.set('manual', Math.round(times[btn.dataset.hour]));
      };
    });
  }

  set(mode, minute = this.minute) {
    this.mode = mode;
    this.minute = minute;
    this.startedAt = performance.now();
    this.startMinute = minute;
    this.play.textContent = mode === 'play' ? '暂停' : '播放一天 · 60 秒';
    this.play.setAttribute('aria-pressed', mode === 'play');
    this.live.setAttribute('aria-pressed', mode === 'live');
    this.update(true);
  }

  update(force = false) {
    const now = Date.now();
    if (!force && (this.mode === 'manual' || (this.mode === 'live' && Math.floor(now / 1000) === this.lastSecond))) return;
    this.lastSecond = Math.floor(now / 1000);
    const { day, minute } = campusTime(now);
    if (!this.arc || (this.mode === 'live' && this.arc.day !== day)) {
      this.arc = solarDay(day);
      const { sunrise, sunset } = this.arc;
      document.querySelector('#solar-hours').textContent =
        '日出 ' + hhmm(Math.round(sunrise)) + '　日落 ' + hhmm(Math.round(sunset));
      this.range.style.setProperty('--rise', sunrise / 14.4 + '%');
      this.range.style.setProperty('--set', sunset / 14.4 + '%');
    }
    if (this.mode === 'live') this.minute = minute;
    if (this.mode === 'play') this.minute = (this.startMinute + (performance.now() - this.startedAt) * .024) % 1440;
    const text = hhmm(this.minute);
    if (force || this.lastText !== text) {
      this.lastText = text;
      this.range.value = Math.floor(this.minute);
      this.range.setAttribute('aria-valuetext', text);
      document.querySelector('#campus-clock').textContent = text;
      document.querySelector('#time-value').textContent = text;
    }
    this.onChange(this.arc.position(this.minute));
  }
}
