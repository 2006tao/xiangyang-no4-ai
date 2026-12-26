// data/osmData.json origin, Xiangyang No. 4 High School. Times are UTC+8.
const RAD = Math.PI / 180;
const LAT = 32.0097188 * RAD;
const LON = 112.1869244;
const DAY = 86400000;

export function campusTime(ms = Date.now()) {
  const local = ms + 8 * 3600000;
  return { day: Math.floor(local / DAY), minute: (local % DAY) / 60000 };
}

// NOAA fractional-year approximation, evaluated at local noon for the day's arc.
// https://gml.noaa.gov/grad/solcalc/solareqns.PDF
export function solarDay(day) {
  const year = new Date(day * DAY).getUTCFullYear();
  const start = Date.UTC(year, 0, 1);
  const g = 2 * Math.PI * (day * DAY - start) / (Date.UTC(year + 1, 0, 1) - start);
  const { sin, cos, acos } = Math;
  const eq = 229.18 * (0.000075 + 0.001868*cos(g) - 0.032077*sin(g)
    - 0.014615*cos(2*g) - 0.040849*sin(2*g));
  const dec = 0.006918 - 0.399912*cos(g) + 0.070257*sin(g) - 0.006758*cos(2*g)
    + 0.000907*sin(2*g) - 0.002697*cos(3*g) + 0.00148*sin(3*g);
  const noon = 720 + 4 * (120 - LON) - eq;
  const halfDay = 4 * acos((sin(-0.833*RAD) - sin(LAT)*sin(dec)) / (cos(LAT)*cos(dec))) / RAD;
  return {
    day, sunrise: noon - halfDay, noon, sunset: noon + halfDay,
    position(minute) {
      // Three.js axes: +X east, +Y up, +Z south. Campus buildings are already rotated.
      const h = (minute - noon) * RAD / 4;
      const x = -cos(dec)*sin(h);
      const y = sin(LAT)*sin(dec) + cos(LAT)*cos(dec)*cos(h);
      const z = sin(LAT)*cos(dec)*cos(h) - cos(LAT)*sin(dec);
      return { x, y, z, elevation: Math.asin(y) / RAD };
    },
  };
}
