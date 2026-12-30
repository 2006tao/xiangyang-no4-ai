import * as THREE from 'three';

const INTERIOR_RE = /^Proto_(Classroom|TeachersOffice|ScienceLab)_/;
const GROUNDCOVER_RE = /^(Proto_(Purple_Shrub|Shrub_Boxwood|Ornamental_Bush|Lakeside_Reed)|Hedge_Tuft_)/;
const SHRUB_DOME_RE = /^(Proto_Purple_Shrub_1|Hedge_Tuft_)/;
const TREE_LEAF_RE = /^Proto_Tree_.*_1$/;
const TREE_TRUNK_RE = /^Proto_Tree_(?!.*_1$)/;
const TOPIARY_LEAF_RE = /^Proto_Topiary_Sphere_1$/;
const FLAT_NO_SHADOW_RE = /^(CampusPath|Court|CitySW)/;
const FINE_TRIM_MATS = new Set(['dark_metal', 'bronze_metal', 'steel_brushed', 'ac_white']);

const _box = new THREE.Box3();
const _size = new THREE.Vector3();
const _vA = new THREE.Vector3();
const _vB = new THREE.Vector3();
const _vC = new THREE.Vector3();
const _hit = new THREE.Vector3();
const _normMat = new THREE.Matrix3();

function geoTriCount(geo) {
  return geo.index ? Math.floor(geo.index.count / 3) : Math.floor((geo.attributes.position?.count || 0) / 3);
}

function attrSignature(geo) {
  const attrs = geo.attributes;
  const keys = Object.keys(attrs).sort();
  return keys.map(k => `${k}:${attrs[k].itemSize}`).join(',');
}

// Decimate a geometry composed of disconnected components (leaf cards or shrub leaves + core dome)
// while keeping every retained component intact and scaling small kept leaves around their centroid.
function simplifyByComponents(geo, keepStep, leafScale = 1.0, keepCoreAboveTris = 0) {
  const pos = geo.attributes.position;
  const idx = geo.index;
  if (!pos || !idx) return geo;
  const nVerts = pos.count;
  const nTris = Math.floor(idx.count / 3);
  const parent = new Int32Array(nVerts);
  for (let i = 0; i < nVerts; i++) parent[i] = i;
  const find = x => { while (parent[x] !== x) x = parent[x] = parent[parent[x]]; return x; };

  for (let t = 0; t < nTris; t++) {
    const a = idx.getX(t * 3), b = idx.getX(t * 3 + 1), c = idx.getX(t * 3 + 2);
    const ra = find(a);
    parent[find(b)] = ra;
    parent[find(c)] = ra;
  }

  const comps = new Map();
  for (let t = 0; t < nTris; t++) {
    const r = find(idx.getX(t * 3));
    let arr = comps.get(r);
    if (!arr) comps.set(r, arr = []);
    arr.push(t);
  }

  // Decide which components to keep (always keep solid core domes; sample leaf components uniformly)
  const keptTris = [];
  const scaleVerts = new Map(); // vertIndex -> [cx, cy, cz] for scaled leaf components
  let smallIdx = 0;
  for (const tris of comps.values()) {
    const isCore = keepCoreAboveTris > 0 && tris.length > keepCoreAboveTris;
    if (!isCore) {
      const keep = keepStep > 0 && (smallIdx % keepStep === 0);
      smallIdx++;
      if (!keep) continue;
    }
    if (!isCore && leafScale !== 1.0) {
      let sx = 0, sy = 0, sz = 0, vc = 0;
      const seen = new Set();
      for (const t of tris) {
        for (let k = 0; k < 3; k++) {
          const vi = idx.getX(t * 3 + k);
          if (!seen.has(vi)) {
            seen.add(vi);
            sx += pos.getX(vi); sy += pos.getY(vi); sz += pos.getZ(vi); vc++;
          }
        }
      }
      const c = [sx / vc, sy / vc, sz / vc];
      for (const vi of seen) scaleVerts.set(vi, c);
    }
    for (const t of tris) keptTris.push(t);
  }

  if (keptTris.length === 0 || keptTris.length >= nTris) return geo;

  // Compact kept vertices & attributes
  const remap = new Int32Array(nVerts).fill(-1);
  const usedVerts = [];
  const newIdx = new (nVerts > 65535 ? Uint32Array : Uint16Array)(keptTris.length * 3);
  for (let i = 0; i < keptTris.length; i++) {
    const t = keptTris[i];
    for (let k = 0; k < 3; k++) {
      const vi = idx.getX(t * 3 + k);
      let nv = remap[vi];
      if (nv === -1) {
        nv = usedVerts.length;
        remap[vi] = nv;
        usedVerts.push(vi);
      }
      newIdx[i * 3 + k] = nv;
    }
  }

  const out = new THREE.BufferGeometry();
  for (const attrName of Object.keys(geo.attributes)) {
    const src = geo.attributes[attrName];
    const sz = src.itemSize;
    const dst = new Float32Array(usedVerts.length * sz);
    for (let i = 0; i < usedVerts.length; i++) {
      const vi = usedVerts[i];
      const o = i * sz;
      if (attrName === 'position' && scaleVerts.has(vi)) {
        const c = scaleVerts.get(vi);
        dst[o] = c[0] + (src.getX(vi) - c[0]) * leafScale;
        dst[o + 1] = c[1] + (src.getY(vi) - c[1]) * leafScale;
        dst[o + 2] = c[2] + (src.getZ(vi) - c[2]) * leafScale;
      } else {
        dst[o] = src.getX(vi);
        if (sz > 1) dst[o + 1] = src.getY(vi);
        if (sz > 2) dst[o + 2] = src.getZ(vi);
        if (sz > 3) dst[o + 3] = src.getW(vi);
      }
    }
    out.setAttribute(attrName, new THREE.BufferAttribute(dst, sz));
  }
  out.setIndex(new THREE.BufferAttribute(newIdx, 1));
  out.computeBoundingBox();
  out.computeBoundingSphere();
  return out;
}

// Bake world matrices and merge static meshes sharing material + attribute layout into one BufferGeometry.
function mergeMeshes(meshes) {
  const attrs = Object.keys(meshes[0].geometry.attributes).sort();
  let totalVerts = 0;
  let totalIdx = 0;
  for (const m of meshes) {
    const g = m.geometry;
    totalVerts += g.attributes.position.count;
    totalIdx += g.index ? g.index.count : g.attributes.position.count;
  }
  const arrays = {};
  for (const k of attrs) {
    const src = meshes[0].geometry.attributes[k];
    arrays[k] = new Float32Array(totalVerts * src.itemSize);
  }
  const index = totalVerts > 65535 ? new Uint32Array(totalIdx) : new Uint16Array(totalIdx);

  let vOff = 0;
  let iOff = 0;
  for (const m of meshes) {
    const g = m.geometry;
    const wm = m.matrixWorld;
    const pos = g.attributes.position;
    const n = pos.count;
    const dstPos = arrays.position;
    for (let i = 0; i < n; i++) {
      _vA.fromBufferAttribute(pos, i).applyMatrix4(wm);
      const o = (vOff + i) * 3;
      dstPos[o] = _vA.x;
      dstPos[o + 1] = _vA.y;
      dstPos[o + 2] = _vA.z;
    }
    if (arrays.normal && g.attributes.normal) {
      _normMat.getNormalMatrix(wm);
      const nor = g.attributes.normal;
      const dstNor = arrays.normal;
      for (let i = 0; i < n; i++) {
        _vA.fromBufferAttribute(nor, i).applyMatrix3(_normMat).normalize();
        const o = (vOff + i) * 3;
        dstNor[o] = _vA.x;
        dstNor[o + 1] = _vA.y;
        dstNor[o + 2] = _vA.z;
      }
    }
    for (const k of attrs) {
      if (k === 'position' || k === 'normal') continue;
      const src = g.attributes[k];
      const sz = src.itemSize;
      const dst = arrays[k];
      if (src.array instanceof Float32Array && !src.isInterleavedBufferAttribute) {
        dst.set(src.array.subarray(0, n * sz), vOff * sz);
      } else {
        for (let i = 0; i < n; i++) {
          const o = (vOff + i) * sz;
          dst[o] = src.getX(i);
          if (sz > 1) dst[o + 1] = src.getY(i);
          if (sz > 2) dst[o + 2] = src.getZ(i);
          if (sz > 3) dst[o + 3] = src.getW(i);
        }
      }
    }
    if (g.index) {
      const srcI = g.index.array;
      for (let i = 0; i < srcI.length; i++) index[iOff + i] = srcI[i] + vOff;
      iOff += srcI.length;
    } else {
      for (let i = 0; i < n; i++) index[iOff + i] = vOff + i;
      iOff += n;
    }
    vOff += n;
  }

  const merged = new THREE.BufferGeometry();
  for (const k of attrs) {
    merged.setAttribute(k, new THREE.BufferAttribute(arrays[k], meshes[0].geometry.attributes[k].itemSize));
  }
  merged.setIndex(new THREE.BufferAttribute(index, 1));
  merged.computeBoundingBox();
  merged.computeBoundingSphere();
  return merged;
}

// Query the real drawing context. A separate probe can select a different adapter.
export function gpuInfo(gl) {
  const dbg = gl.getExtension('WEBGL_debug_renderer_info');
  const name = String(gl.getParameter(dbg ? dbg.UNMASKED_RENDERER_WEBGL : gl.RENDERER) || '');
  const lowPower = /Intel.*(UHD|HD Graphics)|SwiftShader|llvmpipe|Software|Adreno|Mali|PowerVR|Apple GPU|Apple A\d+|Immortalis|Xclipse|Tegra/i.test(name);
  const label = name.match(/RTX ?\d+|GTX ?\d+|Intel(?:\(R\))? UHD|Apple GPU|Adreno(?: \(TM\))? ?\d+|Mali-[\w-]+|SwiftShader|llvmpipe/i)?.[0];
  return { lowPower, label: label || 'WebGL' };
}

export const QUALITY_PRESETS = {
  low: {
    label: '流畅',
    adaptive: true,
    minScale: 0.78,
    maxScaleCap: 1.0,
    startScale: 0.90,
    shadowRes: 1024,
    shadowMoveDist: 16,
    aniso: 4,
    distScale: 0.68,
    lodScale: 0.58,
    reflectW: 384,
    reflectH: 216,
    reflectMs: 110,
  },
  medium: {
    label: '标准',
    adaptive: true,
    minScale: 1.0,
    maxScaleCap: 1.5,
    startScale: 1.0,
    shadowRes: 2048,
    shadowMoveDist: 10,
    aniso: 8,
    distScale: 1.0,
    lodScale: 1.0,
    reflectW: 640,
    reflectH: 360,
    reflectMs: 65,
  },
  high: {
    label: '高画质',
    adaptive: false,
    minScale: 1.5,
    maxScaleCap: 2.0,
    startScale: 1.5,
    shadowRes: 4096,
    shadowMoveDist: 6,
    aniso: 16,
    distScale: 2.2,
    lodScale: 3.0,
    reflectW: 1024,
    reflectH: 576,
    reflectMs: 33,
  },
};

// Adaptive pixelRatio controller with user-selectable quality presets (low / medium / high).
export class DynamicResolution {
  constructor(renderer, { lowPower = false, dpr = 1, quality = null } = {}) {
    this.renderer = renderer;
    this.lowPower = lowPower;
    this._samples = [];
    this._winMs = 0;
    this._upStreak = 0;
    this.setQuality(quality || (lowPower ? 'low' : 'medium'), dpr);
  }

  setQuality(quality, dpr = 1) {
    const key = QUALITY_PRESETS[quality] ? quality : 'medium';
    const p = QUALITY_PRESETS[key];
    this.quality = key;
    this.adaptive = p.adaptive;
    // Preserve high crispness across HiDPI & 1080p screens:
    // - iGPU: '高画质' locks crisp 1.25x-1.5x SSAA/native, '标准' starts native >=1.0x (floor 0.92), '流畅' stays >=0.76
    // - dGPU: '高画质' locks 1.5x-2.0x SSAA, '标准' stays >=1.0x native up to 1.5x
    if (this.lowPower) {
      if (key === 'high') {
        this.minScale = 1.0;
        this.maxScale = Math.min(Math.max(dpr, 1.0), 1.5);
        this.scale = this.maxScale;
      } else if (key === 'medium') {
        this.minScale = 0.92;
        this.maxScale = Math.min(Math.max(dpr, 1.0), 1.25);
        this.scale = Math.min(Math.max(dpr, 1.0), 1.15);
      } else {
        this.minScale = 0.76;
        this.maxScale = Math.min(Math.max(dpr, 1.0), 1.0);
        this.scale = Math.min(0.88, this.maxScale);
      }
    } else {
      this.minScale = p.minScale;
      this.maxScale = key === 'high'
        ? Math.min(Math.max(dpr, p.startScale), p.maxScaleCap)
        : Math.min(Math.max(dpr, 1.0), p.maxScaleCap);
      this.scale = key === 'high'
        ? this.maxScale
        : Math.min(Math.max(dpr, p.startScale), this.maxScale);
    }
    this._samples.length = 0;
    this._winMs = 0;
    this._upStreak = 0;
    this.renderer.setPixelRatio(this.scale);
  }

  setDpr(dpr) {
    const p = QUALITY_PRESETS[this.quality] || QUALITY_PRESETS.medium;
    if (this.lowPower) {
      this.maxScale = this.quality === 'high'
        ? Math.min(Math.max(dpr, 1.0), 1.5)
        : this.quality === 'medium'
          ? Math.min(Math.max(dpr, 1.0), 1.25)
          : Math.min(Math.max(dpr, 1.0), 1.0);
    } else {
      this.maxScale = this.quality === 'high'
        ? Math.min(Math.max(dpr, p.startScale), p.maxScaleCap)
        : Math.min(Math.max(dpr, 1.0), p.maxScaleCap);
    }
    if (!this.adaptive || this.scale > this.maxScale) {
      this.scale = this.maxScale;
      this.renderer.setPixelRatio(this.scale);
    }
  }

  record(frameMs, moving = false) {
    if (!this.adaptive) return false;
    if (!Number.isFinite(frameMs) || frameMs <= 0 || frameMs > 250) return false;
    this._samples.push(frameMs);
    this._winMs += frameMs;
    if (this._winMs < 480 || this._samples.length < 10) return false;

    this._samples.sort((a, b) => a - b);
    const p50 = this._samples[Math.floor(this._samples.length * 0.5)];
    this._samples.length = 0;
    this._winMs = 0;

    let next = this.scale;
    if (p50 > 22.5) {
      this._upStreak = 0;
      next = Math.max(this.minScale, this.scale - (p50 > 34 ? 0.08 : 0.05));
    } else if (p50 < 17.5 && !moving) {
      this._upStreak++;
      if (this._upStreak >= 2) {
        this._upStreak = 0;
        next = Math.min(this.maxScale, this.scale + 0.04);
      }
    } else {
      this._upStreak = 0;
    }

    // At rest recover window resolution near 30 fps. Leave a gap between
    // recovery and fallback so a busy view won't resize every sample window.
    if (this.lowPower && this.quality === 'medium' && !moving) {
      if (p50 <= 35) next = Math.max(1, next);
      else if (p50 < 46) next = Math.max(Math.min(1, this.scale), next);
    }

    if (Math.abs(next - this.scale) >= 0.025) {
      this.scale = +next.toFixed(3);
      this.renderer.setPixelRatio(this.scale);
      return true;
    }
    return false;
  }
}

// Build each alternate detail level once, when a visible chunk first needs it.
// Every spatial cell referencing this prototype shares the resulting buffers.
function lazyLOD(...args) {
  let geometry;
  return () => geometry ??= simplifyByComponents(...args);
}

// Convert repeated GLTF mesh prototypes into spatially chunked InstancedMeshes with LOD,
// merge small static meshes by material/cell, freeze matrices, and prune needless shadows.
export function optimizeScene(root, { lowPower = false } = {}) {
  root.updateMatrixWorld(true);
  const groups = new Map();
  const staticSingles = [];

  root.traverse(obj => {
    if (!obj.isMesh || !obj.geometry || Array.isArray(obj.material)) return;
    if (obj.name.startsWith('Lake_') || obj.name === 'Han_River_Water') return;
    const matName = obj.material?.name || '';
    const isHeroTrim = /Quanxue|SouthGate|Flagpole|Zhimei_Louvered/i.test(obj.name || '');
    const isFineTrim = FINE_TRIM_MATS.has(matName) && !isHeroTrim;
    const isDistantContext = /^(City_|JingzhouPrimary_|Xiangyang_North_)/.test(obj.name || '');
    if (INTERIOR_RE.test(obj.name) || GROUNDCOVER_RE.test(obj.name) || FLAT_NO_SHADOW_RE.test(obj.name)
        || TOPIARY_LEAF_RE.test(obj.name) || isFineTrim || isDistantContext) {
      obj.castShadow = false;
    }
    const key = `${obj.geometry.uuid}|${obj.material.uuid}|${obj.castShadow ? 1 : 0}|${obj.receiveShadow ? 1 : 0}`;
    let list = groups.get(key);
    if (!list) groups.set(key, list = []);
    list.push(obj);
  });

  const batchRoot = new THREE.Group();
  batchRoot.name = 'OptimizedBatches';
  const managedChunks = [];
  const reflectionHidden = [];

  // 1. GPU Instancing + LOD for repeated prototypes
  for (const list of groups.values()) {
    if (list.length < 2) {
      staticSingles.push(list[0]);
      continue;
    }
    const sample = list[0];
    const isInterior = INTERIOR_RE.test(sample.name);
    const isGroundcover = GROUNDCOVER_RE.test(sample.name);
    const isShrubDome = SHRUB_DOME_RE.test(sample.name);
    const isTreeLeaf = TREE_LEAF_RE.test(sample.name);
    const isTreeTrunk = TREE_TRUNK_RE.test(sample.name);
    const isTopiaryLeaf = TOPIARY_LEAF_RE.test(sample.name);
    const cellSize = isInterior ? 48 : isGroundcover ? 100 : (lowPower ? 135 : 180);

    const cells = new Map();
    for (const mesh of list) {
      const m = mesh.matrixWorld;
      const cx = Math.floor(m.elements[12] / cellSize);
      const cz = Math.floor(m.elements[14] / cellSize);
      const ck = `${cx},${cz}`;
      let arr = cells.get(ck);
      if (!arr) cells.set(ck, arr = []);
      arr.push(mesh);
    }

    const origGeo = sample.geometry;
    if (!origGeo.boundingBox) origGeo.computeBoundingBox();
    if (!origGeo.boundingSphere) origGeo.computeBoundingSphere();

    // Build lighter LOD geometries once per prototype while always preserving full origGeo as lod0
    // so live switching between 流畅 / 标准 / 高画质 immediately upgrades or simplifies foliage detail.
    let lod0 = origGeo;
    let lod1 = null;
    let lod2 = null;
    let baseLodDist = Infinity;
    let baseLod2Dist = Infinity;
    if (isShrubDome) {
      lod0 = origGeo;
      lod1 = lazyLOD(origGeo, 3, 1.38, 12);
      lod2 = lazyLOD(origGeo, 0, 1.0, 12);
      baseLodDist = lowPower ? 18 : 28;
      baseLod2Dist = lowPower ? 44 : 76;
    } else if (isTreeLeaf) {
      const heavyLeaf = geoTriCount(origGeo) > 1050;
      lod0 = origGeo;
      lod1 = lazyLOD(origGeo, heavyLeaf ? 3 : 2, heavyLeaf ? 1.26 : 1.20, 0);
      lod2 = lazyLOD(origGeo, heavyLeaf ? 5 : 4, heavyLeaf ? 1.44 : 1.38, 0);
      baseLodDist = lowPower ? 58 : 115;
      baseLod2Dist = lowPower ? 125 : 240;
    } else if (isTopiaryLeaf) {
      const heavyTop = geoTriCount(origGeo) > 220;
      lod1 = lazyLOD(origGeo, heavyTop ? 3 : 2, 1.34, 0);
      baseLodDist = lowPower ? 26 : 52;
    }

    for (const [ck, meshes] of cells) {
      const inst = new THREE.InstancedMesh(lod0, sample.material, meshes.length);
      inst.name = `${sample.name}_inst_${ck}`;
      inst.castShadow = sample.castShadow;
      inst.receiveShadow = sample.receiveShadow;
      inst.frustumCulled = true;

      const chunkBox = new THREE.Box3();
      const instBox = new THREE.Box3();
      for (let i = 0; i < meshes.length; i++) {
        const wm = meshes[i].matrixWorld;
        inst.setMatrixAt(i, wm);
        instBox.copy(origGeo.boundingBox).applyMatrix4(wm);
        chunkBox.union(instBox);
        meshes[i].parent?.remove(meshes[i]);
      }
      inst.instanceMatrix.needsUpdate = true;
      inst.boundingBox = chunkBox;
      inst.boundingSphere = chunkBox.getBoundingSphere(new THREE.Sphere());
      inst.matrixAutoUpdate = false;
      inst.updateMatrix();
      inst.updateMatrixWorld(true);

      const entry = {
        mesh: inst,
        center: inst.boundingSphere.center,
        radius: inst.boundingSphere.radius,
        baseMaxDist: Infinity,
        maxDist: Infinity,
        lod0,
        lod1,
        lod2,
        baseLodDist: lod1 ? baseLodDist : Infinity,
        baseLod2Dist: lod2 ? baseLod2Dist : Infinity,
        lodDist: lod1 ? inst.boundingSphere.radius + baseLodDist : Infinity,
        lod2Dist: lod2 ? inst.boundingSphere.radius + baseLod2Dist : Infinity,
        baseCastShadow: inst.castShadow,
        shadowCutoff: (isTreeLeaf || isTreeTrunk || isTopiaryLeaf) ? (lowPower ? 64 : 140) : Infinity,
      };
      if (isInterior) {
        inst.userData.interiorChunk = true;
        entry.baseMaxDist = lowPower ? 20 : 34;
        reflectionHidden.push(inst);
      } else if (isGroundcover) {
        inst.userData.groundcoverChunk = true;
        entry.baseMaxDist = lowPower ? 95 : 140;
        reflectionHidden.push(inst);
      } else if (isTreeTrunk) {
        entry.baseMaxDist = lowPower ? 185 : 230;
      } else if (isTopiaryLeaf) {
        entry.baseMaxDist = lowPower ? 125 : 175;
      }
      if (entry.baseMaxDist < Infinity) entry.maxDist = entry.radius + entry.baseMaxDist;
      if (entry.baseMaxDist < Infinity || lod1) managedChunks.push(entry);
      batchRoot.add(inst);
    }
  }

  // 2. Merge remaining small static meshes sharing material + attributes within spatial cells
  // Use smaller cells (105m) for fine sub-pixel trim so distant dorm mullions & bars cull cleanly on Intel UHD!
  const mergeBuckets = new Map();
  for (const mesh of staticSingles) {
    if (!mesh.visible || (mesh.geometry.morphAttributes && Object.keys(mesh.geometry.morphAttributes).length)) continue;
    _box.setFromObject(mesh);
    if (_box.isEmpty()) continue;
    _box.getSize(_size);
    const tris = geoTriCount(mesh.geometry);
    if (tris > 75000 || _size.x > 260 || _size.z > 260) continue;
    const n = (mesh.name || '').toLowerCase();
    const nonSolid = /leaf|leaves|foliage|grass|flower|bush|shrub|hedge|reed|glass|window_glass|water|lake|pond|snow|cloud|sky|sign|banner|decal/.test(n) ? 1 : 0;
    const isTrim = FINE_TRIM_MATS.has(mesh.material.name) && !/gate|flag|mingde|plaque|quanxue|zhimei/i.test(mesh.name || '') ? 1 : 0;
    const mergeCell = isTrim && lowPower ? 105 : 240;
    const cx = Math.floor(((_box.min.x + _box.max.x) * 0.5) / mergeCell);
    const cz = Math.floor(((_box.min.z + _box.max.z) * 0.5) / mergeCell);
    const key = `${mesh.material.uuid}|${mesh.castShadow ? 1 : 0}|${mesh.receiveShadow ? 1 : 0}|${nonSolid}|${isTrim}|${attrSignature(mesh.geometry)}|${cx},${cz}`;
    let entry = mergeBuckets.get(key);
    if (!entry) mergeBuckets.set(key, entry = { nonSolid, isTrim, meshes: [] });
    entry.meshes.push(mesh);
  }

  for (const { nonSolid, isTrim, meshes } of mergeBuckets.values()) {
    if (meshes.length < 2) continue;
    try {
      const sample = meshes[0];
      const mergedGeo = mergeMeshes(meshes);
      const combined = new THREE.Mesh(mergedGeo, sample.material);
      combined.name = `${nonSolid ? 'Merged_decal_' : 'Merged_'}${sample.material.name || 'static'}_${meshes.length}`;
      combined.castShadow = sample.castShadow;
      combined.receiveShadow = sample.receiveShadow;
      combined.frustumCulled = true;
      combined.matrixAutoUpdate = false;
      combined.updateMatrix();
      combined.updateMatrixWorld(true);
      for (const m of meshes) {
        m.parent?.remove(m);
        m.geometry.dispose();
      }
      if (isTrim) {
        // Sub-pixel distant metal mullions/railings/AC brackets cull cleanly beyond 95m on Intel UHD!
        const trimDist = lowPower ? 95 : 230;
        managedChunks.push({
          mesh: combined,
          center: mergedGeo.boundingSphere.center,
          radius: mergedGeo.boundingSphere.radius,
          baseMaxDist: trimDist,
          maxDist: mergedGeo.boundingSphere.radius + trimDist,
          lod0: mergedGeo,
          lod1: null,
          lod2: null,
          baseLodDist: Infinity,
          baseLod2Dist: Infinity,
          lodDist: Infinity,
          lod2Dist: Infinity,
        });
      }
      batchRoot.add(combined);
    } catch (err) {
      console.warn('[optimize] merge skipped:', err?.message || err);
    }
  }

  root.add(batchRoot);
  root.updateMatrixWorld(true);
  root.traverse(obj => {
    obj.matrixAutoUpdate = false;
  });

  const lastCam = new THREE.Vector3(Infinity, Infinity, Infinity);
  function updateCulling(camPos, force = false) {
    if (!force && lastCam.distanceToSquared(camPos) < 9) return;
    lastCam.copy(camPos);
    for (let i = 0; i < managedChunks.length; i++) {
      const c = managedChunks[i];
      const dSq = c.center.distanceToSquared(camPos);
      if (c.maxDist < Infinity) {
        c.mesh.visible = dSq <= c.maxDist * c.maxDist;
      }
      if (c.baseCastShadow && c.shadowCutoff < Infinity) {
        const sLim = c.radius + c.shadowCutoff;
        c.mesh.castShadow = c.mesh.visible && dSq <= sLim * sLim;
      }
      if (c.lod1 && c.mesh.visible) {
        const want = c.lod2 && dSq > c.lod2Dist * c.lod2Dist ? c.lod2()
          : dSq > c.lodDist * c.lodDist ? c.lod1() : c.lod0;
        if (c.mesh.geometry !== want) c.mesh.geometry = want;
      }
    }
  }

  function setQuality(level, camPos = null) {
    const p = QUALITY_PRESETS[level] || QUALITY_PRESETS.medium;
    // Keep iGPU (Intel UHD) LOD & cull curves lean even in '高画质' so far closed rooms & distant 560-tri shrubs never flood the GPU!
    const dScale = lowPower ? (level === 'high' ? 1.12 : level === 'medium' ? 0.88 : 0.64) : p.distScale;
    const lScale = lowPower ? (level === 'high' ? 0.92 : level === 'medium' ? 0.68 : 0.48) : p.lodScale;
    for (let i = 0; i < managedChunks.length; i++) {
      const c = managedChunks[i];
      const scaled = c.baseMaxDist * dScale;
      const cap = c.mesh.userData.interiorChunk ? Math.min(lowPower ? 26 : 52, scaled) : scaled;
      c.maxDist = c.baseMaxDist < Infinity ? c.radius + cap : Infinity;
      c.lodDist = c.baseLodDist < Infinity ? c.radius + c.baseLodDist * lScale : Infinity;
      c.lod2Dist = c.baseLod2Dist < Infinity ? c.radius + c.baseLod2Dist * lScale : Infinity;
    }
    if (camPos) updateCulling(camPos, true);
  }
  if (lowPower) setQuality('low');

  return { batchRoot, managedChunks, reflectionHidden, updateCulling, setQuality };
}

// Fast 2D XZ spatial index for ground & wall raycasting.
// Small meshes use cell buckets; large high-poly meshes (perimeter fences, merged terrain/buildings)
// index individual world-space triangles into 12m cells so walk raycasts test <200 tris instead of 350k.
export class SpatialColliderGrid {
  constructor(meshes, cellSize = 16, triCellSize = 12) {
    this.cellSize = cellSize;
    this.triCellSize = triCellSize;
    this.cells = new Map();
    this.smallLarge = [];
    this.triCells = new Map();
    this.triVerts = [];
    this.triCull = [];
    this._queryId = 0;
    this._seen = new WeakMap();
    this._meshOut = [];

    for (const mesh of meshes) {
      mesh.updateWorldMatrix(true, false);
      if (mesh.isInstancedMesh) {
        const geo = mesh.geometry;
        if (!geo.boundingBox) geo.computeBoundingBox();
        const instMat = new THREE.Matrix4();
        const instBox = new THREE.Box3();
        for (let i = 0; i < mesh.count; i++) {
          mesh.getMatrixAt(i, instMat);
          instMat.premultiply(mesh.matrixWorld);
          instBox.copy(geo.boundingBox).applyMatrix4(instMat);
          this._insertMeshBox(mesh, instBox);
        }
        continue;
      }
      _box.setFromObject(mesh);
      if (_box.isEmpty()) continue;
      _box.getSize(_size);
      const tris = geoTriCount(mesh.geometry);
      if ((_size.x > 42 || _size.z > 42) && tris > 256) {
        this._indexMeshTriangles(mesh, tris);
      } else if (_size.x > 160 || _size.z > 160) {
        this.smallLarge.push(mesh);
      } else {
        this._insertMeshBox(mesh, _box);
      }
    }
  }

  _insertMeshBox(mesh, box) {
    const minX = Math.floor(box.min.x / this.cellSize);
    const maxX = Math.floor(box.max.x / this.cellSize);
    const minZ = Math.floor(box.min.z / this.cellSize);
    const maxZ = Math.floor(box.max.z / this.cellSize);
    for (let gx = minX; gx <= maxX; gx++) {
      for (let gz = minZ; gz <= maxZ; gz++) {
        const key = `${gx},${gz}`;
        let bucket = this.cells.get(key);
        if (!bucket) this.cells.set(key, bucket = []);
        if (bucket[bucket.length - 1] !== mesh) bucket.push(mesh);
      }
    }
  }

  _indexMeshTriangles(mesh, triCount) {
    const geo = mesh.geometry;
    const pos = geo.attributes.position;
    const idx = geo.index;
    const wm = mesh.matrixWorld;
    const meshId = this.triVerts.length;
    const verts = new Float32Array(triCount * 9);
    const inv = 1 / this.triCellSize;

    for (let t = 0; t < triCount; t++) {
      const i0 = idx ? idx.getX(t * 3) : t * 3;
      const i1 = idx ? idx.getX(t * 3 + 1) : t * 3 + 1;
      const i2 = idx ? idx.getX(t * 3 + 2) : t * 3 + 2;
      _vA.fromBufferAttribute(pos, i0).applyMatrix4(wm);
      _vB.fromBufferAttribute(pos, i1).applyMatrix4(wm);
      _vC.fromBufferAttribute(pos, i2).applyMatrix4(wm);
      const o = t * 9;
      verts[o] = _vA.x; verts[o + 1] = _vA.y; verts[o + 2] = _vA.z;
      verts[o + 3] = _vB.x; verts[o + 4] = _vB.y; verts[o + 5] = _vB.z;
      verts[o + 6] = _vC.x; verts[o + 7] = _vC.y; verts[o + 8] = _vC.z;

      const minX = Math.floor(Math.min(_vA.x, _vB.x, _vC.x) * inv);
      const maxX = Math.floor(Math.max(_vA.x, _vB.x, _vC.x) * inv);
      const minZ = Math.floor(Math.min(_vA.z, _vB.z, _vC.z) * inv);
      const maxZ = Math.floor(Math.max(_vA.z, _vB.z, _vC.z) * inv);
      if ((maxX - minX + 1) * (maxZ - minZ + 1) > 48) {
        if (!this.smallLarge.includes(mesh)) this.smallLarge.push(mesh);
        continue;
      }
      for (let gx = minX; gx <= maxX; gx++) {
        for (let gz = minZ; gz <= maxZ; gz++) {
          const key = `${gx},${gz}`;
          let bucket = this.triCells.get(key);
          if (!bucket) this.triCells.set(key, bucket = []);
          bucket.push(meshId, o);
        }
      }
    }
    this.triVerts.push(verts);
    this.triCull.push(mesh.material?.side !== THREE.DoubleSide);
  }

  _queryMeshes(x, z, pad) {
    const out = this._meshOut;
    out.length = 0;
    const qid = ++this._queryId;
    const seen = this._seen;
    for (let i = 0; i < this.smallLarge.length; i++) {
      const m = this.smallLarge[i];
      seen.set(m, qid);
      out.push(m);
    }
    const minX = Math.floor((x - pad) / this.cellSize);
    const maxX = Math.floor((x + pad) / this.cellSize);
    const minZ = Math.floor((z - pad) / this.cellSize);
    const maxZ = Math.floor((z + pad) / this.cellSize);
    for (let gx = minX; gx <= maxX; gx++) {
      for (let gz = minZ; gz <= maxZ; gz++) {
        const bucket = this.cells.get(`${gx},${gz}`);
        if (!bucket) continue;
        for (let i = 0; i < bucket.length; i++) {
          const m = bucket[i];
          if (seen.get(m) === qid) continue;
          seen.set(m, qid);
          out.push(m);
        }
      }
    }
    return out;
  }

  hasHitWithin(raycaster, x, z, maxDist) {
    const meshes = this._queryMeshes(x, z, maxDist + 0.5);
    if (meshes.length) {
      const hits = raycaster.intersectObjects(meshes, false);
      if (hits.length > 0 && hits[0].distance < maxDist) return true;
    }
    const ray = raycaster.ray;
    const inv = 1 / this.triCellSize;
    const minX = Math.floor((x - maxDist) * inv);
    const maxX = Math.floor((x + maxDist) * inv);
    const minZ = Math.floor((z - maxDist) * inv);
    const maxZ = Math.floor((z + maxDist) * inv);
    const maxSq = maxDist * maxDist;
    for (let gx = minX; gx <= maxX; gx++) {
      for (let gz = minZ; gz <= maxZ; gz++) {
        const bucket = this.triCells.get(`${gx},${gz}`);
        if (!bucket) continue;
        for (let i = 0; i < bucket.length; i += 2) {
          const mid = bucket[i];
          const verts = this.triVerts[mid];
          const o = bucket[i + 1];
          _vA.set(verts[o], verts[o + 1], verts[o + 2]);
          _vB.set(verts[o + 3], verts[o + 4], verts[o + 5]);
          _vC.set(verts[o + 6], verts[o + 7], verts[o + 8]);
          if (ray.intersectTriangle(_vA, _vB, _vC, this.triCull[mid], _hit)) {
            if (_hit.distanceToSquared(ray.origin) < maxSq) return true;
          }
        }
      }
    }
    return false;
  }

  sampleGroundY(raycaster, x, fromY, z) {
    let bestBelow = -Infinity;
    let bestAny = -Infinity;
    let found = false;

    const meshes = this._queryMeshes(x, z, 0.5);
    if (meshes.length) {
      const hits = raycaster.intersectObjects(meshes, false);
      for (let i = 0; i < hits.length; i++) {
        const y = hits[i].point.y;
        found = true;
        if (y > bestAny) bestAny = y;
        if (y <= fromY - 0.1 && y > bestBelow) bestBelow = y;
      }
    }

    const ray = raycaster.ray;
    const far = raycaster.far;
    const gx = Math.floor(x / this.triCellSize);
    const gz = Math.floor(z / this.triCellSize);
    const bucket = this.triCells.get(`${gx},${gz}`);
    if (bucket) {
      for (let i = 0; i < bucket.length; i += 2) {
        const mid = bucket[i];
        const verts = this.triVerts[mid];
        const o = bucket[i + 1];
        _vA.set(verts[o], verts[o + 1], verts[o + 2]);
        _vB.set(verts[o + 3], verts[o + 4], verts[o + 5]);
        _vC.set(verts[o + 6], verts[o + 7], verts[o + 8]);
        if (ray.intersectTriangle(_vA, _vB, _vC, this.triCull[mid], _hit)) {
          const dist = fromY - _hit.y;
          if (dist < 0 || dist > far) continue;
          const y = _hit.y;
          found = true;
          if (y > bestAny) bestAny = y;
          if (y <= fromY - 0.1 && y > bestBelow) bestBelow = y;
        }
      }
    }

    if (!found) return null;
    return bestBelow > -Infinity ? bestBelow : bestAny;
  }
}
