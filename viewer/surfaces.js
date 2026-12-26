import * as THREE from 'three';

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

const finishes = {
  stucco_cream: 'stone', granite_grey: 'stone', granite_warm: 'stone', gate_fired_clay: 'stone',
  mingde_grey_pier: 'stone', mingde_silver_panel: 'stone', white_marble: 'stone',
  paver_plaza: 'paving', plaza_grey_inlay: 'paving', concrete_sidewalk: 'paving',
  asphalt_worn: 'paving', paver_dark: 'paving', lawn_grass: 'grass',
  arch_glass: 'glass', zhimei_spandrel: 'glass', gym_ribbon: 'glass',
};

const surfaceDetail = {
  stone: `
    vec2 plane = vec2(p.x + .71*p.z, p.y + .27*p.z);
    float pores = noiseAt(plane, 1.9);
    float cloud = noiseAt(plane, 39.) + .5 * noiseAt(plane, 163.);
    float stain = noiseAt(vec2(plane.x, plane.y*.18), 51.);
    float base = 1. - smoothstep(.13, .86 + .38*stain, p.y);
    diffuseColor.rgb *= (1. + .22*pores + .085*cloud + .058*stain) * (1. - .27*base);
    roughnessFactor = clamp(roughnessFactor + .11*pores + .12*base, .38, .96);
  `,
  paving: `
    float speck = noiseAt(p.xz, 1.6);
    float patches = noiseAt(p.xz, 68.) + .8*noiseAt(p.xz, 640.) + noiseAt(p.xz, 1700.);
    diffuseColor.rgb *= 1. + .34*speck + .11*patches;
    roughnessFactor = clamp(roughnessFactor + .17*speck + .10*patches, .47, .95);
  `,
  grass: `
    float tufts = noiseAt(p.xz, 19.) + .65*noiseAt(p.xz, 5.);
    float meadow = noiseAt(p.xz, 450.) + .7*noiseAt(p.xz, 1620.);
    diffuseColor.rgb *= vec3(1.07, .86, .84) * (1. + .33*tufts + .29*meadow);
    diffuseColor.rgb += max(0., meadow)*vec3(.059, .019, .004);
  `,
  glass: `
    vec3 eye = normalize(vViewPosition);
    vec3 ray = inverseTransformDirection(reflect(-eye, normal), viewMatrix);
    float fresnel = pow(1. - abs(dot(eye, normal)), 4.);
    float pane = noiseAt(floor(vec2(p.x + p.z, p.y) / vec2(1.6, 3.8)), 256.);
    vec3 sky = mix(horizonTint, skyTint, smoothstep(-.06, .52, ray.y + pane*.045));
    float sheen = (.058 + .39*fresnel) * (.85 + .25*pane);
    totalEmissiveRadiance += sky * sheen * smoothstep(-.14, .13, ray.y);
  `,
  leaf: `
    float variation = noiseAt(p.xz + .3*p.y, 490.);
    float through = max(dot(-normalize(vViewPosition), mat3(viewMatrix)*solarDir), 0.);
    diffuseColor.rgb *= vec3(1.08, .86, .77) * (.82 + .22*smoothstep(3., 10., p.y) + .36*variation);
    totalEmissiveRadiance += diffuseColor.rgb * vec3(.88, .82, .36)
      * (.035 + .41*pow(through, 4.)) * max(0., sunVisible);
  `,
};

export function detailSurfaces(root, sky, renderer) {
  const seen = new Set();
  const uniforms = { footprint: { value: groundMask(renderer, root) }, surfaceGrain: sky.grain, horizonTint: sky.bottomColor,
    skyTint: sky.midColor, solarDir: sky.sunDir, sunVisible: sky.daylight };
  root.traverse(obj => {
    const mat = obj.material;
    if (!mat || seen.has(mat)) return;
    seen.add(mat);
    const kind = mat.name.startsWith('spray_') ? 'leaf' : finishes[mat.name];
    if (!kind) return;
    if (kind === 'leaf') mat.alphaToCoverage = true;
    const existing = mat.onBeforeCompile;
    const key = mat.customProgramCacheKey();
    const soften = ['stucco_cream', 'granite_grey', 'paver_plaza', 'granite_warm'].includes(mat.name);
    if (soften && mat.normalMap) mat.normalScale.multiplyScalar(.58);
    mat.customProgramCacheKey = () => key + kind + soften;
    mat.onBeforeCompile = (shader, renderer) => {
      existing.call(mat, shader, renderer);
      Object.assign(shader.uniforms, uniforms);
      shader.vertexShader = 'varying vec3 surfacePos;\n' + shader.vertexShader.replace(
        '#include <project_vertex>', '#include <project_vertex>\nsurfacePos = (modelMatrix * vec4(transformed, 1.)).xyz;');
      shader.fragmentShader = `
        varying vec3 surfacePos;
        uniform sampler2D surfaceGrain, footprint;
        uniform vec3 horizonTint, skyTint, solarDir;
        uniform float sunVisible;
        float noiseAt(vec2 p, float scale) { return texture2D(surfaceGrain, p/scale).r - .5; }
      ` + shader.fragmentShader.replace('#include <normal_fragment_maps>', `
        #include <normal_fragment_maps>
        vec3 p = surfacePos;
        ${soften ? 'diffuseColor.rgb = mix(diffuseColor.rgb, sqrt(diffuseColor.rgb * .37), .68);' : ''}
        ${surfaceDetail[kind]}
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

// All three campus lakes share one water level and a single low-resolution reflection.
// The other pools and the river are at different heights and keep their own materials.
export async function lakeReflections(root) {
  const lakes = [];
  root.traverse(obj => {
    if (obj.isMesh && obj.name.startsWith('Lake_') && obj.material.name === 'water_lake') lakes.push(obj);
  });
  if (!lakes.length || !lakes[0].material.normalMap) return;
  const { Reflector } = await import('three/addons/objects/Reflector.js');
  const mirror = new Reflector(new THREE.BufferGeometry(), {
    textureWidth: 640, textureHeight: 360, multisample: 0, clipBias: .0001,
  });
  mirror.rotation.x = -Math.PI / 2;
  mirror.position.y = .22;
  mirror.updateMatrixWorld();
  const water = lakes[0].material.clone();
  water.color.setHex(0x455e4d);
  water.roughness = .32;
  water.metalness = .02;
  water.opacity = .96;
  const strength = { value: 0 };
  const phase = { value: 0 };
  water.onBeforeCompile = shader => {
    const { tDiffuse, textureMatrix } = mirror.material.uniforms;
    Object.assign(shader.uniforms, { lakeMap: tDiffuse, lakeMatrix: textureMatrix, strength, phase });
    shader.vertexShader = 'varying vec4 vLake; uniform mat4 lakeMatrix;\n' + shader.vertexShader.replace(
      '#include <project_vertex>', `#include <project_vertex>
        vec3 pos = (modelMatrix * vec4(transformed, 1.)).xyz;
        vLake = lakeMatrix * vec4(pos.x, -pos.z, 0., 1.);`);
    shader.fragmentShader = `
      varying vec4 vLake;
      uniform sampler2D lakeMap;
      uniform float strength, phase;
    ` + shader.fragmentShader.replace('#include <opaque_fragment>', `
      if (strength > 0. && vLake.w > 0.) {
        vec2 uv = vLake.xy / vLake.w;
        vec2 ripples = texture2D(normalMap, vNormalMapUv + vec2(.011, .007)*phase).xy
          - texture2D(normalMap, vNormalMapUv.yx*1.73 - vec2(.013, .01)*phase).xy;
        vec2 edge = smoothstep(vec2(0.), vec2(.05), min(uv, 1.-uv));
        float viewAngle = 1. - abs(dot(normal, normalize(vViewPosition)));
        vec3 reflected = texture2D(lakeMap, uv + ripples*vec2(.016,.052)).rgb;
        outgoingLight = mix(outgoingLight, reflected * vec3(.84, .94, .83),
          strength * edge.x * edge.y * (.19 + .62*viewAngle*viewAngle));
      }
      #include <opaque_fragment>`);
  };
  const bounds = lakes.map(obj => new THREE.Box3().setFromObject(obj));
  let last = -Infinity;
  const reflect = (renderer, scene, camera) => {
    const now = performance.now();
    phase.value = now / 1000;
    const d = Math.min(...bounds.map(box => box.distanceToPoint(camera.position)));
    strength.value = camera.position.y <= .22 ? 0 : 1 - THREE.MathUtils.smoothstep(d, 52, 102);
    if (!strength.value || now - last < 90) return;
    last = now;
    lakes.forEach(obj => { obj.visible = false; });
    try {
      mirror.onBeforeRender(renderer, scene, camera);
    } finally {
      lakes.forEach(obj => { obj.visible = true; });
    }
  };
  for (const obj of lakes) {
    obj.material = water;
    obj.onBeforeRender = reflect;
  }
}
