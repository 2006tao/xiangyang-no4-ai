import assert from 'node:assert/strict';
import { campusTime, solarDay } from './solar.js';

const at = iso => solarDay(campusTime(Date.parse(iso)).day);
assert.equal(campusTime(Date.parse('2026-06-20T16:00Z')).minute, 0);
assert.equal(campusTime(Date.parse('2026-06-20T15:59Z')).minute, 1439);
const summer = at('2026-06-21'), winter = at('2026-12-21');
for (const day of [summer, winter, at('2024-02-29'), at('2026-03-21')]) {
  assert(day.noon > 735 && day.noon < 770);
  assert(day.position(day.sunrise).x > 0 && day.position(day.sunset).x < 0);
  assert(day.position(day.noon).z > 0 && Math.abs(day.position(day.noon).x) < 1e-9);
  assert(Math.abs(day.position(day.sunset).elevation + 0.833) < 1e-6);
  assert(day.position(0).y < 0 && day.position(day.noon).y > 0);
  for (let m = 0; m < 1440; m += 15) {
    const { x, y, z } = day.position(m);
    assert(Math.abs(Math.hypot(x,y,z) - 1) < 1e-8);
  }
}
assert(summer.position(summer.sunrise).z < 0 && winter.position(winter.sunrise).z > 0);
assert(Math.abs(summer.position(summer.noon).elevation - 81.4) < 0.3);
assert(Math.abs(winter.position(winter.noon).elevation - 34.6) < 0.3);
