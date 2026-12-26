import * as THREE from 'three';

// Travel in world metres, independently of the time-lapse clock. Nearby wavelets
// wrinkle both the reflected image and sunlight. Fade short waves at distance.
function animateWater(shader, phase, speed) {
  shader.uniforms.phase = phase;
  shader.vertexShader = 'varying vec2 vWater;\n' + shader.vertexShader.replace(
    '#include <project_vertex>', `#include <project_vertex>
      vWater = (modelMatrix * vec4(transformed, 1.)).xz;`);
  shader.fragmentShader = 'varying vec2 vWater; uniform float phase;\n' + shader.fragmentShader.replace(
    '#include <normal_fragment_maps>', `
      float t = phase * ${speed.toFixed(2)};
      vec2 wind = mat2(.86,-.51,.51,.86) * vWater;
      float fine = 1. - smoothstep(.03,.24,length(fwidth(wind)));
      vec2 swell = texture2D(normalMap, wind/9. - vec2(.034,.006)*t).rg - .5;
      vec2 chop = texture2D(normalMap, wind.yx/3.7 + vec2(.019,-.066)*t).gr - .5;
      float a = 5.6*wind.x + 1.4*sin(2.7*wind.y+.46*t) - 1.74*t + 6.*swell.x;
      float b = 15.3*wind.x - 7.6*wind.y + sin(a) - 3.2*t;
      vec2 slope = (.47*swell + .33*chop) * (.45 + .55*fine)
        + vec2(.022,.011)*sin(a) + vec2(.029,-.023)*fine*sin(b);
      normal = normalize(mat3(viewMatrix)*vec3(slope.x,1.,slope.y));
    `);
}

// All three campus lakes share one water level and a single low-resolution reflection.
// The river flows faster at its own elevation. Swimming pools stay still.
export async function lakeReflections(root, night) {
  const lakes = [];
  let river;
  root.traverse(obj => {
    if (obj.name === 'Han_River_Water') river = obj;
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
  water.color.setHex(0x465d36);
  water.roughness = .24;
  water.metalness = .02;
  water.opacity = .96;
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
    Object.assign(shader.uniforms, { lakeMap: tDiffuse, lakeMatrix: textureMatrix, strength, night });
    shader.vertexShader = 'varying vec4 vLake; uniform mat4 lakeMatrix;\n' + shader.vertexShader.replace(
      '#include <project_vertex>', `#include <project_vertex>
        vec3 pos = (modelMatrix * vec4(transformed, 1.)).xyz;
        vLake = lakeMatrix * vec4(pos.x, -pos.z, 0., 1.);`);
    shader.fragmentShader = `
      varying vec4 vLake;
      uniform sampler2D lakeMap;
      uniform float strength, night;
    ` + shader.fragmentShader.replace('#include <opaque_fragment>', `
      if (strength > 0. && vLake.w > 0.) {
        vec2 uv = vLake.xy / vLake.w;
        vec2 edge = smoothstep(vec2(0.), vec2(.05), min(uv, 1.-uv));
        float grazing = 1. - clamp(abs(dot(normal, normalize(vViewPosition))),0.,1.);
        vec2 bend = (mat3(viewMatrix)*vec3(slope.x,0.,slope.y)).xy;
        vec2 distorted = uv + vec2(bend.x*.088, (bend.y+slope.x*.43+slope.y*.48)*.48);
        vec3 reflected = texture2D(lakeMap, distorted).rgb;
        float weight = strength * edge.x * edge.y * (.14 + .67*grazing*grazing);
        outgoingLight = mix(outgoingLight, reflected * vec3(.86, .94, .81), weight);
        float bank = max(length(vWater - vec2(35.,-62.))-5.2,0.);
        outgoingLight *= 1.-.43*exp(-bank*2.);
        outgoingLight += night*vec3(.18,.078,.022)*exp(-bank*1.82)*max(.0,.76+4.*slope.x);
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
