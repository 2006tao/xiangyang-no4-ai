import * as THREE from 'three';
import { paneCoordinates, windowLight } from './facades.js';

// One mipmapped noise tile, sampled in metres so the grain stays fixed while walking.
export function grainTexture() {
  const pixels = new Uint8Array(256 * 256);
  let seed = 437;
  for (let i = 0; i < pixels.length; i++) {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
    pixels[i] = seed >>> 24;
  }
  const tex = new THREE.DataTexture(pixels, 256, 256, THREE.RedFormat);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.generateMipmaps = true;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.magFilter = THREE.LinearFilter;
  tex.anisotropy = 8;
  tex.needsUpdate = true;
  return tex;
}

// Capture a low slice of the actual exterior once. Mip levels soften contact
// shadows around columns, trunks and kerbs without a per-frame depth pass.
function groundMask(renderer, root) {
  const mask = new THREE.WebGLRenderTarget(2048, 2048, {
    depthBuffer: false, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter,
  });
  const top = new THREE.OrthographicCamera(-320, 320, 320, -320, .1, 2);
  top.position.y = 2.38;
  top.rotation.x = -Math.PI/2;
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0);
  scene.overrideMaterial = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide });
  const prev = renderer.getRenderTarget();
  scene.add(root);
  try {
    renderer.setRenderTarget(mask);
    renderer.clear();
    renderer.render(scene, top);
  } finally {
    renderer.setRenderTarget(prev);
    scene.remove(root);
    scene.overrideMaterial.dispose();
  }
  return mask.texture;
}

// Albedo samples for broadleaf/willow/ginkgo/sakura/magnolia botanical sprays.
// Keep the embedded GLB maps as a fallback for offline bundles missing these sidecars.
async function loadSprays() {
  const loader = new THREE.TextureLoader();
  const maps = {};
  await Promise.all(['broadleaf', 'ginkgo', 'willow', 'sakura', 'magnolia'].map(async name => {
    try {
      const tex = await loader.loadAsync(new URL('./' + name + '.webp', import.meta.url).href);
      tex.flipY = false;
      tex.colorSpace = THREE.SRGBColorSpace;
      maps[name] = tex;
    } catch {
      console.warn('Using GLB foliage for', name);
    }
  }));
  return maps;
}

const finishes = {
  bark_dark: 'bark', tree_limewash: 'limewash', crest_relief: 'crest', crest_reveal: 'crest_groove', city_win_ribbon_dark: 'city', mingde_enamel: 'sign',
  stucco_cream: 'stone', granite_grey: 'stone', granite_warm: 'stone', gate_fired_clay: 'stone',
  mingde_grey_pier: 'stone', mingde_silver_panel: 'stone', white_marble: 'marble_ext',
  terracotta_red: 'stone', stone_base_tan: 'stone', han_riprap_stone: 'stone',
  city_facade_beige: 'stone', city_facade_grey: 'stone', city_facade_bluegrey: 'stone',
  paver_plaza: 'paving', plaza_grey_inlay: 'paving', concrete_sidewalk: 'paving',
  asphalt_worn: 'asphalt', paver_dark: 'paver_dark', lawn_grass: 'grass',
  arch_glass: 'glass', zhimei_spandrel: 'glass', gym_ribbon: 'glass', gold_metal: 'gold', steel_brushed: 'steel',
  hedge_purple: 'shrub', hedge_olive: 'shrub', island_olive: 'shrub', island_burgundy: 'shrub',
  leaf_camphor: 'shrub', leaf_ginkgo: 'shrub', leaf_shrub: 'shrub',
  dark_roof: 'roof', roof_blue_waterproof: 'roof', city_roof_terracotta: 'roof',
  atrium_oak_warm: 'int_oak', wood_lectern_oak: 'int_oak', canteen_table_oak: 'int_oak', classroom_desk_wood: 'int_oak', wood_slat: 'gate_wood', wood_stool_dark: 'int_oak',
  atrium_stone_wall: 'int_stone', atrium_marble_floor: 'int_marble',
  classroom_terrazzo: 'int_terrazzo', lab_floor_tile: 'int_terrazzo', corridor_terrazzo: 'corr_terrazzo', gym_terrazzo_floor: 'piloti_terrazzo',
  canteen_floor_tile: 'int_canteen',
  classroom_wall_white: 'int_wall', classroom_dado_grey: 'int_wall', gym_piloti_plaster: 'piloti_wall', interior_plaster_white: 'int_wall',
  chalkboard_green: 'int_board', desk_top_light: 'int_laminate', curtain_beige: 'int_fabric',
  locker_orange: 'int_locker', corridor_louver_blue: 'int_metal', dorm_stair_charcoal: 'int_metal',
  track_red: 'sports', court_blue: 'sports', court_green: 'sports', canteen_terrace_tile: 'sports',
  court_apron_red: 'sports', court_inner_blue: 'sports', court_inner_ochre: 'court_tan', court_play_green: 'sports',
  gym_blue_deck: 'sports', gym_court_blue_border: 'sports',
  soccer_turf: 'turf',
  suburban_field_earth: 'earth', suburban_field_olive: 'earth', suburban_field_tilled: 'earth',
  horizon_earth_muted: 'earth', dorm_swale_bed: 'earth', garden_mulch: 'earth',
  gym_maple_court: 'int_court', gym_gunmetal_shell: 'int_gym', gym_gunmetal_dark: 'int_gym',
};

// BV1Ga411x7DX 00:11: dry-hung stone has stacked, fine joints rather than brick bond.
const wallPanels = `
  if (abs(worldN.y) < .35) {
    float along = dot(p.xz, vec2(worldN.z, -worldN.x));
    vec2 grid = vec2(along, p.y)/vec2(1.18, .76);
    vec2 cell = fract(grid);
    vec2 aa = max(fwidth(grid), vec2(.001));
    vec2 border = min(cell,1.-cell);
    vec2 seam = (1.-smoothstep(vec2(.003), vec2(.004)+aa, border)) * min(vec2(1.), .013/aa);
    float slab = noiseAt(floor(grid)+.5, 256.);
    float run = noiseAt(vec2(along*.75,p.y*.035), 28.);
    float floorBand = 1. - smoothstep(.0, .42, fract(p.y / 3.8) * 3.8);
    // Suppress the baked staggered grout and retain subtle dry-hung Hubei stone slab variation.
    diffuseColor.rgb = mix(diffuseColor.rgb, panelTint, .88);
    normal = normalize(mix(normal, nonPerturbedNormal, .78));
    diffuseColor.rgb *= (1. + .11*slab + .08*run) * (1. - .50*max(seam.x,seam.y));
    diffuseColor.rgb *= 1. - (.075+.09*run)*exp(-cell.y*10.) - .045*floorBand*(.5+run);
  }
`;

// Coordinates of the plaza entrances and the existing circular planter in 学海.
const entranceLight = `
  if (evening > 0. && p.y < 5.) {
    vec2 offset = p.x < 0. ? p.xz - vec2(-44.4,18.5) : vec2(52.8,-2.5) - p.xz;
    vec2 lobby = mat2(.988,.154,-.154,.988) * offset;
    if (abs(lobby.y)<10. && abs(lobby.x-3.)<6.) {
      vec2 beam = vec2(lobby.x-2.6, lobby.y-clamp(round(lobby.y/5.),-1.,1.)*5.);
      float light = exp(-dot(beam,beam)/max(.25, 6.-p.y*1.4));
      float fascia = exp(-pow(abs(p.y-4.08),2.)*3. - .018*lobby.y*lobby.y);
      totalEmissiveRadiance += evening * diffuseColor.rgb * vec3(1.,.704,.426)
        * (.54*light + .46*fascia + .08) * (1.-smoothstep(8.,10.,abs(lobby.y)));
    }
  }
`;

// Local dusk/night response for real GLB eave downlights (Mingde/Zhizhen/Lide).
// Analytical nearest-fixture folding (zero arrays/loops, minimal nesting) for Intel UHD SIMD16.
const eaveLocalLights = `
  if (max(evening, dusk * .55) > .01 && p.y < 3.68) {
    vec2 ctr = p.z > 80. ? vec2(-23.62, 117.73) : (p.x < 0. ? vec2(-38.05, 49.09) : vec2(56.62, 32.44));
    vec2 rel = p.xz - ctr;
    vec2 ax = p.x < 0. ? vec2(.154, .988) : vec2(-.152, -.988);
    float along = dot(rel, ax), depth = rel.x * ax.y - rel.y * ax.x;
    // Clip behind closed doorway backing wall and fade smoothly outside portal span.
    float bounds = smoothstep(-1.10, -.35, depth) * (1. - smoothstep(4.2, 8.8, depth))
                 * (1. - smoothstep(6.6, 9.0, abs(along)));
    if (bounds > .005) {
      float sp = p.z > 80. ? 3.93 : 3.33;
      vec2 nearXZ = ctr + ax * (clamp(floor(along / sp) + .5, -1.5, 1.5) * sp);
      float ly = p.z > 80. ? 3.45 : 3.58;
      vec3 ld = vec3(nearXZ.x, ly, nearXZ.y) - p;
      float d2 = dot(ld, ld);
      vec3 ldir = ld * inversesqrt(max(d2, .05));
      // ld = lightPos - p, so ldir.y > 0 strictly below the ceiling downlight.
      float downCone = smoothstep(.18, .84, ldir.y);
      float direct = (1. / (1. + .11 * d2)) * downCone * max(dot(worldN, ldir), 0.) * 1.42;
      // Restrained indirect bounce on the recessed soffit around each fixture.
      float soffitBounce = smoothstep(.35, .90, -worldN.y) * (1. / (1. + .85 * d2)) * .30;
      totalEmissiveRadiance += max(evening, dusk * .55) * diffuseColor.rgb
        * vec3(1.0, .79, .52) * (direct + soffitBounce) * bounds;
    }
  }
`;

// Real streetlamp at [79.73, 5.23, 126.77] in front of Zhishan Rotunda (granite plinth & mid-band only).
const rotundaLampLight = `
  if (max(evening, dusk * .55) > .01 && p.y < 5.6) {
    vec3 rotL = vec3(79.73, 5.23, 126.77) - p;
    float rd2 = dot(rotL, rotL);
    if (rd2 < 340.) {
      totalEmissiveRadiance += max(evening, dusk * .55) * diffuseColor.rgb * vec3(1.0, .74, .44)
        * (1. / (1. + .022 * rd2)) * max(dot(worldN, rotL * inversesqrt(max(rd2, .25))), 0.) * .52;
    }
  }
`;

// Procedural winter snow overlay for upward-facing exterior surfaces when snowCover > 0.
const winterTopSnow = `
  if (snowCover > .01 && worldN.y > .48) {
    float drift = noiseAt(p.xz, 18.) * .6 + noiseAt(p.xz, 3.2) * .4;
    float cover = snowCover * smoothstep(.52, .84, worldN.y + drift * .28);
    vec3 snowCol = vec3(.84, .88, .94) + drift * .05;
    diffuseColor.rgb = mix(diffuseColor.rgb, snowCol, cover * .92);
    roughnessFactor = mix(roughnessFactor, .62, cover);
  }
`;

const surfaceDetail = {
  sign: '',
  crest: `
    float grainC = noiseAt(p.xz, 3.2);
    diffuseColor.rgb = vec3(.86, .82, .74) * (1. + .12 * grainC) * (.80 + .26 * max(worldN.y, 0.));
    roughnessFactor = .50;
    float crestLight = max(evening, dusk * 1.15);
    totalEmissiveRadiance += crestLight * diffuseColor.rgb * vec3(1.0, .66, .24)
      * (.65 + .65 * smoothstep(.8, 2.8, p.y));
    ${winterTopSnow}
  `,
  crest_groove: `
    diffuseColor.rgb = vec3(.14, .13, .12);
    roughnessFactor = .88;
    ${winterTopSnow}
  `,
  city: `
    vec2 grid = vec2((p.x+p.z)*.42,p.y/3.2);
    float occupied = noiseAt(floor(grid)+.5, 256.);
    float panel = smoothstep(.03,.12,min(fract(grid.x),1.-fract(grid.x)));
    totalEmissiveRadiance += evening * panel * smoothstep(.23,.34,occupied)
      * mix(vec3(.24,.235,.2),vec3(.47,.27,.11), step(.39,occupied));
  `,
  stone: `
    vec2 plane = vec2(p.x + .71*p.z, p.y + .27*p.z);
    float pores = noiseAt(plane, 1.9);
    float cloud = noiseAt(plane, 39.) + .5 * noiseAt(plane, 163.);
    float stain = noiseAt(vec2(plane.x, plane.y*.18), 51.);
    float base = 1. - smoothstep(.03, .55 + .22*stain, p.y);
    if (worldN.y > .70) normal = normalize(mix(normal, nonPerturbedNormal, .88));
    // Natural deep soffit & portal shade inside South Gate passageways (00_true_landing & 14_gate_portal_floor!)
    float inGate = smoothstep(149., 153., p.z) * (1. - smoothstep(161., 165., p.z)) * smoothstep(2., 8., p.x) * (1. - smoothstep(46., 52., p.x));
    float gateSoffit = inGate * (smoothstep(5.2, 8.2, p.y) * .28 + smoothstep(.4, 1.0, -worldN.y) * .36);
    float gateBase = inGate * (1. - smoothstep(.05, .85, p.y)) * .22;
    diffuseColor.rgb *= vec3(1.03, 1.00, .95) * (1. + .22*pores + .085*cloud + .058*stain) * (1. - .36*base - gateSoffit - gateBase);
    roughnessFactor = clamp(roughnessFactor + .11*pores + .14*base, .42, .96);
    ${winterTopSnow}
  `,
  marble_ext: `
    vec2 plane = vec2(p.x + .71*p.z, p.y + .27*p.z);
    float grain = noiseAt(p.xz, 3.2) * .6 + noiseAt(plane, 24.) * .4;
    float base = 1. - smoothstep(.05, .55, p.y);
    diffuseColor.rgb *= vec3(.72, .70, .66) * (1. + .18 * grain) * (1. - .26 * base);
    if (worldN.y > .72) {
      vec2 tile = fract(p.xz / .80);
      vec2 aa = max(fwidth(p.xz / .80), vec2(.002));
      float seam = 1. - smoothstep(.008, .016 + max(aa.x, aa.y), min(min(tile.x, 1.-tile.x), min(tile.y, 1.-tile.y)));
      float tone = noiseAt(floor(p.xz / .80) + .5, 256.);
      float damp = noiseAt(p.xz, 24.);
      diffuseColor.rgb *= (1. + .20 * tone + .08 * damp) * (1. - .30 * seam);
    }
    // Warm sculptural dusk uplighting on the carved marble School Crest Island disc!
    float dCrest = length(p.xz - vec2(20.83, 106.08));
    if (dCrest < 6.0 && p.y > .7) {
      float crestGlow = max(evening, dusk * 1.15) * (1. - smoothstep(4.2, 5.8, dCrest));
      totalEmissiveRadiance += crestGlow * diffuseColor.rgb * vec3(1.0, .66, .24) * (.72 + .68 * smoothstep(.8, 2.8, p.y));
    }
    roughnessFactor = clamp(.64 + .14 * grain, .48, .88);
    ${winterTopSnow}
  `,
  asphalt: `
    float grit = noiseAt(p.xz, 1.2) * .65 + noiseAt(p.xz, 5.5) * .35;
    float patchN = noiseAt(p.xz, 44.) + .6 * noiseAt(p.xz, 175.);
    // Crisp weathered dark-charcoal tarmac (matte, zero pale sky-blue mirror wash!)
    diffuseColor.rgb = vec3(.14, .148, .16) * (1. + .28 * grit + .18 * patchN);
    roughnessFactor = clamp(.84 + .12 * grit + .08 * patchN, .74, .97);
    ${winterTopSnow}
  `,
  paver_dark: `
    float speck = noiseAt(p.xz, 1.5);
    float patches = noiseAt(p.xz, 48.) + .6 * noiseAt(p.xz, 180.);
    // Authentic dark charcoal basalt tiles inside South Gate portal (preserving granite joints!), pale granite elsewhere
    float inSouthGate = smoothstep(147., 151., p.z) * (1. - smoothstep(163., 167., p.z)) * smoothstep(-4., 4., p.x) * (1. - smoothstep(52., 60., p.x));
    vec3 granite = diffuseColor.rgb * (1. + .30 * speck + .11 * patches);
    vec3 basalt = granite * vec3(.28, .30, .34);
    diffuseColor.rgb = mix(granite, basalt, inSouthGate);
    roughnessFactor = mix(clamp(roughnessFactor + .16*speck, .52, .94), clamp(.68 + .14*speck, .54, .88), inSouthGate);
    ${winterTopSnow}
  `,
  gold: `
    // Realistic gleaming brushed metallic gold with vertical sky-to-horizon anisotropic sheen!
    float brush = noiseAt(vec2((p.x + p.z) * 5.0, p.y * .45), 2.4);
    float band = sin((p.y * 2.2 + (p.x - p.z) * .35)) * .5 + .5;
    vec3 eyeG = normalize(vViewPosition);
    vec3 rayG = inverseTransformDirection(reflect(-eyeG, normal), viewMatrix);
    float sunG = pow(max(dot(rayG, normalize(solarDir)), 0.), 26.) * max(0., sunVisible);
    float fresG = pow(1. - abs(dot(eyeG, normal)), 2.2);
    vec3 goldGrad = mix(vec3(.58, .38, .08), vec3(1.0, .82, .32), .30 + .55 * band + .15 * brush);
    diffuseColor.rgb = goldGrad;
    roughnessFactor = clamp(.20 + .08 * brush, .14, .32);
    float warmDusk = max(evening, dusk * .85);
    totalEmissiveRadiance += goldGrad * (.18 + .35 * fresG) * max(0., sunVisible)
                           + vec3(1., .90, .52) * sunG * .85
                           + warmDusk * vec3(.95, .64, .20) * .85;
  `,
  gate_wood: `
    float grain = noiseAt(vec2((p.x + p.z) * .6, p.y * 2.2), 1.8) * .6 + noiseAt(p.xz, 6.5) * .4;
    float inGate = smoothstep(148., 152., p.z) * (1. - smoothstep(162., 166., p.z));
    float soffitShade = mix(1.0, .64, inGate * smoothstep(.2, .9, -worldN.y));
    // Warm sun-kissed cedar/teak timber slats (natural wood grain for 劝学长廊 & South Gate soffit!)
    diffuseColor.rgb = vec3(.58, .38, .21) * (.86 + .24 * grain) * soffitShade;
    roughnessFactor = .62;
  `,
  steel: `
    float brush = noiseAt(vec2(p.x + p.z, p.y * 2.5), 2.8);
    diffuseColor.rgb = vec3(.72, .74, .76) * (1. + .08 * brush);
    roughnessFactor = clamp(.34 + .08 * brush, .24, .48);
  `,
  roof: `
    float grain = noiseAt(p.xz, 12.) + .5 * noiseAt(p.xz, 48.);
    diffuseColor.rgb *= 1. + .08 * grain;
    ${winterTopSnow}
  `,
  paving: `
    float speck = noiseAt(p.xz, 1.6);
    float patches = noiseAt(p.xz, 68.) + .8*noiseAt(p.xz, 640.) + noiseAt(p.xz, 1700.);
    diffuseColor.rgb *= 1. + .34*speck + .11*patches;
    roughnessFactor = clamp(roughnessFactor + .17*speck + .10*patches, .47, .95);
    if (snowCover > .01 && worldN.y > .55) {
      // Shoveled central Zhishan Plaza promenade stays wet dark stone; edges and paths hold snow.
      vec2 pl = mat2(.98994, -.14152, .14152, .98994) * (vec2(p.x, -p.z) - vec2(20.83, -106.08));
      float cleared = (1. - smoothstep(7.5, 13.5, abs(pl.x))) * smoothstep(-64., -50., pl.y) * (1. - smoothstep(82., 96., pl.y));
      float drift = noiseAt(p.xz, 14.) * .55 + noiseAt(p.xz, 2.8) * .45;
      float cover = snowCover * clamp((.52 + .55 * drift) * (1. - .88 * cleared), 0., 1.);
      diffuseColor.rgb = mix(diffuseColor.rgb * mix(1., .68, snowCover * cleared), vec3(.84, .88, .94) + drift * .05, cover);
      roughnessFactor = mix(mix(roughnessFactor, .32, snowCover * cleared), .66, cover);
    }
  `,
  grass: `
    float tufts = noiseAt(p.xz, 19.) + .65*noiseAt(p.xz, 5.);
    float meadow = noiseAt(p.xz, 450.) + .7*noiseAt(p.xz, 1620.);
    // Vibrant lush spring Hubei campus lawn with subtle sunlit turf stripes & emerald richness!
    float mow = sin((p.x * .98 + p.z * .14) * .55) * .032;
    diffuseColor.rgb *= vec3(.90, 1.07, .85) * (1. + mow + .28*tufts + .24*meadow);
    diffuseColor.rgb += max(0., meadow)*vec3(.028, .042, .008);
    float radius = length(p.xz-vec2(35.,-62.));
    totalEmissiveRadiance += evening * diffuseColor.rgb * vec3(.91,.58,.19)
      * (1.-smoothstep(4.3,4.75,radius)) * (.2+exp(-.65*radius*radius));
    if (snowCover > .01) {
      float drift = noiseAt(p.xz, 22.) * .6 + noiseAt(p.xz, 4.5) * .4;
      float cover = snowCover * smoothstep(-.22, .22, .62 + drift);
      diffuseColor.rgb = mix(diffuseColor.rgb * vec3(.75, .78, .72), vec3(.85, .89, .95) + drift * .06, cover * .93);
      roughnessFactor = mix(roughnessFactor, .58, cover);
    }
  `,
  glass: `
    vec3 eye = normalize(vViewPosition);
    float isGround = 1. - smoothstep(3.4, 3.9, p.y);
    float pane = 0.;
    #ifdef CAMPUS_EXTERIOR_PANE
    if (vPane.z > .45) {
      vec2 gUnits = max(vec2(1.), floor(vPane.zw / vec2(1.85, 3.8) + .5));
      vec2 gCell = floor(vPane.xy * gUnits);
      pane = noiseAt(gCell + floor(p.xz * .15) * 13. + .5, 256.);
      // Subtle mullion-aligned warpage on planar curtain walls only; curved drums stay smooth.
      vec3 gTilt = mat3(viewMatrix) * vec3(pane * .012, pane * .008, -pane * .012);
      normal = normalize(normal + gTilt * (1. - .35 * isGround));
    }
    #endif
    vec3 ray = inverseTransformDirection(reflect(-eye, normal), viewMatrix);
    float ndotv = clamp(abs(dot(eye, normal)), 0., 1.);
    float fresnel = pow(1. - ndotv, 5.);
    float coat = pow(1. - ndotv, 2.2);
    // Neutral-cool architectural low-E base tint; distinct from dark matte mullions.
    diffuseColor.rgb = vec3(.028, .045, .059) * (.92 + .16 * pane);
    roughnessFactor = .045;
    float glassOcc = 1.;
    float isEntry = 0.;
    #ifdef CAMPUS_EXTERIOR_PANE
    isEntry = isGround;
    if (vPane.z > .45) {
      vec2 pEdge = min(vPane.xy, 1. - vPane.xy) * vPane.zw;
      float frameAO = .76 + .24 * smoothstep(0., .16, min(pEdge.x, pEdge.y));
      // Overhang soffit blocks upward sky reflection near top of 1F recessed entries; relaxes obliquely.
      float eaveBlock = isGround * smoothstep(.42, .99, vPane.y) * smoothstep(-.12, .32, ray.y) * (.45 + .55 * ndotv);
      glassOcc *= frameAO * (1. - .30 * eaveBlock);
    }
    if (isGround > .01) {
      vec2 rH = normalize(ray.xz + vec2(1e-4));
      vec2 uvNear = vec2(p.x + rH.x * 4.5, -(p.z + rH.y * 4.5)) / 640. + .5;
      vec2 uvMid  = vec2(p.x + rH.x * 9.5, -(p.z + rH.y * 9.5)) / 640. + .5;
      float occRay = (.55 * textureLod(footprint, uvNear, 2.).r + .45 * textureLod(footprint, uvMid, 3.).r)
                   * (1. - smoothstep(.08, .48, ray.y));
      glassOcc *= 1. - .18 * isGround * occRay;
    }
    #endif
    float entryBase = mix(1.12, 1.42, smoothstep(.06, .52, coat));
    float glassReflGain = mix(1.42, entryBase, isEntry) * (1. + 1.85 * coat) * glassOcc;
    float sunSpec = pow(max(dot(ray, normalize(solarDir)), 0.), 96.) * max(0., sunVisible) * glassOcc;
    totalEmissiveRadiance += vec3(1., .96, .88) * sunSpec * (.18 + .72 * fresnel);
    // Subtle local dusk/night response from real GLB streetlamp & under-eave downlights.
    float gNight = max(evening, dusk * .55);
    if (gNight > .01) {
      vec3 rotL = vec3(79.73, 5.23, 126.77) - p;
      float rd2 = dot(rotL, rotL);
      if (rd2 < 360.) {
        vec3 ldir = rotL * inversesqrt(max(rd2, .25));
        float atten = 1. / (1. + .015 * rd2);
        float face = max(dot(worldN, ldir), 0.);
        float spec = pow(max(dot(ray, ldir), 0.), 10.);
        totalEmissiveRadiance += gNight * vec3(1.0, .74, .44) * atten * (face * .028 + spec * .045);
      }
      vec2 mdRel = p.xz - vec2(-38.05, 49.09);
      vec2 zzRel = p.xz - vec2(-23.70, 117.70);
      vec2 ldRel = p.xz - vec2(56.62, 32.44);
      if (p.y < 3.9 && (dot(mdRel, mdRel) < 120. || dot(zzRel, zzRel) < 120. || dot(ldRel, ldRel) < 120.)) {
        float topWash = smoothstep(.8, 3.55, p.y);
        totalEmissiveRadiance += gNight * vec3(1.0, .76, .48) * topWash * (.026 + .035 * coat);
      }
    }
  `,
  bark: `
    float ridge = noiseAt(vec2((p.x+p.z)*1.5, p.y*.26), 6.5) * .68 + noiseAt(vec2((p.x-p.z)*2.4, p.y*.55), 3.4) * .32;
    float moss = (1. - smoothstep(.15, 1.35, p.y)) * smoothstep(.02, .30, noiseAt(p.xz, 8.5));
    diffuseColor.rgb = mix(diffuseColor.rgb * vec3(1.08, 1.02, .96) * (1. + .55*ridge), vec3(.14, .20, .09), moss * .36);
    float spot = exp(-.28*dot(p.xz-vec2(35.,-62.),p.xz-vec2(35.,-62.))-.21*p.y);
    totalEmissiveRadiance += evening * spot * diffuseColor.rgb * vec3(2.,1.18,.49);
    roughnessFactor = .93;
    ${winterTopSnow}
  `,
  limewash: `
    float fissure = noiseAt(vec2((p.x+p.z)*1.6, p.y*.22), 5.8);
    float chalk = noiseAt(vec2(p.x-p.z, p.y*.75), 11.5);
    float grain = noiseAt(vec2(p.x+p.z, p.y), 2.8);
    float splash = 1. - smoothstep(.03, .30 + .16*chalk, p.y);
    float topFade = smoothstep(.98 + .14*chalk + .07*fissure, 1.19, p.y);
    vec3 barkPeek = vec3(.21, .18, .15) * (.82 + .55*fissure);
    vec3 wash = vec3(.72, .70, .66) * (.86 + .22*chalk + .16*grain);
    wash = mix(wash, barkPeek, smoothstep(.06, .34, fissure) * .56);
    wash = mix(wash, vec3(.32, .28, .22), splash * .62);
    diffuseColor.rgb = mix(wash, barkPeek, topFade);
    roughnessFactor = .95;
    ${winterTopSnow}
  `,
  shrub: `
    // Proper world-meter scales on 256px grain texture (4-14cm organic foliage clumps, ZERO waffle dots!)
    vec2 r1 = mat2(.80, -.60, .60, .80) * p.xz;
    vec2 r2 = mat2(.42, .91, -.91, .42) * (p.xz + vec2(p.y * .68, -p.y * .52));
    float leaf = noiseAt(r1 + vec2(p.y * .55, p.y * .32), 11.5);
    float clump = noiseAt(r2, 30.0);
    float fine = noiseAt(r1 - vec2(p.y * .85), 5.5);
    vec3 microN = normalize(vec3(leaf * .65 + fine * .35, (clump - leaf) * .55, (fine - leaf) * .65));
    normal = normalize(normal + mat3(viewMatrix) * microN * .52);
    float pocket = smoothstep(-.42, .36, leaf * .55 + clump * .25 + fine * .20);
    float topSun = smoothstep(-.15, .85, worldN.y);
    float heightAO = .48 + .50 * smoothstep(.06, 1.05, p.y) + .18 * topSun;
    diffuseColor.rgb *= heightAO * (.56 + .76 * pocket) * (1. + .28 * clump);
    diffuseColor.rgb += vec3(.026, .036, .008) * topSun * pocket * max(0., sunVisible);
    roughnessFactor = clamp(.86 - .16 * pocket, .66, .96);
    if (snowCover > .01) {
      float cap = snowCover * smoothstep(.18, .72, worldN.y + clump * .35);
      diffuseColor.rgb = mix(diffuseColor.rgb * vec3(.78, .82, .84), vec3(.84, .88, .94), cap * .88);
      roughnessFactor = mix(roughnessFactor, .62, cap);
    }
  `,
  leaf: `
    float variation = noiseAt(p.xz + .3*p.y, 490.) + .61*noiseAt(p.zy + .42*p.x, 90.);
    // Procedural 3D leaf-cluster micro-normal relief gives close-up foliage sculpted 3D depth instead of flat planes!
    float microA = noiseAt(p.xz + vec2(p.y * .85, -p.y * .45), 14.0);
    float microB = noiseAt(p.zy + vec2(-p.x * .72, p.x * .58), 8.5);
    vec3 leafMicroN = normalize(vec3(microA, (microA - microB) * .75, microB));
    normal = normalize(normalize(vNormal) + mat3(viewMatrix) * leafMicroN * .34);
    float through = max(dot(-normalize(vViewPosition), mat3(viewMatrix)*solarDir), 0.);
    float uplight = exp(-.084*dot(p.xz-vec2(35.,-62.),p.xz-vec2(35.,-62.)));
    totalEmissiveRadiance += evening * uplight * diffuseColor.rgb * vec3(2.25,1.5,.55);
    float outer = smoothstep(2.0, 9.2, p.y);
    // Complement baked per-vertex Canopy AO (COLOR_0) + 3D cluster micro-pockets for true volumetric depth!
    float pocket = .88 + .26 * smoothstep(-.35, .38, microA * .6 + microB * .4);
    float crownLift = (.76 + .26 * outer + .18 * max(worldN.y, 0.)) * pocket;
    diffuseColor.rgb *= leafSpeciesTint * (crownLift + .26*variation);
    totalEmissiveRadiance += diffuseColor.rgb * leafSubsurfaceTint
      * (.042 + .44*pow(through, 3.0)) * max(0., sunVisible);
    if (snowCover > .01) {
      float frost = snowCover * smoothstep(.05, .75, worldN.y + .25 * outer + .22 * variation);
      vec3 winterLeaf = mix(diffuseColor.rgb * vec3(.72, .78, .76), vec3(.85, .89, .95), frost * .82);
      diffuseColor.rgb = mix(diffuseColor.rgb, winterLeaf, snowCover);
    }
  `,
  // Interior finishes: restore warm oak, marble, terrazzo, maple court & cozy indoor bounce lighting.
  int_oak: `
    float grain = noiseAt(vec2(p.x * .35 + p.z * .35, p.y * 2.8 + p.z * 2.4), 1.4) * .55
                + noiseAt(vec2(p.x + p.z, p.y * .4), 7.) * .45;
    float plank = smoothstep(.02, .08, min(fract(p.x * 4.5 + p.z * 4.5), 1. - fract(p.x * 4.5 + p.z * 4.5)));
    diffuseColor.rgb = vec3(.56, .37, .21) * (.86 + .22 * grain) * (.92 + .08 * plank);
    roughnessFactor = clamp(.38 + .12 * grain, .26, .58);
    totalEmissiveRadiance += diffuseColor.rgb * vec3(.34, .27, .19) * (.55 + .45 * max(worldN.y, 0.));
  `,
  int_stone: `
    float vein = noiseAt(vec2(p.x + p.z, p.y * 2.6), 4.5) * .6 + noiseAt(p.xy + p.z, 18.) * .4;
    vec2 tile = fract(vec2(p.x + p.z, p.y) / vec2(1.2, .6));
    float seam = 1. - .10 * (1. - smoothstep(.01, .025, min(min(tile.x, 1.-tile.x), min(tile.y, 1.-tile.y))));
    diffuseColor.rgb = vec3(.78, .74, .67) * (1. + .12 * vein) * seam;
    roughnessFactor = clamp(.56 + .10 * vein, .42, .76);
    totalEmissiveRadiance += diffuseColor.rgb * vec3(.28, .24, .19);
  `,
  int_marble: `
    float vein = noiseAt(p.xz, 18.) * .6 + noiseAt(p.xz, 6.5) * .4;
    vec2 grid = fract(p.xz / .85);
    float seam = 1. - .09 * (1. - smoothstep(.01, .022, min(min(grid.x, 1.-grid.x), min(grid.y, 1.-grid.y))));
    diffuseColor.rgb = vec3(.84, .79, .71) * (1. + .12 * vein) * seam;
    roughnessFactor = clamp(.44 + .08 * vein, .36, .58);
    totalEmissiveRadiance += diffuseColor.rgb * vec3(.28, .24, .18);
  `,
  int_terrazzo: `
    if (worldN.y > .35) {
      float chip = noiseAt(p.xz, 3.2);
      float fine = noiseAt(mat2(.8,-.6,.6,.8) * p.xz, 1.1);
      float cloud = noiseAt(p.xz, 28.);
      float darkChip = smoothstep(.16, .34, chip);
      float lightChip = smoothstep(.20, .38, -fine);
      vec2 grid = fract(p.xz / 1.15);
      float joint = 1. - .20 * (1. - smoothstep(.008, .020, min(min(grid.x, 1.-grid.x), min(grid.y, 1.-grid.y))));
      vec3 base = vec3(.72, .67, .58) * (1. + .10 * cloud);
      base = mix(base, vec3(.24, .22, .19), darkChip * .56);
      base = mix(base, vec3(.88, .84, .76), lightChip * .32);
      diffuseColor.rgb = base * joint;
      roughnessFactor = clamp(.22 + .12 * darkChip + .06 * cloud, .16, .38);
      totalEmissiveRadiance += diffuseColor.rgb * vec3(.20, .16, .11);
    } else {
      float plaster = noiseAt(p.xz, 8.0);
      diffuseColor.rgb = vec3(.86, .83, .77) * (1. + .05 * plaster);
      roughnessFactor = .84;
      totalEmissiveRadiance += diffuseColor.rgb * vec3(.18, .15, .11);
    }
  `,
  corr_terrazzo: `
    if (worldN.y > .35) {
      // Authentic warm Hubei campus speckled terrazzo with crisp daytime louver sunbars streaming across open corridors!
      float chip = noiseAt(p.xz, 3.2);
      float fine = noiseAt(mat2(.8,-.6,.6,.8) * p.xz, 1.1);
      float cloud = noiseAt(p.xz, 28.);
      float darkChip = smoothstep(.16, .34, chip);
      float lightChip = smoothstep(.20, .38, -fine);
      vec2 grid = fract(p.xz / 1.15);
      float joint = 1. - .20 * (1. - smoothstep(.008, .020, min(min(grid.x, 1.-grid.x), min(grid.y, 1.-grid.y))));
      vec3 base = vec3(.74, .67, .56) * (1. + .10 * cloud);
      base = mix(base, vec3(.24, .21, .18), darkChip * .56);
      base = mix(base, vec3(.90, .85, .76), lightChip * .32);
      diffuseColor.rgb = base * joint;
      roughnessFactor = clamp(.18 + .12 * darkChip + .06 * cloud, .12, .36);
      float slatPhase = fract((p.z * 3.55 - p.x * .62));
      float slatBand = smoothstep(.18, .30, slatPhase) * (1. - smoothstep(.62, .74, slatPhase));
      float inCorrFloor = smoothstep(3.8, 4.1, p.y) * (1. - smoothstep(16.0, 17.0, p.y));
      float sunSlats = inCorrFloor * slatBand * max(0., sunVisible) * .42;
      totalEmissiveRadiance += diffuseColor.rgb * (vec3(.22, .17, .11) + vec3(.95, .78, .50) * sunSlats);
    } else {
      float plaster = noiseAt(p.xz, 8.0);
      diffuseColor.rgb = vec3(.86, .83, .77) * (1. + .05 * plaster);
      roughnessFactor = .84;
      totalEmissiveRadiance += diffuseColor.rgb * vec3(.18, .15, .11);
    }
  `,
  piloti_terrazzo: `
    // Authentic warm beige-grey salt-and-pepper Gym piloti terrazzo (counters blue sky hemi-wash in covered shade!)
    float chip = noiseAt(p.xz, 2.8);
    float fine = noiseAt(mat2(.8,-.6,.6,.8) * p.xz, 1.0);
    float cloud = noiseAt(p.xz, 22.);
    float darkChip = smoothstep(.14, .34, chip);
    float lightChip = smoothstep(.20, .38, -fine);
    vec2 grid = fract(p.xz / 1.40);
    float joint = 1. - .22 * (1. - smoothstep(.008, .020, min(min(grid.x, 1.-grid.x), min(grid.y, 1.-grid.y))));
    // Covered roof shade deepens inside piloti (p.z > -2) and brightens smoothly toward the sunlit basketball court opening (p.z < -14)!
    float openGlow = 1. - smoothstep(-14.0, -2.0, p.z);
    float roofAO = mix(.56, .96, openGlow);
    vec3 base = vec3(.68, .60, .49) * (1. + .12 * cloud) * roofAO;
    base = mix(base, vec3(.22, .19, .16), darkChip * .58);
    base = mix(base, vec3(.84, .78, .69), lightChip * .30);
    diffuseColor.rgb = base * joint;
    roughnessFactor = clamp(.24 + .10 * darkChip, .18, .40);
    vec3 eyeP = normalize(vViewPosition);
    float fresP = pow(1. - abs(dot(eyeP, normal)), 2.8);
    // Warm sunlit concrete bounce cancels icy blue hemisphere cast in covered shade + crisp glossy opening reflection!
    totalEmissiveRadiance += diffuseColor.rgb * vec3(.28, .22, .14) * (.65 + .35 * openGlow) * max(0., sunVisible)
                           + vec3(.42, .40, .36) * fresP * (.18 + .55 * openGlow) * max(0., sunVisible);
  `,
  piloti_wall: `
    float plaster = noiseAt(vec2(p.x + p.z, p.y), 5.5);
    float baseAO = .46 + .54 * smoothstep(.04, .65, p.y);
    float ceilAO = .62 + .38 * smoothstep(.0, .75, max(0., 4.65 - p.y));
    float soffitDark = mix(1.0, .54, smoothstep(.4, .9, -worldN.y));
    diffuseColor.rgb = vec3(.78, .74, .68) * (1. + .08 * plaster) * baseAO * ceilAO * soffitDark;
    roughnessFactor = .84;
    totalEmissiveRadiance += diffuseColor.rgb * vec3(.14, .11, .08) * max(0., sunVisible);
  `,
  int_board: `
    float chalk = noiseAt(vec2(p.x + p.z, p.y * 1.4), 16.) * .6 + noiseAt(vec2(p.x + p.z, p.y), 4.5) * .4;
    diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.22, .32, .25), smoothstep(.04, .38, chalk) * .28);
    roughnessFactor = .84;
  `,
  int_laminate: `
    float grain = noiseAt(p.xz, 6.0);
    diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.78, .75, .69), .55) * (1. + .06 * grain);
    roughnessFactor = .44;
    totalEmissiveRadiance += diffuseColor.rgb * vec3(.12, .11, .09);
  `,
  int_fabric: `
    float fold = sin((p.x + p.z) * 28.) * .06 + noiseAt(vec2(p.x + p.z, p.y), 3.0) * .08;
    diffuseColor.rgb *= 1. + fold;
    roughnessFactor = .92;
  `,
  int_locker: `
    float along = dot(p.xz, vec2(worldN.z, -worldN.x));
    vec2 door = fract(vec2(along / .36, p.y / .44));
    float gap = 1. - .22 * (1. - smoothstep(.018, .042, min(min(door.x, 1.-door.x), min(door.y, 1.-door.y))));
    float coat = noiseAt(vec2(along, p.y), 8.0);
    diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.78, .31, .05), .55) * gap * (1. + .08 * coat);
    roughnessFactor = .36;
  `,
  int_metal: `
    float grain = noiseAt(vec2(p.x + p.z, p.y * .4), 6.0);
    diffuseColor.rgb *= 1. + .09 * grain;
    roughnessFactor = clamp(.46 + .08 * grain, .34, .62);
  `,
  sports: `
    float grit = noiseAt(p.xz, 2.6) * .65 + noiseAt(p.xz, 18.) * .35;
    diffuseColor.rgb *= 1. + .16 * grit;
    roughnessFactor = clamp(.74 + .12 * grit, .58, .90);
    ${winterTopSnow}
  `,
  court_tan: `
    float grit = noiseAt(p.xz, 2.4) * .65 + noiseAt(p.xz, 16.) * .35;
    diffuseColor.rgb = vec3(.78, .60, .38) * (1. + .14 * grit);
    roughnessFactor = clamp(.76 + .10 * grit, .62, .90);
    ${winterTopSnow}
  `,
  turf: `
    float stripe = step(.5, fract(p.z / 7.5)) * .08;
    float blade = noiseAt(p.xz, 3.0) * .6 + noiseAt(p.xz, 22.) * .4;
    diffuseColor.rgb *= (1. + stripe + .18 * blade);
    roughnessFactor = .86;
    ${winterTopSnow}
  `,
  earth: `
    // Suburban Hubei farmland patchwork: muted ochre/earth-brown/olive rectangular plots & tracks!
    vec2 plot = floor(p.xz / vec2(78., 54.));
    float pId = noiseAt(plot + .5, 256.);
    vec3 plotTint = pId < -.16 ? vec3(.84, .76, .60) : (pId > .16 ? vec3(.72, .82, .62) : vec3(.96, .92, .80));
    vec2 pf = fract(p.xz / vec2(78., 54.));
    float track = 1. - .18 * (1. - smoothstep(.015, .035, min(min(pf.x, 1.-pf.x), min(pf.y, 1.-pf.y))));
    float furrow = sin((p.x * .9 + p.z * .4) * 3.2) * .045;
    float clod = noiseAt(p.xz, 14.) * .6 + noiseAt(p.xz, 65.) * .4;
    diffuseColor.rgb *= plotTint * track * (1. + furrow + .22 * clod);
    roughnessFactor = .94;
    ${winterTopSnow}
  `,
  int_canteen: `
    float speck = noiseAt(p.xz, 3.5);
    diffuseColor.rgb *= vec3(1.04, .98, .90) * (1. + .12 * speck);
    roughnessFactor = clamp(.30 + .08 * speck, .22, .44);
    totalEmissiveRadiance += diffuseColor.rgb * vec3(.20, .17, .12);
  `,
  int_wall: `
    float plaster = noiseAt(vec2(p.x + p.z, p.y), 6.5);
    float ly = fract(p.y / 3.8) * 3.8;
    float floorAO = .66 + .34 * smoothstep(.0, .65, ly);
    float ceilAO = .74 + .26 * smoothstep(.0, .60, max(0., 3.55 - ly));
    float sideGrad = .88 + .12 * (worldN.x * .5 + .5);
    diffuseColor.rgb *= vec3(.98, .95, .90) * (1. + .08 * plaster) * floorAO * ceilAO * sideGrad;
    totalEmissiveRadiance += diffuseColor.rgb * vec3(.12, .10, .08);
  `,
  int_court: `
    float strip = noiseAt(vec2(floor(p.z * 9.0) + .5, p.x * .35), 24.) * .65 + noiseAt(p.xz * 5., 1.8) * .35;
    float plankEdge = 1. - .09 * (1. - smoothstep(.04, .12, min(fract(p.z * 9.), 1. - fract(p.z * 9.))));
    diffuseColor.rgb = vec3(.66, .42, .19) * (1. + .18 * strip) * plankEdge;
    roughnessFactor = clamp(.40 + .08 * strip, .32, .52);
    totalEmissiveRadiance += diffuseColor.rgb * vec3(.34, .23, .12);
  `,
  int_gym: `
    float grain = noiseAt(vec2(p.x + p.z, p.y), 6.);
    diffuseColor.rgb *= 1. + .08 * grain;
    totalEmissiveRadiance += diffuseColor.rgb * vec3(.12, .11, .10);
  `,
};

export async function detailSurfaces(root, sky, renderer, night, windTime, snow, dusk) {
  const sprays = await loadSprays();
  const seen = new Set();
  const extGlassCache = new Map();
  const uniforms = {
    evening: night,
    dusk: dusk || { value: 0 },
    snowCover: snow || { value: 0 },
    windTime: windTime || { value: 0 },
    footprint: { value: groundMask(renderer, root) },
    surfaceGrain: sky.grain,
    horizonTint: sky.bottomColor,
    skyTint: sky.midColor,
    solarDir: sky.sunDir,
    sunVisible: sky.daylight,
  };
  let atriumMarbleMat = null;
  root.traverse(obj => {
    let mat = obj.material;
    const ownerName = (obj.parent?.name || '') + ' ' + (obj.name || '');
    // Replace outdoor white_marble on Zhimei Atrium reception desk with warm indoor honed marble (zero skybox blue leak!)
    if (mat?.name === 'white_marble' && /Zhimei_Atrium/.test(ownerName)) {
      if (!atriumMarbleMat) {
        atriumMarbleMat = mat.clone();
        atriumMarbleMat.name = 'atrium_marble_floor';
      }
      mat = obj.material = atriumMarbleMat;
    }
    const exterior = /(Campus_|Zhimei_Louvered|JingzhouPrimary_|SouthGate_)/.test(ownerName);
    const glazing = exterior && ['arch_glass','zhimei_spandrel'].includes(mat?.name);
    if (glazing) {
      paneCoordinates(obj.geometry);
      let shared = extGlassCache.get(mat.uuid);
      if (!shared) {
        shared = mat.clone();
        extGlassCache.set(mat.uuid, shared);
      }
      mat = obj.material = shared;
    }
    if (!mat || seen.has(mat)) return;
    seen.add(mat);
    const kind = mat.name.startsWith('spray_') ? 'leaf' : finishes[mat.name];
    if (!kind) return;
    // Calibrate live dynamic PMREM reflections per architectural material class
    if ((kind.startsWith('int_') || kind.startsWith('piloti_') || kind === 'corr_terrazzo' || kind === 'gate_wood') && 'envMapIntensity' in mat) {
      mat.envMapIntensity = kind === 'piloti_terrazzo' || kind === 'corr_terrazzo' ? 0.36 : 0.14;
    } else if (kind === 'glass') {
      mat.roughness = 0.045;
      mat.metalness = 0.0;
      // Only transparent closed arch_glass shells use FrontSide; single-sided opaque gym_ribbon stays DoubleSide.
      if (mat.name === 'arch_glass') mat.side = THREE.FrontSide;
      if ('envMapIntensity' in mat) mat.envMapIntensity = 1.0;
    } else if (kind === 'stone' || kind === 'paving' || kind === 'marble_ext') {
      if ('envMapIntensity' in mat) mat.envMapIntensity = kind === 'marble_ext' ? 0.72 : 0.54;
    } else if (kind === 'asphalt' || kind === 'paver_dark') {
      if ('envMapIntensity' in mat) mat.envMapIntensity = 0.22;
    } else if (kind === 'gold') {
      mat.metalness = 0.78;
      mat.roughness = 0.20;
      if ('envMapIntensity' in mat) mat.envMapIntensity = 1.25;
    } else if (kind === 'steel') {
      mat.metalness = 0.62;
      mat.roughness = 0.30;
      if ('envMapIntensity' in mat) mat.envMapIntensity = 0.82;
    }
    const isWillow = mat.name === 'spray_willow';
    const isSakura = mat.name.includes('sakura');
    const isMagnolia = mat.name.includes('magnolia');
    const isGinkgo = mat.name.includes('ginkgo');
    if (kind === 'leaf') {
      const key = isGinkgo ? 'ginkgo' : isWillow ? 'willow' : isSakura ? 'sakura' : isMagnolia ? 'magnolia' : 'broadleaf';
      if (sprays[key]) {
        sprays[key].anisotropy = Math.min(16, renderer?.capabilities?.getMaxAnisotropy?.() || mat.map?.anisotropy || 8);
        mat.map = sprays[key];
        mat.alphaTest = isWillow ? .24 : isSakura ? .28 : .30;
      }
      mat.depthWrite = true;
      mat.alphaToCoverage = true;
    }
    const panels = ['stucco_cream', 'granite_grey'].includes(mat.name);
    const portal = ['mingde_grey_pier', 'mingde_silver_panel', 'mingde_enamel', 'paver_plaza'].includes(mat.name);
    const eaveLight = ['stucco_cream', 'granite_grey', 'mingde_silver_panel', 'mingde_grey_pier', 'paver_plaza'].includes(mat.name);
    const existing = mat.onBeforeCompile;
    const key = mat.customProgramCacheKey();
    const soften = ['stucco_cream', 'granite_grey', 'paver_plaza', 'granite_warm'].includes(mat.name);
    if (soften && mat.normalMap) mat.normalScale.multiplyScalar(.58);
    const granite = mat.name === 'granite_grey';
    const leafSpeciesTint = isSakura ? 'vec3(1.06, .98, 1.03)' : isMagnolia ? 'vec3(1.01, 1.03, .98)' : isGinkgo ? 'vec3(1.06, 1.01, .86)' : 'vec3(.94, 1.04, .89)';
    const leafSubsurfaceTint = isSakura ? 'vec3(1.0, .74, .84)' : isMagnolia ? 'vec3(.96, .94, .80)' : isGinkgo ? 'vec3(1.0, .86, .34)' : 'vec3(.82, .84, .34)';
    mat.customProgramCacheKey = () => key + kind + soften + panels + glazing + portal + eaveLight + granite + isWillow + isSakura + isMagnolia + isGinkgo;
    mat.onBeforeCompile = (shader, renderer) => {
      existing.call(mat, shader, renderer);
      Object.assign(shader.uniforms, uniforms);
      if (kind === 'leaf') {
        // Gentle real-time breeze sway on foliage tips (stronger pendulum on weeping willow)
        const amp = isWillow ? '.085' : '.032';
        const spd = isWillow ? '1.35' : '1.75';
        shader.vertexShader = 'uniform float windTime;\n' + shader.vertexShader.replace('#include <begin_vertex>', `
          #include <begin_vertex>
          vec4 windW = vec4(transformed, 1.);
          #ifdef USE_INSTANCING
            windW = instanceMatrix * windW;
          #endif
          vec3 wp0 = (modelMatrix * windW).xyz;
          float gust = sin(windTime * ${spd} + wp0.x * .23 + wp0.z * .19) * .65
                     + sin(windTime * 2.9 + wp0.z * .51 - wp0.x * .37) * .35;
          float bend = smoothstep(1.6, 8.2, wp0.y) * ${amp};
          transformed.x += gust * bend;
          transformed.z += cos(windTime * 1.4 + wp0.x * .29) * bend * .55;
        `);
        // A slight negative LOD bias keeps gaps between leaves without disabling mip filtering.
        shader.fragmentShader = shader.fragmentShader.replace('#include <map_fragment>', `
          vec4 spray = texture2D(map, vMapUv, -.62);
          diffuseColor *= vec4(spray.rgb / max(.62, spray.a), spray.a);
        `);
      }
      if (glazing) {
        shader.vertexShader = 'attribute vec4 pane; varying vec4 vPane;\n' + shader.vertexShader.replace(
          '#include <begin_vertex>', '#include <begin_vertex>\nvPane = pane;');
        shader.fragmentShader = '#define CAMPUS_EXTERIOR_PANE\nvarying vec4 vPane;\n' + shader.fragmentShader;
      }
      if (kind === 'bark') {
        // World-space axial bark UVs (prevents diagonal branch stretch and enables static bark batching).
        shader.vertexShader = shader.vertexShader.replace('#include <uv_vertex>', `
          #include <uv_vertex>
          vec4 barkW = vec4(position, 1.);
          #ifdef USE_INSTANCING
            barkW = instanceMatrix * barkW;
          #endif
          vec3 bp = (modelMatrix * barkW).xyz;
          vec2 barkUV = vec2((bp.x + bp.z) * 1.05, bp.y * .68);
          vMapUv = barkUV;
          #ifdef USE_NORMALMAP
            vNormalMapUv = barkUV;
          #endif
        `);
      }
      shader.vertexShader = 'varying vec3 surfacePos;\n' + shader.vertexShader.replace(
        '#include <project_vertex>', `#include <project_vertex>
        vec4 surfWorld = vec4(transformed, 1.);
        #ifdef USE_INSTANCING
          surfWorld = instanceMatrix * surfWorld;
        #endif
        surfacePos = (modelMatrix * surfWorld).xyz;`);
      if (kind === 'glass') {
        shader.fragmentShader = shader.fragmentShader.replace(
          '#include <lights_fragment_maps>',
          `#include <lights_fragment_maps>
          // Counteract scene.environmentIntensity night drop so live PMREM sky retains physical mirror reflectance at dusk/night.
          float mirrorComp = clamp(.64 / max(envMapIntensity, .045), 1.0, 9.5);
          material.specularColor = vec3(clamp(glassReflGain * .095, .044, .20));
          radiance *= clamp(glassReflGain, .48, 2.75) * mirrorComp;
          iblIrradiance *= clamp(glassOcc, .45, 1.0);`
        );
      }
      shader.fragmentShader = `
        varying vec3 surfacePos;
        uniform sampler2D surfaceGrain, footprint;
        uniform vec3 horizonTint, skyTint, solarDir;
        uniform float sunVisible, evening, dusk, snowCover;
        float noiseAt(vec2 p, float scale) { return texture2D(surfaceGrain, p/scale).r - .5; }
      ` + shader.fragmentShader.replace('#include <normal_fragment_maps>', `
        #include <normal_fragment_maps>
        vec3 p = surfacePos;
        vec3 worldN = inverseTransformDirection(nonPerturbedNormal, viewMatrix);
        ${soften ? 'diffuseColor.rgb = mix(diffuseColor.rgb, sqrt(diffuseColor.rgb * .37), .68);' : ''}
        ${panels ? 'vec3 panelTint = ' + (granite ? 'vec3(.318,.304,.286);' : 'vec3(.516,.476,.419);') + wallPanels : ''}
        ${kind === 'leaf' ? `vec3 leafSpeciesTint = ${leafSpeciesTint}; vec3 leafSubsurfaceTint = ${leafSubsurfaceTint};` : ''}
        ${surfaceDetail[kind]}
        ${portal ? entranceLight : ''}
        ${eaveLight ? eaveLocalLights : ''}
        ${granite ? rotundaLampLight : ''}
        ${granite ? `
          if (evening > 0. && p.y < .49 && abs(length(p.xz - vec2(35.,-62.))-5.2) < .045) {
            float strip = abs(p.y-.41);
            totalEmissiveRadiance += evening * vec3(1.,.46,.14)
              * (2.4*(1.-smoothstep(.017,.035+fwidth(p.y),strip)) + .64*exp(-strip*14.));
          }
        ` : ''}
        ${glazing ? windowLight : ''}
        ${kind === 'grass' || kind === 'paving' ? `
          vec2 groundUV = vec2(p.x, -p.z) / 640. + .5;
          float shade = .20 * textureLod(footprint, groundUV, 1.).r
                      + .15 * textureLod(footprint, groundUV, 3.).r;
          diffuseColor.rgb *= 1. - shade * (1. - smoothstep(.14, .36, p.y));
        ` : ''}
      `);
    };
  });
}
