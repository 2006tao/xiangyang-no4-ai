import * as THREE from "three";

// Existing façade glazing is made of rectangular faces, sometimes a continuous
// curtain wall. Derive coordinates from each connected panel, not a world grid.
export function paneCoordinates(geometry) {
  const pos = geometry.attributes.position;
  const ids = geometry.getIndex();
  if (!ids || geometry.attributes.pane) return;
  const groups = Int32Array.from({ length: pos.count }, (_, i) => i);
  const find = i => {
    while (groups[i] !== i) i = groups[i] = groups[groups[i]];
    return i;
  };
  for (let i = 0; i < ids.count; i += 3) {
    const a = find(ids.getX(i));
    groups[find(ids.getX(i+1))] = groups[find(ids.getX(i+2))] = a;
  }
  const boxes = new Map();
  for (let i = 0; i < pos.count; i++) {
    const id = find(i), x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
    if (!boxes.has(id)) boxes.set(id, {x, y, z, X:x, Y:y, Z:z});
    const b = boxes.get(id);
    b.x = Math.min(b.x,x); b.y = Math.min(b.y,y); b.z = Math.min(b.z,z);
    b.X = Math.max(b.X,x); b.Y = Math.max(b.Y,y); b.Z = Math.max(b.Z,z);
  }
  const uv = new Float32Array(pos.count * 4);
  for (let i = 0; i < pos.count; i++) {
    const b = boxes.get(find(i));
    const dx = b.X-b.x, dz = b.Z-b.z, h = b.Y-b.y;
    const w = Math.hypot(dx,dz);
    if (w < .5 || h < .62) continue;
    const u = dx > dz ? (pos.getX(i)-b.x)/dx : (pos.getZ(i)-b.z)/dz;
    uv.set([u, (pos.getY(i)-b.y)/h, w, h], 4*i);
  }
  geometry.setAttribute('pane', new THREE.BufferAttribute(uv, 4));
}

export const windowLight = `
  if (vPane.z > .45) {
    vec2 units = max(vec2(1.), floor(vPane.zw / vec2(1.85, 3.8) + .5));
    vec2 coord = vPane.xy * units;
    vec2 local = fract(coord);
    // Keep lighting stable across the triangles and window mullions of a room.
    vec2 tangent = normalize(vec2(worldN.z, -worldN.x) + vec2(.0001));
    if ((abs(tangent.x) > abs(tangent.y) ? tangent.x : tangent.y) < 0.) tangent *= -1.;
    vec2 center = p.xz + tangent * ((.5-local.x)*vPane.z/units.x);
    float level = p.y + (.5-local.y)*vPane.w/units.y;
    vec2 room = vec2(floor((center.x+center.y*.73)/6.),floor(level/3.8));
    float occupancy = noiseAt(room + 31., 256.) + .5;
    float shade = noiseAt(floor(center*2.) + floor(level), 256.);
    vec2 edge = min(vPane.xy, 1.-vPane.xy) * vPane.zw;
    float reveal = smoothstep(0., .21, min(edge.x,edge.y));
    diffuseColor.rgb *= .52 + .45 * reveal;
    float blinds = smoothstep(.45, .50, local.y + shade*.6);
    float rail = smoothstep(.935, .975, local.y) + .65*(1.-smoothstep(.02,.09,local.y));
    float upright = smoothstep(.00,.034,min(local.x,1.-local.x));
    float ceiling = smoothstep(.68,.73,local.y) * (1.-smoothstep(.81,.87,local.y));
    float tube = (1.-smoothstep(.002, .014, abs(local.y-.77))) * step(.12,local.x)*step(local.x,.88);
    float on = smoothstep(.37, .47, occupancy);
    vec3 tint = mix(vec3(1.,.62,.31), vec3(1.,.92,.74), smoothstep(.48,.95,occupancy));
    float falloff = (.46 + .5*local.y + .28*blinds + .45*ceiling + 1.15*tube) * (1.-.74*rail);
    float depth = .54 + .46*reveal;
    totalEmissiveRadiance += depth * upright * (1.+.45*shade) *
      (evening * tint * (.024 + on * .96 * falloff) + (1.-evening) * (.009 + .02*blinds) * skyTint);
  }
`;
