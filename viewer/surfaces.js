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

// Albedo samples for the broadleaf and willow sprays: Poly Haven Tree Small 02 (CC0).
// Keep the embedded GLB maps as a fallback for offline bundles missing these sidecars.
async function loadSprays() {
  const loader = new THREE.TextureLoader();
  const maps = {};
  await Promise.all(['broadleaf', 'ginkgo', 'willow'].map(async name => {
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
  bark_dark: 'bark', crest_relief: 'crest', city_win_ribbon_dark: 'city', mingde_enamel: 'sign',
  stucco_cream: 'stone', granite_grey: 'stone', granite_warm: 'stone', gate_fired_clay: 'stone',
  mingde_grey_pier: 'stone', mingde_silver_panel: 'stone', white_marble: 'stone',
  paver_plaza: 'paving', plaza_grey_inlay: 'paving', concrete_sidewalk: 'paving',
  asphalt_worn: 'paving', paver_dark: 'paving', lawn_grass: 'grass',
  arch_glass: 'glass', zhimei_spandrel: 'glass', gym_ribbon: 'glass',
  hedge_purple: 'shrub', hedge_olive: 'shrub', island_olive: 'shrub', island_burgundy: 'shrub',
  leaf_camphor: 'shrub', leaf_ginkgo: 'shrub', leaf_shrub: 'shrub',
  dark_roof: 'roof', roof_blue_waterproof: 'roof', city_roof_terracotta: 'roof',
  atrium_oak_warm: 'int_oak', wood_lectern_oak: 'int_oak', canteen_table_oak: 'int_oak',
  atrium_stone_wall: 'int_stone', atrium_marble_floor: 'int_marble',
  classroom_terrazzo: 'int_terrazzo', lab_floor_tile: 'int_terrazzo', canteen_floor_tile: 'int_canteen',
  classroom_wall_white: 'int_wall', classroom_dado_grey: 'int_wall',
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
    // Suppress the baked staggered grout and retain the stone grain.
    diffuseColor.rgb = mix(diffuseColor.rgb, panelTint, .88);
    normal = normalize(mix(normal, nonPerturbedNormal, .78));
    diffuseColor.rgb *= (1. + .095*slab + .07*run) * (1. - .49*max(seam.x,seam.y));
    diffuseColor.rgb *= 1. - (.075+.09*run)*exp(-cell.y*10.);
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
    totalEmissiveRadiance += evening * diffuseColor.rgb * vec3(.43,.35,.21)
      * (.55+.45*max(worldN.y,0.));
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
    float base = 1. - smoothstep(.13, .86 + .38*stain, p.y);
    diffuseColor.rgb *= (1. + .22*pores + .085*cloud + .058*stain) * (1. - .27*base);
    roughnessFactor = clamp(roughnessFactor + .11*pores + .12*base, .38, .96);
    ${winterTopSnow}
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
    diffuseColor.rgb *= vec3(1.07, .86, .84) * (1. + .33*tufts + .29*meadow);
    diffuseColor.rgb += max(0., meadow)*vec3(.059, .019, .004);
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
    vec3 ray = inverseTransformDirection(reflect(-eye, normal), viewMatrix);
    float fresnel = pow(1. - abs(dot(eye, normal)), 4.);
    float pane = noiseAt(floor(vec2(p.x + p.z, p.y) / vec2(1.6, 3.8)), 256.);
    vec3 sky = mix(horizonTint, skyTint, smoothstep(-.06, .52, ray.y + pane*.045));
    float sheen = (.12 + .42*fresnel) * (.85 + .25*pane);
    vec2 skyline = ray.xz + p.xz*.031;
    float treeline = .045 + .082*noiseAt(skyline, 14.) + .047*noiseAt(skyline, 3.)
                          + .022*noiseAt(skyline, .57);
    float canopy = smoothstep(-.11, .02, ray.y) * (1.-smoothstep(treeline, treeline+.053, ray.y));
    sky = mix(sky, vec3(.15,.23,.14) * skyTint, canopy*.59);
    totalEmissiveRadiance += sky * sheen * smoothstep(-.14, .13, ray.y);
  `,
  bark: `
    float ridge = noiseAt(vec2(p.x+p.z,p.y*.19), 7.) + .4*noiseAt(p.xz + p.y*.25, 2.);
    diffuseColor.rgb *= vec3(1.42, 1.32, 1.22) * (1. + .55*ridge);
    float spot = exp(-.28*dot(p.xz-vec2(35.,-62.),p.xz-vec2(35.,-62.))-.21*p.y);
    totalEmissiveRadiance += evening * spot * diffuseColor.rgb * vec3(2.,1.18,.49);
    roughnessFactor = .90;
    ${winterTopSnow}
  `,
  shrub: `
    float dapple = noiseAt(p.xz * 2.4 + p.y * 1.3, 1.8) * .65 + noiseAt(p.xz + p.y * .7, 8.) * .35;
    float heightAO = .68 + .38 * smoothstep(.05, .95, p.y) + .18 * max(worldN.y, 0.);
    diffuseColor.rgb *= heightAO * (1. + .34 * dapple);
    roughnessFactor = clamp(.82 - .12 * dapple, .62, .95);
    if (snowCover > .01) {
      float cap = snowCover * smoothstep(.18, .72, worldN.y + dapple * .35);
      diffuseColor.rgb = mix(diffuseColor.rgb * vec3(.78, .82, .84), vec3(.84, .88, .94), cap * .88);
      roughnessFactor = mix(roughnessFactor, .62, cap);
    }
  `,
  leaf: `
    float variation = noiseAt(p.xz + .3*p.y, 490.) + .61*noiseAt(p.zy + .42*p.x, 90.);
    float through = max(dot(-normalize(vViewPosition), mat3(viewMatrix)*solarDir), 0.);
    // The authored normals follow the crown, not the two sides of the cutout.
    normal = normalize(vNormal);
    float uplight = exp(-.084*dot(p.xz-vec2(35.,-62.),p.xz-vec2(35.,-62.)));
    totalEmissiveRadiance += evening * uplight * diffuseColor.rgb * vec3(2.25,1.5,.55);
    float outer = smoothstep(2.2, 9.6, p.y);
    float crownAO = .66 + .34 * outer + .14 * max(worldN.y, 0.);
    diffuseColor.rgb *= vec3(.96, 1.05, .89) * (crownAO + .42*variation);
    totalEmissiveRadiance += diffuseColor.rgb * vec3(.88, .82, .36)
      * (.035 + .41*pow(through, 4.)) * max(0., sunVisible);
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
    float vein = noiseAt(p.xz * 1.4, 6.5) * .6 + noiseAt(p.xz * 3.2, 2.2) * .4;
    vec2 grid = fract(p.xz / .85);
    float seam = 1. - .09 * (1. - smoothstep(.01, .022, min(min(grid.x, 1.-grid.x), min(grid.y, 1.-grid.y))));
    diffuseColor.rgb = vec3(.79, .76, .71) * (1. + .11 * vein) * seam;
    roughnessFactor = clamp(.24 + .08 * vein, .16, .38);
    totalEmissiveRadiance += diffuseColor.rgb * vec3(.26, .22, .17);
  `,
  int_terrazzo: `
    float fleck = noiseAt(p.xz * 6.5, 1.1) * .55 + noiseAt(p.xz * 1.8, 4.2) * .45;
    vec2 grid = fract(p.xz / 1.15);
    float joint = 1. - .12 * (1. - smoothstep(.01, .025, min(min(grid.x, 1.-grid.x), min(grid.y, 1.-grid.y))));
    diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.69, .68, .65), .75) * (1. + .16 * fleck) * joint;
    roughnessFactor = clamp(.34 + .10 * fleck, .24, .50);
    totalEmissiveRadiance += diffuseColor.rgb * vec3(.22, .20, .17);
  `,
  int_canteen: `
    float speck = noiseAt(p.xz * 3.5, 1.8);
    diffuseColor.rgb *= vec3(1.04, .98, .90) * (1. + .10 * speck);
    roughnessFactor = clamp(.30 + .08 * speck, .22, .44);
    totalEmissiveRadiance += diffuseColor.rgb * vec3(.26, .21, .15);
  `,
  int_wall: `
    float plaster = noiseAt(vec2(p.x + p.z, p.y), 3.2);
    float cornerAO = .88 + .12 * smoothstep(.0, 1.4, fract(p.y / 3.8) * 3.8);
    diffuseColor.rgb *= vec3(1.02, .99, .94) * (1. + .05 * plaster) * cornerAO;
    totalEmissiveRadiance += diffuseColor.rgb * vec3(.22, .20, .17);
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

export async function detailSurfaces(root, sky, renderer, night, windTime, snow) {
  const sprays = await loadSprays();
  const seen = new Set();
  const uniforms = {
    evening: night,
    snowCover: snow || { value: 0 },
    windTime: windTime || { value: 0 },
    footprint: { value: groundMask(renderer, root) },
    surfaceGrain: sky.grain,
    horizonTint: sky.bottomColor,
    skyTint: sky.midColor,
    solarDir: sky.sunDir,
    sunVisible: sky.daylight,
  };
  root.traverse(obj => {
    let mat = obj.material;
    const exterior = /^(Campus_|Zhimei_Louvered|JingzhouPrimary_)/.test(obj.parent?.name || '');
    const glazing = exterior && ['arch_glass','zhimei_spandrel'].includes(mat?.name);
    if (glazing) {
      paneCoordinates(obj.geometry);
      mat = obj.material = mat.clone();
    }
    if (!mat || seen.has(mat)) return;
    seen.add(mat);
    const kind = mat.name.startsWith('spray_') ? 'leaf' : finishes[mat.name];
    if (!kind) return;
    const isWillow = mat.name === 'spray_willow';
    if (kind === 'leaf') {
      const key = mat.name.includes('ginkgo') ? 'ginkgo' : isWillow ? 'willow' : 'broadleaf';
      if (sprays[key]) {
        sprays[key].anisotropy = mat.map.anisotropy;
        mat.map = sprays[key];
        mat.alphaTest = key === 'willow' ? .24 : .31;
      }
      mat.depthWrite = true;
      mat.alphaToCoverage = true;
    }
    const panels = ['stucco_cream', 'granite_grey'].includes(mat.name);
    const portal = ['mingde_grey_pier', 'mingde_silver_panel', 'mingde_enamel', 'paver_plaza'].includes(mat.name);
    const existing = mat.onBeforeCompile;
    const key = mat.customProgramCacheKey();
    const soften = ['stucco_cream', 'granite_grey', 'paver_plaza', 'granite_warm'].includes(mat.name);
    if (soften && mat.normalMap) mat.normalScale.multiplyScalar(.58);
    const granite = mat.name === 'granite_grey';
    mat.customProgramCacheKey = () => key + kind + soften + panels + glazing + portal + granite + isWillow;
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
        shader.fragmentShader = 'varying vec4 vPane;\n' + shader.fragmentShader;
      }
      if (kind === 'bark') {
        // Seamless vertical/axial bark mapping that follows both upright trunks and angled limbs.
        shader.vertexShader = shader.vertexShader.replace('#include <uv_vertex>', `
          #include <uv_vertex>
          float wrapU = abs(normal.x) > abs(normal.z) ? position.z : position.x;
          vec2 barkUV = vec2(wrapU * 1.15, (position.y * .78 + length(position.xz) * .48) * .58);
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
      shader.fragmentShader = `
        varying vec3 surfacePos;
        uniform sampler2D surfaceGrain, footprint;
        uniform vec3 horizonTint, skyTint, solarDir;
        uniform float sunVisible, evening, snowCover;
        float noiseAt(vec2 p, float scale) { return texture2D(surfaceGrain, p/scale).r - .5; }
      ` + shader.fragmentShader.replace('#include <normal_fragment_maps>', `
        #include <normal_fragment_maps>
        vec3 p = surfacePos;
        vec3 worldN = inverseTransformDirection(nonPerturbedNormal, viewMatrix);
        ${soften ? 'diffuseColor.rgb = mix(diffuseColor.rgb, sqrt(diffuseColor.rgb * .37), .68);' : ''}
        ${panels ? 'vec3 panelTint = ' + (granite ? 'vec3(.318,.304,.286);' : 'vec3(.516,.476,.419);') + wallPanels : ''}
        ${surfaceDetail[kind]}
        ${portal ? entranceLight : ''}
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
          float shade = .49 * textureLod(footprint, groundUV, 1.).r
                      + .34 * textureLod(footprint, groundUV, 3.).r;
          diffuseColor.rgb *= 1. - shade * (1. - smoothstep(.14, .36, p.y));
        ` : ''}
      `);
    };
  });
}
