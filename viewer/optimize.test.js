import assert from 'node:assert/strict';
import * as THREE from 'three';
import { DynamicResolution, optimizeScene, SpatialColliderGrid } from './optimize.js';

// 1. Repeated prototypes -> spatially chunked InstancedMesh with LOD + shadow pruning
const root = new THREE.Group();
const leafGeo = new THREE.BufferGeometry();
// Build 12 disconnected 2-tri leaf quads
const pos = [], idx = [];
for (let i = 0; i < 12; i++) {
  const b = i * 4, y = i * 0.1;
  pos.push(0, y, 0, 1, y, 0, 1, y + 1, 0, 0, y + 1, 0);
  idx.push(b, b + 1, b + 2, b, b + 2, b + 3);
}
leafGeo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
leafGeo.setIndex(idx);
const leafMat = new THREE.MeshStandardMaterial({ name: 'spray_camphor' });
for (let i = 0; i < 6; i++) {
  const m = new THREE.Mesh(leafGeo, leafMat);
  m.name = 'Proto_Tree_Camphor_1';
  m.position.set(i * 4, 0, 0);
  m.castShadow = true;
  root.add(m);
}

// Interior meshes should disable castShadow and cull at distance
const roomGeo = new THREE.BoxGeometry(4, 3, 4);
const roomMat = new THREE.MeshStandardMaterial({ name: 'classroom_terrazzo' });
for (let i = 0; i < 4; i++) {
  const m = new THREE.Mesh(roomGeo, roomMat);
  m.name = 'Proto_Classroom_Mesh';
  m.position.set(i * 5, 1.5, 0);
  m.castShadow = true;
  root.add(m);
}

// Non-repeated static meshes sharing material -> merged into one draw call
const wallMat = new THREE.MeshStandardMaterial({ name: 'stucco_cream' });
for (let i = 0; i < 3; i++) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(2 + i, 3, 1), wallMat);
  m.name = `Wall_${i}`;
  m.position.set(i * 6, 1.5, 10);
  root.add(m);
}

const opt = optimizeScene(root);
let instCount = 0, totalMeshes = 0, roomCaster = false, treeInst = null, roomInst = null;
root.traverse(o => {
  if (!o.isMesh) return;
  totalMeshes++;
  if (o.isInstancedMesh) instCount++;
  if (o.name.startsWith('Proto_Tree_Camphor_1_inst')) treeInst = o;
  if (o.name.startsWith('Proto_Classroom_Mesh_inst')) { roomInst = o; roomCaster ||= o.castShadow; }
});
assert.equal(instCount, 2, 'trees and rooms should batch into 2 InstancedMeshes');
assert.equal(totalMeshes, 3, '3 static walls should merge into 1 mesh');
assert.equal(roomCaster, false, 'interior rooms should not cast exterior sun shadows');
assert.equal(treeInst.count, 6);

// LOD switches to lighter geometry at mid/far distances; interiors cull beyond maxDist
opt.updateCulling(new THREE.Vector3(0, 2, 0), true);
const nearTris = treeInst.geometry.index.count / 3;
assert.equal(roomInst.visible, true);
opt.updateCulling(new THREE.Vector3(160, 2, 0), true);
const midTris = treeInst.geometry.index.count / 3;
assert(midTris < nearTris, `LOD1 should reduce tree tris (${midTris} < ${nearTris})`);
assert.equal(roomInst.visible, false, 'distant interior chunks should cull');

// 2. SpatialColliderGrid parity on large high-poly (>256 tri, >42m) floor + wall
const floor = new THREE.Mesh(
  new THREE.PlaneGeometry(80, 80, 20, 20).rotateX(-Math.PI / 2),
  new THREE.MeshBasicMaterial()
);
floor.position.set(0, 2.5, 0);
const wall = new THREE.Mesh(new THREE.BoxGeometry(0.4, 3, 6), new THREE.MeshBasicMaterial());
wall.position.set(3, 4.0, 0);
const grid = new SpatialColliderGrid([floor, wall]);

const downRay = new THREE.Raycaster(new THREE.Vector3(5, 6, -4), new THREE.Vector3(0, -1, 0), 0, 20);
const gy = grid.sampleGroundY(downRay, 5, 6, -4);
assert(Math.abs(gy - 2.5) < 1e-4, `expected ground y=2.5, got ${gy}`);

const wallRay = new THREE.Raycaster(new THREE.Vector3(2.2, 3.5, 0), new THREE.Vector3(1, 0, 0), 0, 2);
assert.equal(grid.hasHitWithin(wallRay, 2.2, 0, 1.0), true, 'should detect wall within 1m');
assert.equal(grid.hasHitWithin(wallRay, 2.2, 0, 0.5), false, 'should not hit wall beyond 0.5m');

// 3. DynamicResolution presets (low / medium / high) + adaptive step-down & calm recovery
let appliedPR = 0;
const fakeRenderer = { setPixelRatio(v) { appliedPR = v; } };
const drs = new DynamicResolution(fakeRenderer, { lowPower: true, dpr: 1, quality: 'low' });
assert.equal(drs.scale, 0.88);
for (let i = 0; i < 16; i++) drs.record(36, true);
assert(drs.scale < 0.88 && drs.scale >= 0.76 && appliedPR === drs.scale, `expected step down, got ${drs.scale}`);
const lowScale = drs.scale;
// Fast frames while idle over 2 windows should gently step back up
for (let i = 0; i < 70; i++) drs.record(14, false);
assert(drs.scale > lowScale, `expected calm recovery above ${lowScale}, got ${drs.scale}`);

// On iGPU (lowPower), medium starts at crisp native 1.0x and never drops below 0.92; high locks crisp 1.25x-1.5x!
drs.setQuality('medium', 1);
assert.equal(drs.scale, 1.0);
for (let i = 0; i < 30; i++) drs.record(45, true);
assert(drs.scale >= 0.92, `iGPU medium floor must stay >=0.92 for clarity, got ${drs.scale}`);

assert(drs.scale < 1, 'moving on a slow GPU should still allow downscaling');
for (let i = 0; i < 40; i++) drs.record(33, false);
assert.equal(appliedPR, 1, 'standard quality restores window resolution when stationary');
for (let i = 0; i < 30; i++) drs.record(41, false);
assert.equal(drs.scale, 1);
for (let i = 0; i < 30; i++) drs.record(50, false);
assert.equal(drs.scale, 0.92, 'heavy scenes must retain the performance fallback');
for (let i = 0; i < 30; i++) drs.record(41, false);
assert.equal(drs.scale, 0.92, 'avoid oscillating around the threshold');
for (let i = 0; i < 40; i++) drs.record(33, false);
assert.equal(drs.scale, 1);
for (let i = 0; i < 30; i++) drs.record(45, true);
assert(drs.scale < 1, 'resuming motion restores the adaptive range');

drs.setQuality('high', 1);
assert.equal(drs.scale, 1.0);
assert.equal(appliedPR, 1.0);
for (let i = 0; i < 20; i++) drs.record(45, true);
assert.equal(drs.scale, 1.0, 'iGPU high preset must stay locked at crisp native 1.0x');
drs.setQuality('high', 2);
assert.equal(drs.scale, 1.5, 'iGPU high preset on HiDPI should render up to 1.5x');

// On discrete GPU (!lowPower), high preset locks crisp 1.5x supersampling without DRS downscaling
const drsDgpu = new DynamicResolution(fakeRenderer, { lowPower: false, dpr: 1, quality: 'high' });
assert.equal(drsDgpu.scale, 1.5);
assert.equal(appliedPR, 1.5);
for (let i = 0; i < 20; i++) drsDgpu.record(45, true);
assert.equal(drsDgpu.scale, 1.5, 'discrete GPU high preset must not auto-downscale pixelRatio');

// Live quality switch on optimizeScene restores full lod0 detail at mid-range in high mode
opt.setQuality('high', new THREE.Vector3(160, 2, 0));
assert.equal(treeInst.geometry.index.count / 3, nearTris, 'high quality should keep lod0 at 160m');
opt.setQuality('low', new THREE.Vector3(160, 2, 0));
assert(treeInst.geometry.index.count / 3 < nearTris, 'low quality should use lighter LOD at 160m');

const midBuffer = treeInst.geometry;
opt.updateCulling(new THREE.Vector3(0,2,0),true);
assert.equal(treeInst.geometry,leafGeo);
opt.updateCulling(new THREE.Vector3(160,2,0),true);
assert.equal(treeInst.geometry,midBuffer, 'reuse the cached geometry after returning to a radius');

// The HUD and the quality policy must inspect the same live WebGL context.
const {gpuInfo} = await import('./optimize.js');
function context(name) {
  return { getExtension: () => null, getParameter: () => name };
}
assert.deepEqual(gpuInfo(context('ANGLE (NVIDIA GeForce RTX 3080 Laptop)')), {label:'RTX 3080',lowPower:false});
assert.equal(gpuInfo(context('Mesa Intel(R) UHD Graphics')).lowPower, true);
assert.equal(gpuInfo(context('SwiftShader')).lowPower, true);
assert.deepEqual(gpuInfo(context('Apple GPU')), {label:'Apple GPU',lowPower:true});
assert.equal(gpuInfo(context('Adreno (TM) 740')).lowPower, true);
assert.equal(gpuInfo(context('Mali-G710 MC10')).lowPower, true);
