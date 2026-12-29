import assert from 'node:assert/strict';
import * as THREE from 'three';
import { detailSurfaces, grainTexture } from './surfaces.js';

// Minimal renderer stub for groundMask() + loadSprays() fallback
const fakeRenderer = {
  _rt: null,
  getRenderTarget() { return this._rt; },
  setRenderTarget(rt) { this._rt = rt; },
  clear() {},
  render() {},
  capabilities: { getMaxAnisotropy: () => 8 },
};
const sky = {
  grain: grainTexture(),
  bottomColor: { value: new THREE.Color(0xdfeffd) },
  midColor: { value: new THREE.Color(0x7cb4ea) },
  sunDir: { value: new THREE.Vector3(0.5, 0.7, 0.4).normalize() },
  daylight: { value: 1 },
};

const root = new THREE.Group();
const sharedGlass = new THREE.MeshStandardMaterial({
  name: 'arch_glass', side: THREE.DoubleSide, transparent: true, opacity: 0.9, depthWrite: false,
});
const gymRibbonMat = new THREE.MeshStandardMaterial({
  name: 'gym_ribbon', side: THREE.DoubleSide, transparent: false, opacity: 1.0, depthWrite: true,
});

const rotundaParent = new THREE.Group();
rotundaParent.name = 'Zhishan_Circular_Rotunda';
const rotundaGlass = new THREE.Mesh(new THREE.BoxGeometry(2, 6, 0.08), sharedGlass);
rotundaGlass.name = 'Zhishan_Circular_Rotunda_2';
rotundaParent.add(rotundaGlass);
root.add(rotundaParent);

const podiumParent = new THREE.Group();
podiumParent.name = 'Campus_1124148391_Zhizhen_SE_Podium';
const podiumGlass = new THREE.Mesh(new THREE.BoxGeometry(6, 3.2, 0.05), sharedGlass);
podiumGlass.name = 'Campus_1124148391_Zhizhen_SE_Podium_4';
podiumParent.add(podiumGlass);
root.add(podiumParent);

const gymParent = new THREE.Group();
gymParent.name = 'Campus_Gym_T1';
const gymRibbon = new THREE.Mesh(new THREE.PlaneGeometry(10, 4), gymRibbonMat);
gymRibbon.name = 'Campus_Gym_T1_18';
gymParent.add(gymRibbon);
root.add(gymParent);

const stepMat = new THREE.MeshStandardMaterial({ name: 'granite_grey' });
const stepMesh = new THREE.Mesh(new THREE.BoxGeometry(4, 0.36, 4), stepMat);
stepMesh.name = 'Mingde_Steps_Test';
root.add(stepMesh);

await detailSurfaces(root, sky, fakeRenderer, { value: 0 }, { value: 0 }, { value: 0 }, { value: 0 });

// Closed transparent arch_glass shells use FrontSide and keep depthWrite=false; single-sided gym_ribbon preserves DoubleSide
for (const m of [rotundaGlass.material, podiumGlass.material]) {
  assert.equal(m.side, THREE.FrontSide, `${m.name} should use FrontSide to avoid inner-wall overwrite`);
  assert.equal(m.depthWrite, false, `${m.name} should preserve transparent depthWrite=false`);
  assert.equal(m.metalness, 0, `${m.name} should be dielectric (metalness=0)`);
  assert.equal(m.envMapIntensity, 1.0);
}
assert.equal(gymRibbon.material.side, THREE.DoubleSide, 'single-sided opaque gym_ribbon must stay DoubleSide');
assert.equal(gymRibbon.material.depthWrite, true, 'opaque gym_ribbon must keep depthWrite=true');
assert.equal(gymRibbon.material.metalness, 0);

assert.notEqual(rotundaGlass.material, podiumGlass.material, 'exterior pane should clone shared arch_glass');
assert.equal(rotundaGlass.geometry.attributes.pane, undefined, 'rotunda must not get classroom pane coordinates');
assert.ok(podiumGlass.geometry.attributes.pane, 'campus storefront should get pane coordinates');

function compile(mat) {
  const shader = {
    uniforms: {},
    vertexShader: '#include <begin_vertex>\n#include <project_vertex>',
    fragmentShader: '#include <normal_fragment_maps>\n#include <lights_fragment_maps>',
  };
  mat.onBeforeCompile(shader, fakeRenderer);
  return shader;
}

const rotShader = compile(rotundaGlass.material);
const podShader = compile(podiumGlass.material);

// Rotunda gets unified physical glass without square classroom windowLight or fake high-freq noise
assert(!rotShader.fragmentShader.includes('#define CAMPUS_EXTERIOR_PANE'));
assert(!rotShader.fragmentShader.includes('occupancy'), 'rotunda must not receive classroom windowLight');
for (const [label, sh] of [['rotunda', rotShader], ['podium', podShader]]) {
  assert(!sh.fragmentShader.includes('treeline'), `${label} must not contain fake sawtooth treeline`);
  assert(!sh.fragmentShader.includes('noiseAt(clUV, 1.4)'), `${label} must not contain high-freq cloud sand`);
  assert(!sh.fragmentShader.includes('lobbyWarm'), `${label} must not contain sinusoidal lobbyWarm wash`);
  assert(sh.fragmentShader.includes('glassReflGain'), `${label} should modulate live PMREM radiance`);
  assert(sh.fragmentShader.includes('mirrorComp'), `${label} should compensate envMapIntensity night drop continuously`);
}
assert(podShader.fragmentShader.includes('#define CAMPUS_EXTERIOR_PANE'));
assert(podShader.fragmentShader.includes('eaveBlock'), 'exterior storefront should include under-eave sky occlusion');
// Footprint ray occlusion must stay scoped inside CAMPUS_EXTERIOR_PANE so freestanding rotunda has no lower-ring dark band
const endifIdx = rotShader.fragmentShader.indexOf('float entryBase');
const footprintIdx = rotShader.fragmentShader.indexOf('textureLod(footprint');
assert(footprintIdx > 0 && footprintIdx < endifIdx, 'footprint ray occlusion should stay inside CAMPUS_EXTERIOR_PANE guard');

// Regression check for R3 downward-cone sign & zero-loop analytical folding on eave step/ground materials
const stepShader = compile(stepMesh.material);
const eaveFrag = stepShader.fragmentShader;
assert(eaveFrag.includes('vec3 ld = vec3(nearXZ.x, ly, nearXZ.y) - p;'), 'ld must be lightPos - p');
assert(!eaveFrag.includes('-ldir.y'), 'downward cone must NOT negate ldir.y (points upward when ld = lightPos - p)');
const coneMatch = eaveFrag.match(/float downCone = smoothstep\(\s*([0-9.+-]+)\s*,\s*([0-9.+-]+)\s*,\s*ldir\.y\s*\);/);
assert.ok(coneMatch, 'downCone must sample positive ldir.y');
const smoothstep = (e0, e1, x) => {
  const t = Math.max(0, Math.min(1, (x - e0) / (e1 - e0)));
  return t * t * (3 - 2 * t);
};
const [e0, e1] = [Number(coneMatch[1]), Number(coneMatch[2])];
assert.equal(smoothstep(e0, e1, 1.0), 1, 'surface directly below downlight (ldir.y=+1) must receive full cone weight');
assert.equal(smoothstep(e0, e1, -1.0), 0, 'surface above downlight (ldir.y=-1) must receive zero direct cone weight');
assert(eaveFrag.includes('soffitBounce') && eaveFrag.includes('bounds'), 'must retain restrained soffit bounce and wall-bleed bounds');
assert(!/vec2\s+\w+\s*\[/.test(eaveFrag) && !eaveFrag.includes('for (int'), 'eaveLocalLights must stay array-free and loop-free for Intel UHD');
