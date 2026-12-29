import * as THREE from 'three';

// Travel in world metres, independently of the time-lapse clock.
// Use three non-aligned drifting normal-map octaves so ripples look organic with zero corduroy stripes.
function animateWater(shader, phase, speed) {
  shader.uniforms.phase = phase;
  shader.vertexShader = 'varying vec2 vWater;\n' + shader.vertexShader.replace(
    '#include <project_vertex>', `#include <project_vertex>
      vWater = (modelMatrix * vec4(transformed, 1.)).xz;`);
  shader.fragmentShader = 'varying vec2 vWater; uniform float phase;\n' + shader.fragmentShader.replace(
    '#include <normal_fragment_maps>', `
      float t = phase * ${speed.toFixed(2)};
      vec2 w1 = mat2(.86,-.51,.51,.86) * vWater;
      vec2 w2 = mat2(.34,.94,-.94,.34) * vWater;
      vec2 w3 = mat2(-.72,.69,-.69,-.72) * vWater;
      float fine = 1. - smoothstep(.025, .22, length(fwidth(w1)));
      vec2 swell = texture2D(normalMap, w1 / 11.5 - vec2(.028, .009) * t).rg - .5;
      vec2 mid   = texture2D(normalMap, w2 / 5.2  + vec2(.032, -.044) * t).rg - .5;
      vec2 chop  = texture2D(normalMap, w3 / 2.3  - vec2(.048, .052) * t).rg - .5;
      vec2 slope = (.38 * swell + .28 * mid) * (.50 + .50 * fine) + .22 * chop * fine;
      normal = normalize(mat3(viewMatrix) * vec3(slope.x, 1., slope.y));
    `);
}

// All three campus lakes share one water level and a single low-resolution reflection.
// The river flows faster at its own elevation. Swimming pools stay still.
export async function lakeReflections(root, night, sky, hiddenDuringReflect = [], snow = { value: 0 }, lowPower = false) {
  const lakes = [];
  let river;
  root.traverse(obj => {
    if (obj.name === 'Han_River_Water') river = obj;
    if (obj.isMesh && obj.name.startsWith('Lake_') && obj.material.name === 'water_lake') lakes.push(obj);
  });
  if (!lakes.length || !lakes[0].material.normalMap) return;
  const { Reflector } = await import('three/addons/objects/Reflector.js');
  const mirror = new Reflector(new THREE.BufferGeometry(), {
    textureWidth: lowPower ? 320 : 640, textureHeight: lowPower ? 180 : 360, multisample: 0, clipBias: .0001,
  });
  mirror.rotation.x = -Math.PI / 2;
  mirror.position.y = .22;
  mirror.updateMatrixWorld();
  const water = lakes[0].material.clone();
  water.color.setHex(0x14291f);
  water.roughness = .11;
  water.metalness = .05;
  water.opacity = .98;
  const strength = { value: 0 };
  const phase = { value: 0 };
  if (river?.material.normalMap) {
    river.material = river.material.clone();
    river.material.onBeforeCompile = shader => animateWater(shader, phase, 1.75);
    river.onBeforeRender = () => { phase.value = performance.now() / 1000; };
  }
  water.onBeforeCompile = shader => {
    animateWater(shader, phase, 1);
    const { tDiffuse, textureMatrix } = mirror.material.uniforms;
    Object.assign(shader.uniforms, {
      lakeMap: tDiffuse, lakeMatrix: textureMatrix, strength, night,
      snowCover: snow,
      skyMid: sky.midColor, skyBot: sky.bottomColor,
      sunDir: sky.sunDir, sunColor: sky.sunColor, sunVisible: sky.daylight,
    });
    shader.vertexShader = 'varying vec4 vLake; uniform mat4 lakeMatrix;\n' + shader.vertexShader.replace(
      '#include <project_vertex>', `#include <project_vertex>
        vec3 pos = (modelMatrix * vec4(transformed, 1.)).xyz;
        vLake = lakeMatrix * vec4(pos.x, -pos.z, 0., 1.);`);
    shader.fragmentShader = `
      varying vec4 vLake;
      uniform sampler2D lakeMap;
      uniform vec3 sunDir, sunColor, skyMid, skyBot;
      uniform float strength, night, snowCover, sunVisible;
    ` + shader.fragmentShader.replace('#include <opaque_fragment>', `
      vec3 viewDir = normalize(vViewPosition);
      float grazing = 1. - clamp(abs(dot(normal, viewDir)), 0., 1.);
      float fresnel = .12 + .68 * pow(grazing, 2.3);
      // Deep emerald-slate pond fallback so viewport edges blend invisibly into Xuehai water (ZERO bright baby-blue edge strip!)
      vec3 fallbackRefl = mix(vec3(.045, .095, .082), mix(vec3(.10, .18, .16), skyMid * .36, .28), .24 + .30 * grazing) * (1. - .72 * night);
      vec3 reflCol = fallbackRefl;
      float reflWeight = fresnel * .72;
      if (strength > 0. && vLake.w > 0.) {
        vec2 uv = vLake.xy / vLake.w;
        vec2 edge = smoothstep(vec2(0.), vec2(.095), min(uv, 1. - uv));
        vec2 bend = (mat3(viewMatrix) * vec3(slope.x, 0., slope.y)).xy;
        vec2 distorted = clamp(uv + vec2(bend.x * .11, (bend.y + slope.x * .35 + slope.y * .42) * .36), .002, .998);
        vec3 reflected = texture2D(lakeMap, distorted).rgb;
        float planarMix = strength * edge.x * edge.y;
        reflCol = mix(fallbackRefl, reflected, planarMix);
        reflWeight = fresnel * mix(.52, .80, planarMix);
      }
      vec3 tint = mix(vec3(.68, .80, .72), vec3(.82, .88, .95), snowCover);
      outgoingLight = mix(outgoingLight, reflCol * tint, reflWeight);
      // Subtle sunlit wave sparkle during daylight
      vec3 lightV = normalize(mat3(viewMatrix) * sunDir);
      vec3 halfV = normalize(lightV + viewDir);
      float glint = pow(max(dot(normal, halfV), 0.), 180.) * max(0., sunVisible) * (1. - snowCover * .7);
      outgoingLight += sunColor * glint * 1.15;
      // Willow island bank contact shadow & nighttime warm planter glow
      float bank = max(length(vWater - vec2(35., -62.)) - 5.2, 0.);
      outgoingLight *= 1. - .38 * exp(-bank * 2.1);
      outgoingLight += night * vec3(.22, .095, .026) * exp(-bank * 1.75) * max(.0, .80 + 3.2 * slope.x);
      // Icy winter sheen along shallow banks in snow mode
      if (snowCover > .01) {
        float rimIce = snowCover * (.22 + .58 * exp(-bank * 1.6));
        outgoingLight = mix(outgoingLight, vec3(.72, .80, .88), rimIce * .65);
      }
      #include <opaque_fragment>`);
  };
  const bounds = lakes.map(obj => new THREE.Box3().setFromObject(obj));
  let last = -Infinity;
  let lastState = '';
  let intervalMs = lowPower ? 110 : 65;
  const reflect = (renderer, scene, camera) => {
    const now = performance.now();
    phase.value = now / 1000;
    const d = Math.min(...bounds.map(box => box.distanceToPoint(camera.position)));
    strength.value = camera.position.y <= .22 ? 0 : 1 - THREE.MathUtils.smoothstep(d, 52, 102);
    if (!strength.value) return;
    const sun = sky?.sunDir?.value;
    const state = [
      Math.round(camera.position.x * 40), Math.round(camera.position.y * 40), Math.round(camera.position.z * 40),
      Math.round(camera.quaternion.x * 400), Math.round(camera.quaternion.y * 400), Math.round(camera.quaternion.z * 400), Math.round(camera.quaternion.w * 400),
      Math.round(night.value * 100), sun ? Math.round(sun.y * 200) : 0, Math.round(snow.value * 10),
    ].join(',');
    if (state === lastState || now - last < intervalMs) return;
    last = now;
    lastState = state;
    const prevAuto = renderer.shadowMap.autoUpdate;
    const prevNeeds = renderer.shadowMap.needsUpdate;
    renderer.shadowMap.autoUpdate = false;
    renderer.shadowMap.needsUpdate = false;
    const prevVis = [];
    for (let i = 0; i < hiddenDuringReflect.length; i++) {
      const obj = hiddenDuringReflect[i];
      if (obj.visible) { obj.visible = false; prevVis.push(obj); }
    }
    lakes.forEach(obj => { obj.visible = false; });
    try {
      mirror.onBeforeRender(renderer, scene, camera);
    } finally {
      lakes.forEach(obj => { obj.visible = true; });
      for (let i = 0; i < prevVis.length; i++) prevVis[i].visible = true;
      renderer.shadowMap.autoUpdate = prevAuto;
      renderer.shadowMap.needsUpdate = prevNeeds;
    }
  };
  for (const obj of lakes) {
    obj.material = water;
    obj.onBeforeRender = reflect;
  }
  return {
    setQuality({ reflectW = 512, reflectH = 288, reflectMs = 65 } = {}) {
      intervalMs = reflectMs;
      mirror.getRenderTarget?.().setSize(reflectW, reflectH);
      lastState = '';
    },
  };
}
