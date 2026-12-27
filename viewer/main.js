import { detailSurfaces, grainTexture } from './surfaces.js';
import { lakeReflections } from './water.js';
import { gpuInfo, DynamicResolution, optimizeScene, QUALITY_PRESETS, SpatialColliderGrid } from './optimize.js';
import { CampusClock } from './campus-clock.js';
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { PhoneViewmodel } from './phone-viewmodel.js';
import { YesPlayMusicApp } from './yesplaymusic-ui.js';

const EYE_HEIGHT = 1.68;
const WALK_SPEED = 4.8;
const SPRINT_SPEED = 9.5;
const FLY_SPEED = 11.5;
const FLY_SPRINT_SPEED = 24.0;
const JUMP_VELOCITY = 6.2;
const GRAVITY = -18.0;
const STEP_UP_MAX = 0.58;
const WALL_CLEARANCE = 0.42;

const GLB_NORMAL_URL = '../export/campus_normal.glb';
const GLB_WINTER_URL = '../export/campus_winter.glb';
const GLB_INTERIORS_URL = '../export/campus_interiors.glb';
const TELEPORT_JSON_URL = '../export/teleport_points.json';

// Default landmarks converted from Blender Z-up (x, y, z) -> Three.js Y-up (x, z, -y)
const DEFAULT_TELEPORTS = [
  { key: '1', name: '南大门广场', pos: [33.5, 0.0, 196.0], lookAt: [28.5, 4.5, 162.0], season: 'sunny' },
  { key: '2', name: '至善广场·校徽岛', pos: [22.0, 0.0, 124.0], lookAt: [4.0, 7.5, 30.0] },
  { key: '3', name: '明德楼 2F 走廊', pos: [-26.0, 4.2, 24.0], lookAt: [-45.5, 5.8, 18.0] },
  { key: '4', name: '明德楼高三(29)班教室', pos: [-44.5, 4.2, 20.0], lookAt: [-44.5, 5.5, 12.0] },
  { key: '5', name: '教师办公室', pos: [-38.0, 4.2, 16.0], lookAt: [-42.0, 5.4, 10.0] },
  { key: '6', name: '理化实验室', pos: [-49.0, 4.2, 18.0], lookAt: [-49.0, 5.4, 10.0] },
  { key: '7', name: '至美楼中庭图书馆', pos: [4.0, 0.2, 34.0], lookAt: [4.0, 8.0, 18.0] },
  { key: '8', name: '学海·劝学长廊', pos: [20.5, 0.0, -51.2], lookAt: [38.5, 3.8, -99.0] },
  { key: '9', name: '冠通·水云墅三期', pos: [-298.0, 0.0, 113.0], lookAt: [-332.0, 4.6, 119.0] },
];

const SEASON_PRESETS = {
  winter: {
    label: '冬日初雪',
    skyTop: 0x5c738f,
    skyMid: 0xaabbd0,
    skyBottom: 0xe6edf5,
    sunColor: 0xe8f1ff,
    sunIntensity: 1.85,
    sunPos: [95, 145, 120],
    hemiSky: 0xdde9f8,
    hemiGround: 0x9aa5b5,
    hemiIntensity: 1.25,
    fogColor: 0xdce5f0,
    fogDensity: 0.0031,
    exposure: 1.02,
    snow: true,
  },
};

// Palette stops in degrees above the horizon. Interpolate in linear light.
const DAYLIGHT = [
  // height, zenith, middle, horizon, sun, ambient sky, ground, haze, direct, ambient, reflection
  [-10, 0x071026, 0x132749, 0x354768, 0xff9662, 0x99b4ec, 0x656988, 0x1f3457, 0, .53, .06],
  [-5,  0x152752, 0x4a517b, 0xd59380, 0xff935d, 0xa2b3e8, 0x5a5167, 0x535376, 0, .57, .084],
  [0,   0x2a5493, 0x93829c, 0xffbf83, 0xff8842, 0xffdbce, 0x79555a, 0xc49286, .12, .63, .16],
  [6,   0x3969aa, 0x9faace, 0xffdb9f, 0xffac62, 0xffe2d0, 0x805f51, 0xf5ba8c, 2.65, .77, .32],
  [20,  0x377bc2, 0x8ebcea, 0xffeed2, 0xffdbac, 0xe1eaff, 0x706954, 0xdad4c3, 3.3, .8, .48],
  [90,  0x2264ae, 0x7fb6ec, 0xe4f2ff, 0xfff2df, 0xd9ebff, 0x6b7058, 0xbdd4e7, 3.55, .82, .52],
].map(([height, ...values]) => ({
  height, colors: values.slice(0, 7).map(c => new THREE.Color(c)),
  direct: values[7], ambient: values[8], reflection: values[9],
}));

function blToThree(arr) {
  return [Number(arr[0]) || 0, Number(arr[2]) || 0, -(Number(arr[1]) || 0)];
}

async function fileExists(url) {
  try {
    const r = await fetch(url, { method: 'HEAD', cache: 'no-store' });
    return r.ok;
  } catch {
    return false;
  }
}

class CampusWalkthrough {
  constructor() {
    this.canvas = document.getElementById('scene-canvas');
    this.loadingOverlay = document.getElementById('loading-overlay');
    this.loadingText = document.getElementById('loading-text');
    this.loadingBar = document.getElementById('loading-bar');
    this.statusBanner = document.getElementById('status-banner');
    this.statusBannerText = document.getElementById('status-banner-text');
    this.telemetry = document.getElementById('telemetry');
    this.modePill = document.getElementById('hud-mode-pill');
    this.crosshair = document.getElementById('crosshair');
    this.pointerPrompt = document.getElementById('pointer-prompt');
    this.camOverlay = document.getElementById('cam-overlay');
    this.camFrame = document.getElementById('cam-frame');
    this.camFlash = document.getElementById('cam-flash');
    this.camToast = document.getElementById('cam-toast');
    this.cameraMode = false;
    this.cameraOrient = 'landscape';
    this._camToastTimer = null;

    this.renderer = new THREE.WebGLRenderer({
      canvas: this.canvas,
      antialias: true,
      powerPreference: 'high-performance',
    });
    const gpu = gpuInfo(this.renderer.getContext());
    this.lowPower = gpu.lowPower;
    this._gpuLabel = gpu.label;
    this._fpsSince = 0;
    this._frames = 0;
    this._fps = '';
    let savedQuality = null;
    try { savedQuality = localStorage.getItem('campus-quality'); } catch { /* ignore */ }
    this.quality = QUALITY_PRESETS[savedQuality] ? savedQuality : (this.lowPower ? 'medium' : 'high');
    this.drs = new DynamicResolution(this.renderer, { lowPower: this.lowPower, dpr: window.devicePixelRatio || 1, quality: this.quality });
    this.renderer.setSize(window.innerWidth, window.innerHeight);
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.05;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.shadowMap.autoUpdate = false;
    this.renderer.shadowMap.needsUpdate = true;
    this.renderer.autoClear = false;
    this._shadowAnchor = new THREE.Vector3(Infinity, Infinity, Infinity);
    this._shadowSunDir = new THREE.Vector3();
    this._shadowMoveSq = (QUALITY_PRESETS[this.quality].shadowMoveDist) ** 2;
    this.waterCtrl = null;
    this._lastTelemetry = '';
    this._lastFrameTs = 0;

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(68, window.innerWidth / window.innerHeight, 0.08, 2800);
    this.camera.rotation.order = 'YXZ';

    // Loaders (100% offline local Draco decoder!)
    this.dracoLoader = new DRACOLoader();
    this.dracoLoader.setDecoderPath('./vendor/draco/');
    this.gltfLoader = new GLTFLoader();
    this.gltfLoader.setDRACOLoader(this.dracoLoader);

    // Lighting & Sky
    this._setupSkyAndLights();
    this._setupSnowSystem();

    // Model cache
    this.loadedModels = { normal: null, winter: null, interiors: null, placeholder: null };
    this.activeMainGroup = null;
    this.activeOpt = null;
    this.colliders = [];
    this.groundColliders = [];
    this.colliderGrid = null;
    this.groundGrid = null;
    this.currentSeason = 'sunny';

    // First-person player state (smooth look, velocity damping & stair step easing)
    this.playerPos = new THREE.Vector3(33.5, 0.0, 196.0);
    this.smoothY = 0.0;
    this.velX = 0;
    this.velZ = 0;
    this.flyVelY = 0;
    this.velY = 0;
    this.yaw = 0.14;
    this.pitch = -0.02;
    this.smoothYaw = this.yaw;
    this.smoothPitch = this.pitch;
    this.isGrounded = true;
    this.flyMode = false;
    this._isMoving = false;
    this.keys = new Set();
    this.lastSpaceTap = 0;
    this.pointerLocked = false;
    this.dragging = false;
    this.lastMouse = { x: 0, y: 0 };
    this.bobPhase = 0;

    // Raycasters
    this.downRay = new THREE.Raycaster();
    this.downRay.far = 48;
    this.wallRay = new THREE.Raycaster();
    this.wallRay.far = WALL_CLEARANCE + 0.35;
    this._rayOrigin = new THREE.Vector3();
    this._downDir = new THREE.Vector3(0, -1, 0);
    this._dxDir = new THREE.Vector3();
    this._dzDir = new THREE.Vector3();
    this._tmpVec = new THREE.Vector3();
    this._tmpFwd = new THREE.Vector3();
    this._tmpRight = new THREE.Vector3();

    // Music App + 3D Hand/Phone Viewmodel
    this.musicApp = new YesPlayMusicApp({
      onRequestClose: () => this.closePhone(),
      onOpenCamera: () => this.openCamera(),
    });
    this.phoneVM = new PhoneViewmodel(window.innerWidth / window.innerHeight, 68, {
      onZoomStart: () => {
        this.musicApp.openUI();
      },
      onLowerStart: () => {
        this.musicApp.closeUI();
      },
    });

    this.teleports = [...DEFAULT_TELEPORTS];

    this.nightLights = new Map();
    this.night = { value: 0 };
    this.windTime = { value: 0 };
    this.snow = { value: 0 };
    this.campusClock = new CampusClock(sun => this._setDaylight(sun));
    this._bindEvents();
    this._syncQualityButtons();
    this.campusClock.set('live');
    this.teleportTo(0, true);

    this.clock = new THREE.Clock();
    this.elapsed = 0;
    this._animate = this._animate.bind(this);
    requestAnimationFrame(this._animate);

    this._bootstrapScene();
  }

  _setupSkyAndLights() {
    this.skyUniforms = {
      topColor: { value: new THREE.Color(0x3b82d6) },
      midColor: { value: new THREE.Color(0x8cc0f2) },
      bottomColor: { value: new THREE.Color(0xeaf4ff) },
      sunDir: { value: new THREE.Vector3(0.5, 0.7, 0.4).normalize() },
      sunColor: { value: new THREE.Color(0xfff3dc) },
      daylight: { value: 0 }, // Keep the static reflection map free of a second sun.
      twilight: { value: 0 },
      grain: { value: grainTexture() },
      drift: { value: 0 },
    };
    const skyGeo = new THREE.SphereGeometry(2200, 32, 20);
    const skyMat = new THREE.ShaderMaterial({
      side: THREE.BackSide,
      depthWrite: false,
      uniforms: this.skyUniforms,
      vertexShader: `
        varying vec3 vWorldDir;
        void main() {
          vec4 wp = modelMatrix * vec4(position, 1.0);
          vWorldDir = normalize(position);
          gl_Position = projectionMatrix * viewMatrix * wp;
        }
      `,
      fragmentShader: `
        uniform vec3 topColor;
        uniform vec3 midColor;
        uniform vec3 bottomColor;
        uniform vec3 sunDir;
        uniform vec3 sunColor;
        uniform float daylight;
        uniform float twilight;
        uniform sampler2D grain;
        uniform float drift;
        varying vec3 vWorldDir;
        void main() {
          float h = clamp(vWorldDir.y, -0.2, 1.0);
          vec3 col = mix(bottomColor, midColor, smoothstep(-0.05, 0.24, h));
          col = mix(col, topColor, smoothstep(0.18, 0.85, h));
          float sunAmt = max(dot(normalize(vWorldDir), normalize(sunDir)), 0.0);
          if (daylight < 0.0) {
            col += sunColor * (pow(sunAmt, 380.0) * 1.4 + pow(sunAmt, 14.0) * 0.18);
            gl_FragColor = vec4(col, 1.0);
            return;
          }
          float glow = pow(sunAmt, 5.0) * twilight;
          col = mix(col, vec3(1.0, 0.31, 0.1), glow * 0.68);
          // Project the sky onto a high, wind-stretched cloud layer.
          vec3 ray = normalize(vWorldDir);
          vec2 uv = ray.xz / max(.04, ray.y + .03) * vec2(.009, .018) + vec2(drift, .23);
          float vapour = 0.;
          for (int i = 0; i < 5; i++) {
            vapour += (texture2D(grain, uv).r - .5) * exp2(-.72 * float(i));
            uv = mat2(1.69, 1.15, -1.15, 1.69) * uv;
          }
          float cloud = smoothstep(.045, .49, vapour) * smoothstep(.01, .19, ray.y);
          vec3 silver = mix(vec3(.93, .96, 1.), vec3(1., .53, .32), twilight);
          vec3 shade = mix(midColor * .76, silver, .78 - .43 * cloud + glow * .26);
          col = mix(col, shade, cloud * (.58 * daylight + .12 * twilight));
          float disc = smoothstep(0.99996, 0.999985, sunAmt);
          col += daylight * sunColor * (disc * 4.0 + pow(sunAmt, 700.0) * 0.63 + pow(sunAmt, 36.0) * 0.24);
          gl_FragColor = vec4(col, 1.0);
          #include <colorspace_fragment>
        }
      `,
    });
    this.skyDome = new THREE.Mesh(skyGeo, skyMat);
    this.scene.add(this.skyDome);

    this.scene.fog = new THREE.FogExp2(0xd7e7f7, 0.00115);

    this.hemiLight = new THREE.HemisphereLight(0xd9ebff, 0x6b7058, 1.15);
    this.scene.add(this.hemiLight);

    this.sunLight = new THREE.DirectionalLight(0xfff3dc, 2.75);
    this.sunLight.position.set(140, 195, 110);
    this.sunLight.castShadow = true;
    const maxTex = this.renderer.capabilities.maxTextureSize || 2048;
    const wantShadow = QUALITY_PRESETS[this.quality].shadowRes;
    const shadowRes = Math.min(wantShadow, this.lowPower ? 2048 : maxTex);
    this.sunLight.shadow.mapSize.set(shadowRes, shadowRes);
    this.sunLight.shadow.bias = -0.00035;
    this.sunLight.shadow.normalBias = 0.05;
    this.sunLight.shadow.camera.near = 20;

    // Generate lightweight procedural sky environment map via PMREM for authentic WebGL reflections & metals
    try {
      const pmrem = new THREE.PMREMGenerator(this.renderer);
      const envScene = new THREE.Scene();
      const envDome = new THREE.Mesh(new THREE.SphereGeometry(20, 24, 16), skyMat);
      envScene.add(envDome);
      const envRT = pmrem.fromScene(envScene, 0.04);
      this.scene.environment = envRT.texture;
      if ('environmentIntensity' in this.scene) this.scene.environmentIntensity = 0.78;
      pmrem.dispose();
    } catch {
      // non-fatal on software WebGL
    }
    this.sunLight.shadow.camera.far = 620;
    const d = 145;
    this.sunLight.shadow.camera.left = -d;
    this.sunLight.shadow.camera.right = d;
    this.sunLight.shadow.camera.top = d;
    this.sunLight.shadow.camera.bottom = -d;
    this.sunLight.shadow.bias = -0.0005;
    this.scene.add(this.sunLight);
    this.scene.add(this.sunLight.target);

    // Subtle cool bounce fill light opposite sun
    this.fillLight = new THREE.DirectionalLight(0xb8d4ff, 0.45);
    this.fillLight.position.set(-120, 75, -100);
    this.scene.add(this.fillLight);
  }

  _setupSnowSystem() {
    const count = 3000;
    const positions = new Float32Array(count * 3);
    this.snowSpeeds = new Float32Array(count);
    this.snowDrifts = new Float32Array(count);
    const span = 120;
    const height = 56;
    for (let i = 0; i < count; i++) {
      positions[i * 3 + 0] = (Math.random() - 0.5) * span;
      positions[i * 3 + 1] = Math.random() * height;
      positions[i * 3 + 2] = (Math.random() - 0.5) * span;
      this.snowSpeeds[i] = 1.6 + Math.random() * 1.9;
      this.snowDrifts[i] = Math.random() * Math.PI * 2;
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));

    // Soft round snowflake sprite
    const c = document.createElement('canvas');
    c.width = 32; c.height = 32;
    const ctx = c.getContext('2d');
    const g = ctx.createRadialGradient(16, 16, 1, 16, 16, 15);
    g.addColorStop(0, 'rgba(255,255,255,1)');
    g.addColorStop(0.5, 'rgba(240,248,255,0.85)');
    g.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 32, 32);

    const mat = new THREE.PointsMaterial({
      color: 0xffffff,
      size: 0.28,
      map: new THREE.CanvasTexture(c),
      transparent: true,
      opacity: 0.88,
      depthWrite: false,
    });
    this.snowPoints = new THREE.Points(geo, mat);
    this.snowPoints.frustumCulled = false;
    this.snowPoints.visible = false;
    this.scene.add(this.snowPoints);
    this.snowSpan = span;
    this.snowHeight = height;
  }

  _buildFallbackPlaza() {
    if (this.loadedModels.placeholder) return this.loadedModels.placeholder;
    const g = new THREE.Group();
    g.name = 'FallbackPlaza';

    // Expansive grass ground
    const lawn = new THREE.Mesh(
      new THREE.PlaneGeometry(1600, 1600),
      new THREE.MeshStandardMaterial({ color: 0x4f7a44, roughness: 0.94 })
    );
    lawn.rotation.x = -Math.PI * 0.5;
    lawn.position.y = -0.04;
    lawn.receiveShadow = true;
    g.add(lawn);

    // Granite South Gate plaza centered around default spawn (33.5, 0, 196)
    const plaza = new THREE.Mesh(
      new THREE.BoxGeometry(92, 0.12, 165),
      new THREE.MeshStandardMaterial({ color: 0xc2c6cc, roughness: 0.72 })
    );
    plaza.position.set(22, -0.06, 128);
    plaza.receiveShadow = true;
    g.add(plaza);

    // Stylized 南大门 horizontal stone lintel & terracotta piers
    const stoneMat = new THREE.MeshStandardMaterial({ color: 0xe3dfd5, roughness: 0.68 });
    const brickMat = new THREE.MeshStandardMaterial({ color: 0x9b4d3e, roughness: 0.78 });
    const lintel = new THREE.Mesh(new THREE.BoxGeometry(36, 2.2, 6.2), stoneMat);
    lintel.position.set(28.5, 7.6, 164);
    lintel.castShadow = true;
    g.add(lintel);
    [13, 22, 35, 44].forEach((px) => {
      const pier = new THREE.Mesh(new THREE.BoxGeometry(2.6, 6.8, 3.2), brickMat);
      pier.position.set(px, 3.4, 164);
      pier.castShadow = true;
      g.add(pier);
    });

    // Stylized distant 明德楼 / 至美楼 silhouettes
    const hall = new THREE.Mesh(new THREE.BoxGeometry(76, 21, 18), stoneMat);
    hall.position.set(4, 10.5, 22);
    hall.castShadow = true;
    hall.receiveShadow = true;
    g.add(hall);
    const wing = new THREE.Mesh(new THREE.BoxGeometry(20, 18, 56), stoneMat);
    wing.position.set(-45, 9, 20);
    wing.castShadow = true;
    g.add(wing);

    // Stylized campus trees lining the avenue
    const trunkMat = new THREE.MeshStandardMaterial({ color: 0x5c4632, roughness: 0.92 });
    const leafMat = new THREE.MeshStandardMaterial({ color: 0x3b6e3c, roughness: 0.85 });
    const ginkgoMat = new THREE.MeshStandardMaterial({ color: 0xd4a644, roughness: 0.82 });
    for (let i = 0; i < 10; i++) {
      const z = 148 - i * 11.5;
      [-4, 58].forEach((x, side) => {
        const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.38, 4.2, 8), trunkMat);
        trunk.position.set(x, 2.1, z);
        trunk.castShadow = true;
        g.add(trunk);
        const crown = new THREE.Mesh(new THREE.SphereGeometry(2.8 + (i % 3) * 0.4, 10, 8), (i + side) % 3 === 0 ? ginkgoMat : leafMat);
        crown.position.set(x, 5.6, z);
        crown.castShadow = true;
        g.add(crown);
      });
    }

    // Flagpole in 至善广场
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.14, 16, 10), new THREE.MeshStandardMaterial({ color: 0xe5e7eb, metalness: 0.8, roughness: 0.25 }));
    pole.position.set(22, 8, 92);
    g.add(pole);

    this.loadedModels.placeholder = g;
    return g;
  }

  _collectColliders(root) {
    const colliders = [];
    const groundColliders = [];
    root.traverse((obj) => {
      if (!obj.isMesh || !obj.geometry) return;
      const n = (obj.name || '').toLowerCase();
      const mn = (obj.material?.name || '').toLowerCase();
      // Skip foliage/glass/water/snowflakes/lights from blocking walking
      const isTransparent = obj.material?.transparent && (obj.material?.opacity ?? 1) < 0.65;
      const isNonSolid = /leaf|leaves|foliage|grass|flower|bush|shrub|hedge|reed|glass|window_glass|water|lake|pond|snow|cloud|sky|sign|banner|decal/.test(n) ||
                         /spray_|leaf|foliage|hedge|island_|glass|water|alpha|cutout|emissive/.test(mn);
      if (!isNonSolid && !isTransparent) {
        colliders.push(obj);
      }
      if (!/leaf|leaves|foliage|cloud|sky|snow|shrub|bush|hedge|reed|proto_tree/.test(n) && !/spray_|leaf|foliage|hedge|island_/.test(mn)) {
        groundColliders.push(obj);
      }
    });
    return { colliders, groundColliders };
  }

  _setMainModel(group) {
    if (this.activeMainGroup) this.scene.remove(this.activeMainGroup);
    this.activeMainGroup = group;
    this.activeOpt = group.userData.opt || null;
    this.scene.add(group);
    const roots = [group];
    if (this.loadedModels.interiors) roots.push(this.loadedModels.interiors);
    this.colliders = [];
    this.groundColliders = [];
    roots.forEach((r) => {
      const res = this._collectColliders(r);
      this.colliders.push(...res.colliders);
      this.groundColliders.push(...res.groundColliders);
    });
    this.colliderGrid = new SpatialColliderGrid(this.colliders, 16);
    this.groundGrid = new SpatialColliderGrid(this.groundColliders, 16);
    this._shadowAnchor.set(Infinity, Infinity, Infinity);
    this.renderer.shadowMap.needsUpdate = true;
  }

  _prepGltfScene(root) {
    const presetAniso = QUALITY_PRESETS[this.quality]?.aniso || 4;
    const maxAniso = Math.min(presetAniso, this.renderer.capabilities.getMaxAnisotropy?.() || 4);
    root.traverse((obj) => {
      if (!obj.isMesh) return;
      const isHuge = obj.geometry?.boundingSphere?.radius > 220;
      obj.castShadow = !isHuge && !/grass|ground|road|lawn|water|sky|cloud|plaza|sidewalk/i.test(obj.name || '');
      obj.receiveShadow = true;
      if (obj.material) {
        const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
        mats.forEach((m) => {
          [m.map, m.normalMap, m.roughnessMap].forEach((tx) => {
            if (tx) {
              tx.anisotropy = maxAniso;
              tx.needsUpdate = true;
            }
          });
          if (/spray_|leaf|foliage|branch/i.test(m.name || '')) {
            if (m.map) {
              m.alphaTest = 0.36;
              m.transparent = false;
            }
            m.side = THREE.DoubleSide;
            m.roughness = 0.68;
            m.needsUpdate = true;
          }
        });
      }
    });
    return root;
  }

  async _loadGlb(url, label) {
    return new Promise((resolve, reject) => {
      this.gltfLoader.load(
        url,
        (gltf) => resolve(this._prepGltfScene(gltf.scene)),
        (ev) => {
          if (ev.total > 0) {
            const pct = Math.min(96, Math.round((ev.loaded / ev.total) * 100));
            this.loadingBar.style.width = `${Math.max(15, pct)}%`;
            this.loadingText.textContent = `正在加载 ${label}… ${pct}% (${(ev.loaded / 1048576).toFixed(1)} MB)`;
          } else {
            this.loadingText.textContent = `正在加载 ${label}… ${(ev.loaded / 1048576).toFixed(1)} MB`;
          }
        },
        (err) => reject(err)
      );
    });
  }

  async _loadTeleports() {
    if (!(await fileExists(TELEPORT_JSON_URL))) return;
    try {
      const r = await fetch(TELEPORT_JSON_URL, { cache: 'no-store' });
      const raw = await r.json();
      const arr = Array.isArray(raw) ? raw : (raw.points || raw.teleports || []);
      const isBlender = !Array.isArray(raw) && (
        String(raw.coordSystem || '').toLowerCase().includes('blender') ||
        String(raw.coordSystem || '').toLowerCase().includes('z_up') ||
        raw.up === 'z' || raw.format === 'blender'
      );
      if (!arr.length) return;

      this.teleports = arr.slice(0, 10).map((pt, i) => {
        const rawPos = pt.pos || pt.position || pt.location || [0, 0, 0];
        const rawLook = pt.lookAt || pt.target || null;
        const coordIsBl = pt.zUp === true || String(pt.coordSystem || '').toLowerCase().includes('blender') || isBlender;
        const pos = coordIsBl ? blToThree(rawPos) : [Number(rawPos[0]) || 0, Number(rawPos[1]) || 0, Number(rawPos[2]) || 0];
        if (coordIsBl && pos[1] >= 1.5) {
          pos[1] = Math.max(0, pos[1] - EYE_HEIGHT);
        }
        const lookAt = rawLook
          ? (coordIsBl ? blToThree(rawLook) : [Number(rawLook[0]) || 0, Number(rawLook[1]) || 0, Number(rawLook[2]) || 0])
          : null;
        const convertedYaw = (coordIsBl && Number.isFinite(pt.yaw)) ? (pt.yaw - Math.PI * 0.5) : pt.yaw;
        return {
          key: String(pt.key || i + 1),
          name: pt.name || pt.label || `点位 ${i + 1}`,
          pos,
          lookAt,
          yaw: convertedYaw,
          pitch: Number.isFinite(pt.pitch) ? pt.pitch : 0.0,
          season: pt.season || '',
        };
      });
    } catch {
      // keep defaults
    }
  }

  async _bootstrapScene() {
    this.loadingBar.style.width = '18%';
    await this._loadTeleports();

    // Load primary campus GLB (already embeds all 138 enterable interiors + Zhimei Atrium!)
    const hasNormal = await fileExists(GLB_NORMAL_URL);
    if (hasNormal) {
      try {
        const normal = await this._loadGlb(GLB_NORMAL_URL, '襄阳四中校园主场景');
        this._prepareNightLighting(normal);
        await detailSurfaces(normal, this.skyUniforms, this.renderer, this.night, this.windTime, this.snow);
        const opt = optimizeScene(normal, { lowPower: this.lowPower });
        opt.setQuality(this.quality);
        normal.userData.opt = opt;
        this.waterCtrl = await lakeReflections(normal, this.night, this.skyUniforms, opt.reflectionHidden, this.snow, this.lowPower).catch(err => { console.warn('Lake reflection unavailable', err); return null; });
        this.waterCtrl?.setQuality(QUALITY_PRESETS[this.quality]);
        this.campusClock.update(true);
        this._setMainModel(normal);
        this.teleportTo(0, true);
        this._updateMovement(0);
        this._positionSun();
        // Precompile shaders while loading overlay is visible to eliminate first-turn stutters
        this.loadingText.textContent = '正在预编译着色器…';
        try {
          if (typeof this.renderer.compileAsync === 'function') {
            await this.renderer.compileAsync(this.scene, this.camera);
          } else {
            this.renderer.compile(this.scene, this.camera);
          }
          this.renderer.clear();
          this.renderer.render(this.scene, this.camera);
        } catch {
          // non-fatal on software WebGL
        }
        this.loadedModels.normal = normal;
        this.statusBanner.classList.add('hidden');
        this._dismissLoading();
        return;
      } catch (err) {
        console.warn('[viewer] Failed loading campus_normal.glb:', err);
      }
    }

    // Graceful fallback plaza when GLB is still exporting
    const fallback = this._buildFallbackPlaza();
    this._setMainModel(fallback);
    this.teleportTo(0, true);
    this.showBanner('等待 export/campus_normal.glb 导出中 · 已启用预览广场，可先体验第一人称漫游与举手机听歌');
    this._dismissLoading();
  }

  _dismissLoading() {
    this.loadingBar.style.width = '100%';
    setTimeout(() => {
      this.loadingOverlay.classList.add('fade-out');
      setTimeout(() => {
        this.loadingOverlay.style.display = 'none';
      }, 460);
    }, 180);
  }

  showBanner(msg) {
    this.statusBannerText.textContent = msg;
    this.statusBanner.classList.remove('hidden');
  }

  _prepareNightLighting(root) {
    const gains = { lamp_warm: 2.5, corridor_led_warm: 1.6, warm_interior_lit: 32 };
    root.traverse(obj => {
      let m = obj.material;
      if (!m?.emissive) return;
      if (gains[m.name]) this.nightLights.set(m, { base: m.emissiveIntensity, gain: gains[m.name] });
      const pillar = obj.parent?.name === 'Zhishan_Culture_Pillars';
      const gate = obj.parent?.name === 'SouthGate_Main';
      const plaza = ['Zhishan_Plaza_Stone', 'Zhishan_Plaza_Inlays'].includes(obj.name);
      if (m.name === 'lakeside_led_gold' || m.name === 'gate_gilt' || (pillar && m.name === 'gold_metal')) {
        m = obj.material = m.clone();
        m.emissive.setHex(0xffbc68);
        this.nightLights.set(m, { base: 0, gain: pillar ? 2.5 : m.name === 'lakeside_led_gold' ? 3.1 : .78 });
      } else if (pillar || gate || plaza) {
        // Match the lamp rows in build_campus_arch.py without adding a light pass per post.
        m = obj.material = m.clone();
        m.onBeforeCompile = shader => {
          shader.uniforms.night = this.night;
          shader.vertexShader = 'varying vec3 vCampus;\n' + shader.vertexShader.replace(
            '#include <project_vertex>', `#include <project_vertex>
            vec4 campusWorld = vec4(transformed, 1.);
            #ifdef USE_INSTANCING
              campusWorld = instanceMatrix * campusWorld;
            #endif
            vCampus = (modelMatrix * campusWorld).xyz;`);
          shader.fragmentShader = 'varying vec3 vCampus; uniform float night;\n' + shader.fragmentShader.replace(
            '#include <emissivemap_fragment>', `#include <emissivemap_fragment>
            if (night > 0.) {
              vec2 local = mat2(.98994, -.14152, .14152, .98994) * (vec2(vCampus.x, -vCampus.z) - vec2(20.83, -106.08));
              float row = clamp(floor((local.y - 29.) / 21. + .5), 0., 3.);
              vec2 delta = vec2(abs(local.x) - 21.2, local.y - 29. - 21. * row);
              float pool = .68 * exp(-dot(delta, delta) / 39.) * exp(-.18 * vCampus.y);
              vec2 gate = vec2(abs(local.x) - 10., local.y + 51.);
              float uplight = exp(-dot(gate,gate) / 54.) * (.22 + .58 * smoothstep(0., 9., vCampus.y));
              totalEmissiveRadiance += night * diffuseColor.rgb * vec3(1., .57, .24) * (pool + uplight);
            }`);
        };
      }
    });
  }

  _setDaylight({ x, y, z, elevation }) {
    if (this.currentSeason === 'winter') return;
    const sky = this.skyUniforms;
    const i = Math.max(1, DAYLIGHT.findIndex(stop => elevation <= stop.height));
    const a = DAYLIGHT[i-1], b = DAYLIGHT[i];
    const t = THREE.MathUtils.smoothstep(elevation, a.height, b.height);
    const mix = (u, v) => THREE.MathUtils.lerp(u, v, t);
    const night = 1 - THREE.MathUtils.smoothstep(elevation, -6, 4);
    const twilight = THREE.MathUtils.smoothstep(elevation, -9, -1) *
      (1 - THREE.MathUtils.smoothstep(elevation, 2, 15));
    const targets = [sky.topColor.value, sky.midColor.value, sky.bottomColor.value, sky.sunColor.value,
      this.hemiLight.color, this.hemiLight.groundColor, this.scene.fog.color];
    targets.forEach((color, j) => color.lerpColors(a.colors[j], b.colors[j], t));
    sky.sunDir.value.set(x, y, z);
    sky.daylight.value = THREE.MathUtils.smoothstep(elevation, -1, 1);
    sky.twilight.value = twilight;
    sky.drift.value = this.campusClock.minute / 3600;
    // A cooler eastern dawn, deeper amber in the west.
    if (x > 0) {
      sky.sunColor.value.g += .13 * twilight;
      sky.sunColor.value.b += .12 * twilight;
      this.scene.fog.color.b += .16 * twilight;
    }
    this.sunLight.color.copy(sky.sunColor.value);
    this.sunLight.intensity = mix(a.direct, b.direct);
    this.hemiLight.intensity = mix(a.ambient, b.ambient);
    this.fillLight.position.set(-x, .6, -z);
    this.fillLight.intensity = .24 - .18 * night;
    this.scene.environmentIntensity = mix(a.reflection, b.reflection);
    this.scene.fog.density = .00142 + .0004 * twilight + .0006 * night;
    this.renderer.toneMappingExposure = 1 + .10 * twilight;
    this.night.value = night;
    this.snow.value = 0;
    for (const [m, light] of this.nightLights) {
      m.emissiveIntensity = light.base + night * light.gain;
    }
  }

  _winterLight() {
    const p = SEASON_PRESETS.winter;
    this.skyUniforms.daylight.value = -1;
    this.night.value = 0;
    this.snow.value = 1;
    this.fillLight.position.set(-120, 75, -100);
    for (const [m, light] of this.nightLights) m.emissiveIntensity = light.base;
    this.skyUniforms.topColor.value.setHex(p.skyTop);
    this.skyUniforms.midColor.value.setHex(p.skyMid);
    this.skyUniforms.bottomColor.value.setHex(p.skyBottom);
    this.skyUniforms.sunColor.value.setHex(p.sunColor);
    this.skyUniforms.sunDir.value.set(...p.sunPos).normalize();

    this.sunLight.color.setHex(p.sunColor);
    this.sunLight.intensity = p.sunIntensity;
    this.sunLight.position.set(...p.sunPos);
    this.hemiLight.color.setHex(p.hemiSky);
    this.hemiLight.groundColor.setHex(p.hemiGround);
    this.hemiLight.intensity = p.hemiIntensity;
    this.fillLight.intensity = 0.45;
    this.scene.environmentIntensity = 0.78;

    this.scene.fog.color.setHex(p.fogColor);
    this.scene.fog.density = p.fogDensity;
    this.renderer.toneMappingExposure = p.exposure;
  }

  async applySeason(seasonKey, trySwapGlb = true) {
    this.currentSeason = seasonKey;
    const winter = seasonKey === 'winter';
    this.campusClock.toggle.classList.toggle('active', !winter);
    document.querySelector('[data-season="winter"]').classList.toggle('active', winter);
    this.snowPoints.visible = winter;
    if (winter) this._winterLight();
    else this.campusClock.update(true);
    this._shadowAnchor.set(Infinity, Infinity, Infinity);
    this.renderer.shadowMap.needsUpdate = true;

    if (!trySwapGlb) return;
    if (seasonKey === 'winter') {
      if (this.loadedModels.winter) {
        this._setMainModel(this.loadedModels.winter);
      } else if (await fileExists(GLB_WINTER_URL)) {
        try {
          this.showBanner('正在加载冬日初雪场景 campus_winter.glb …');
          const winter = await this._loadGlb(GLB_WINTER_URL, '冬日初雪校园');
          this.loadedModels.winter = winter;
          if (this.currentSeason === 'winter') this._setMainModel(winter);
          this.statusBanner.classList.add('hidden');
        } catch {
          this.statusBanner.classList.add('hidden');
        }
      }
    } else if (this.loadedModels.normal && this.activeMainGroup !== this.loadedModels.normal) {
      this._setMainModel(this.loadedModels.normal);
    }
  }

  teleportTo(index, silent = false) {
    const tp = this.teleports[index];
    if (!tp) return;
    this.playerPos.set(tp.pos[0], tp.pos[1], tp.pos[2]);
    this.velY = 0;

    if (tp.lookAt) {
      const dx = tp.lookAt[0] - tp.pos[0];
      const dy = tp.lookAt[1] - (tp.pos[1] + EYE_HEIGHT);
      const dz = tp.lookAt[2] - tp.pos[2];
      const distXZ = Math.hypot(dx, dz) || 1;
      this.yaw = Math.atan2(-dx, -dz);
      this.pitch = THREE.MathUtils.clamp(Math.atan2(dy, distXZ), -1.35, 1.35);
    } else {
      if (Number.isFinite(tp.yaw)) this.yaw = tp.yaw;
      if (Number.isFinite(tp.pitch)) this.pitch = tp.pitch;
    }

    // Snap down onto actual floor if standing slightly above/below GLB geometry
    this.activeOpt?.updateCulling(this.playerPos, true);
    const groundY = this._sampleGroundY(this.playerPos.x, this.playerPos.y + 3.2, this.playerPos.z);
    if (groundY !== null && Math.abs(groundY - this.playerPos.y) < 3.5) {
      this.playerPos.y = groundY;
    }
    this.smoothY = this.playerPos.y;
    this.smoothYaw = this.yaw;
    this.smoothPitch = this.pitch;
    this.velX = 0;
    this.velZ = 0;
    this.flyVelY = 0;
    this._shadowAnchor.set(Infinity, Infinity, Infinity);
    this.renderer.shadowMap.needsUpdate = true;

    if (tp.season && !silent) this.applySeason(tp.season, true);
  }

  togglePhone() {
    if (this.cameraMode) {
      this.closeCamera(false);
      return;
    }
    if (this.phoneVM.isOpenOrOpening()) this.closePhone();
    else this.openPhone();
  }

  openPhone() {
    if (this.cameraMode) this.closeCamera(true);
    if (this.pointerLocked) document.exitPointerLock?.();
    this.keys.clear();
    this.phoneVM.raise();
  }

  closePhone() {
    this.phoneVM.lower();
  }

  openCamera() {
    this.cameraMode = true;
    this.musicApp.closeUI();
    document.body.classList.add('camera-mode');
    this.camOverlay.classList.remove('hidden');
    this.camOverlay.setAttribute('aria-hidden', 'false');
    this.setCameraOrient(this.cameraOrient);
  }

  closeCamera(returnToPhone = false) {
    this.cameraMode = false;
    document.body.classList.remove('camera-mode');
    this.camOverlay.classList.add('hidden');
    this.camOverlay.setAttribute('aria-hidden', 'true');
    if (returnToPhone) {
      this.musicApp.openUI();
    } else {
      this.phoneVM.lower();
    }
  }

  setCameraOrient(orient) {
    this.cameraOrient = orient === 'portrait' ? 'portrait' : 'landscape';
    this.camFrame.classList.toggle('landscape', this.cameraOrient === 'landscape');
    this.camFrame.classList.toggle('portrait', this.cameraOrient === 'portrait');
    document.querySelectorAll('.cam-orient-btn').forEach((b) => {
      b.classList.toggle('active', b.dataset.orient === this.cameraOrient);
    });
  }

  capturePhoto() {
    const portrait = this.cameraOrient === 'portrait';
    const outW = portrait ? 1080 : 1920;
    const outH = portrait ? 1920 : 1080;

    // Match the exact crop visible inside #cam-frame without distortion or zoom
    const rect = this.camFrame.getBoundingClientRect();
    const hFrac = Math.min(1, Math.max(0.1, (rect.height || window.innerHeight) / (window.innerHeight || 1)));
    const prevAspect = this.camera.aspect;
    const prevFov = this.camera.fov;
    const prevPR = this.renderer.getPixelRatio();
    const prevSize = new THREE.Vector2();
    this.renderer.getSize(prevSize);

    let dataUrl = '';
    try {
      const cropFov = 2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(prevFov * 0.5)) * hFrac) * 180 / Math.PI;
      this.renderer.setPixelRatio(1);
      this.renderer.setSize(outW, outH, false);
      this.camera.aspect = outW / outH;
      this.camera.fov = cropFov;
      this.camera.updateProjectionMatrix();
      this.renderer.clear();
      this.renderer.render(this.scene, this.camera);
      dataUrl = this.renderer.domElement.toDataURL('image/png');
    } finally {
      this.renderer.setPixelRatio(prevPR);
      this.renderer.setSize(prevSize.x, prevSize.y, false);
      this.camera.aspect = prevAspect;
      this.camera.fov = prevFov;
      this.camera.updateProjectionMatrix();
      this.renderer.clear();
      this.renderer.render(this.scene, this.camera);
    }

    if (!dataUrl) return;
    const now = new Date();
    const pad = n => String(n).padStart(2, '0');
    const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
    const filename = `xiangyang-no4-${this.cameraOrient}-${stamp}.png`;
    const a = document.createElement('a');
    a.href = dataUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();

    // Brief shutter flash + confirmation toast
    this.camFlash.classList.add('active');
    requestAnimationFrame(() => this.camFlash.classList.remove('active'));
    this.camToast.textContent = `已保存原图 ${outW}×${outH} (${filename})`;
    this.camToast.classList.remove('hidden');
    clearTimeout(this._camToastTimer);
    this._camToastTimer = setTimeout(() => this.camToast.classList.add('hidden'), 2400);
    return { filename, width: outW, height: outH };
  }

  _syncQualityButtons() {
    document.querySelectorAll('[data-quality]').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.quality === this.quality);
    });
  }

  setQuality(level, persist = true) {
    if (!QUALITY_PRESETS[level]) return;
    this.quality = level;
    const p = QUALITY_PRESETS[level];
    if (persist) {
      try { localStorage.setItem('campus-quality', level); } catch { /* ignore */ }
    }
    this._syncQualityButtons();
    this.drs.setQuality(level, window.devicePixelRatio || 1);
    this._shadowMoveSq = p.shadowMoveDist * p.shadowMoveDist;

    // Resize directional shadow map cleanly on the fly
    const maxTex = this.renderer.capabilities.maxTextureSize || 2048;
    const targetShadow = Math.min(p.shadowRes, this.lowPower ? 2048 : maxTex);
    if (this.sunLight.shadow.mapSize.width !== targetShadow) {
      this.sunLight.shadow.mapSize.set(targetShadow, targetShadow);
      this.sunLight.shadow.map?.dispose();
      this.sunLight.shadow.map = null;
    }

    // Update texture anisotropy on all loaded campus meshes
    const maxAniso = Math.min(p.aniso, this.renderer.capabilities.getMaxAnisotropy?.() || 4);
    for (const grp of Object.values(this.loadedModels)) {
      if (!grp) continue;
      grp.traverse((obj) => {
        if (!obj.isMesh || !obj.material) return;
        const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
        for (const m of mats) {
          for (const tx of [m.map, m.normalMap, m.roughnessMap]) {
            if (tx && tx.anisotropy !== maxAniso) {
              tx.anisotropy = maxAniso;
              tx.needsUpdate = true;
            }
          }
        }
      });
    }

    this.activeOpt?.setQuality(level, this.camera.position);
    this.waterCtrl?.setQuality(p);
    this._shadowAnchor.set(Infinity, Infinity, Infinity);
    this.renderer.shadowMap.needsUpdate = true;
  }

  toggleFlyMode(forceState) {
    this.flyMode = typeof forceState === 'boolean' ? forceState : !this.flyMode;
    this.velY = 0;
    this.modePill.textContent = this.flyMode ? '飞行模式' : '步行模式';
    this.modePill.classList.toggle('fly', this.flyMode);
  }

  _bindEvents() {
    window.addEventListener('resize', () => {
      const w = window.innerWidth;
      const h = window.innerHeight;
      this.camera.aspect = w / h;
      this.camera.updateProjectionMatrix();
      this.drs.setDpr(window.devicePixelRatio || 1);
      this.renderer.setSize(w, h);
      this.phoneVM.resize(w / h, 68);
    });

    // Pointer lock & click-drag fallback (keep cursor free in camera mode so shutter/orient stay clickable)
    this.canvas.addEventListener('click', () => {
      if (this.phoneVM.isOpenOrOpening() || this.cameraMode) return;
      if (this.canvas.requestPointerLock) {
        try {
          this.canvas.requestPointerLock();
        } catch {
          // ignore
        }
      }
    });

    document.addEventListener('pointerlockchange', () => {
      this.pointerLocked = document.pointerLockElement === this.canvas;
      document.body.classList.toggle('pointer-locked', this.pointerLocked);
      this.crosshair.classList.toggle('hidden', !this.pointerLocked);
      this.pointerPrompt.classList.toggle('hidden-soft', this.pointerLocked || this.phoneVM.isOpenOrOpening());
    });

    window.addEventListener('mousemove', (e) => {
      if (this.phoneVM.isOpenOrOpening() && !this.cameraMode) return;
      const sens = 0.0022;
      if (this.pointerLocked) {
        this.yaw -= e.movementX * sens;
        this.pitch = THREE.MathUtils.clamp(this.pitch - e.movementY * sens, -1.48, 1.48);
      } else if (this.dragging) {
        const dx = e.clientX - this.lastMouse.x;
        const dy = e.clientY - this.lastMouse.y;
        this.lastMouse = { x: e.clientX, y: e.clientY };
        this.yaw -= dx * sens * 1.15;
        this.pitch = THREE.MathUtils.clamp(this.pitch - dy * sens * 1.15, -1.48, 1.48);
      }
    });
    this.canvas.addEventListener('mousedown', (e) => {
      if (e.button === 0 && (!this.phoneVM.isOpenOrOpening() || this.cameraMode)) {
        this.dragging = true;
        this.lastMouse = { x: e.clientX, y: e.clientY };
      }
    });
    window.addEventListener('mouseup', () => {
      this.dragging = false;
    });

    // Keyboard controls
    window.addEventListener('keydown', (e) => {
      if (e.target?.closest?.('#time-panel') && e.code === 'Space') return;
      const tag = e.target?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA') return;

      const code = e.code;
      if (code === 'KeyM') {
        e.preventDefault();
        this.togglePhone();
        return;
      }
      if (code === 'Escape' && this.cameraMode) {
        e.preventDefault();
        this.closeCamera(false);
        return;
      }
      if (code === 'Escape' && this.phoneVM.isOpenOrOpening()) {
        e.preventDefault();
        this.closePhone();
        return;
      }
      if (code === 'KeyK') {
        this.musicApp.togglePlay();
        return;
      }
      if (code === 'KeyB') {
        this.musicApp.prev();
        return;
      }
      if (code === 'KeyN') {
        this.musicApp.next();
        return;
      }
      if (code === 'KeyF') {
        this.toggleFlyMode();
        return;
      }

      if (this.phoneVM.isOpenOrOpening() && !this.cameraMode) return;

      if (code === 'Space' && !e.repeat) {
        const now = performance.now();
        if (now - this.lastSpaceTap < 320) {
          this.toggleFlyMode();
          this.lastSpaceTap = 0;
        } else {
          this.lastSpaceTap = now;
          if (!this.flyMode && this.isGrounded) {
            this.velY = JUMP_VELOCITY;
            this.isGrounded = false;
          }
        }
      }
      this.keys.add(code);
    });

    window.addEventListener('keyup', (e) => {
      this.keys.delete(e.code);
    });

    // HUD buttons
    this.campusClock.toggle.onclick = () => this.applySeason('sunny');
    document.querySelectorAll('[data-season]').forEach((btn) => {
      btn.addEventListener('click', () => this.applySeason(btn.dataset.season, true));
    });
    document.querySelectorAll('[data-quality]').forEach((btn) => {
      btn.addEventListener('click', () => this.setQuality(btn.dataset.quality, true));
    });
    document.getElementById('btn-raise-phone').addEventListener('click', () => this.togglePhone());
    document.getElementById('mini-phone').addEventListener('click', () => this.togglePhone());
    document.getElementById('mini-open-trigger').addEventListener('click', () => this.togglePhone());
    document.getElementById('cam-back-btn').addEventListener('click', () => this.closeCamera(true));
    document.getElementById('cam-exit-btn').addEventListener('click', () => this.closeCamera(false));
    document.getElementById('cam-shutter-btn').addEventListener('click', () => this.capturePhoto());
    document.querySelectorAll('.cam-orient-btn').forEach((btn) => {
      btn.addEventListener('click', () => this.setCameraOrient(btn.dataset.orient));
    });
    document.getElementById('status-retry-btn').addEventListener('click', () => this._bootstrapScene());
    document.getElementById('status-close-btn').addEventListener('click', () => this.statusBanner.classList.add('hidden'));
  }

  _sampleGroundY(x, fromY, z) {
    if (!this.groundColliders.length) return 0;
    this._rayOrigin.set(x, fromY, z);
    this.downRay.set(this._rayOrigin, this._downDir);
    if (this.groundGrid) {
      return this.groundGrid.sampleGroundY(this.downRay, x, fromY, z);
    }
    const hits = this.downRay.intersectObjects(this.groundColliders, false);
    if (!hits.length) return null;
    for (const h of hits) {
      if (h.point.y <= fromY - 0.1) return h.point.y;
    }
    return hits[0].point.y;
  }

  _canMoveHoriz(fromPos, dirNorm, dist) {
    if (!this.colliders.length || this.flyMode) return true;
    const maxDist = dist + WALL_CLEARANCE;
    this.wallRay.far = maxDist;
    for (const h of [0.68, 1.32]) {
      this._rayOrigin.set(fromPos.x, fromPos.y + h, fromPos.z);
      this.wallRay.set(this._rayOrigin, dirNorm);
      if (this.colliderGrid) {
        if (this.colliderGrid.hasHitWithin(this.wallRay, fromPos.x, fromPos.z, maxDist)) return false;
      } else {
        const hits = this.wallRay.intersectObjects(this.colliders, false);
        if (hits.length > 0 && hits[0].distance < maxDist) return false;
      }
    }
    return true;
  }

  _updateMovement(dt) {
    if (this.phoneVM.isOpenOrOpening() && !this.cameraMode) return;

    // Smooth camera look when running live frames; snap immediately when dt === 0
    if (dt > 0) {
      const lookK = 1 - Math.exp(-34 * dt);
      this.smoothYaw += (this.yaw - this.smoothYaw) * lookK;
      this.smoothPitch += (this.pitch - this.smoothPitch) * lookK;
    } else {
      this.smoothYaw = this.yaw;
      this.smoothPitch = this.pitch;
    }

    const fwdInput = (this.keys.has('KeyW') || this.keys.has('ArrowUp') ? 1 : 0) -
                     (this.keys.has('KeyS') || this.keys.has('ArrowDown') ? 1 : 0);
    const sideInput = (this.keys.has('KeyD') || this.keys.has('ArrowRight') ? 1 : 0) -
                      (this.keys.has('KeyA') || this.keys.has('ArrowLeft') ? 1 : 0);
    const sprint = this.keys.has('ShiftLeft') || this.keys.has('ShiftRight');

    this._tmpFwd.set(-Math.sin(this.yaw), 0, -Math.cos(this.yaw));
    this._tmpRight.set(Math.cos(this.yaw), 0, -Math.sin(this.yaw));

    this._tmpVec.set(0, 0, 0)
      .addScaledVector(this._tmpFwd, fwdInput)
      .addScaledVector(this._tmpRight, sideInput);

    const hasInput = this._tmpVec.lengthSq() > 0.001;
    const speed = this.flyMode
      ? (sprint ? FLY_SPRINT_SPEED : FLY_SPEED)
      : (sprint ? SPRINT_SPEED : WALK_SPEED);
    let targetVx = 0, targetVz = 0;
    if (hasInput) {
      this._tmpVec.normalize();
      targetVx = this._tmpVec.x * speed;
      targetVz = this._tmpVec.z * speed;
    }

    if (dt > 0) {
      const rate = hasInput ? 26 : 16;
      const moveK = 1 - Math.exp(-rate * dt);
      this.velX += (targetVx - this.velX) * moveK;
      this.velZ += (targetVz - this.velZ) * moveK;
      if (!hasInput && this.velX * this.velX + this.velZ * this.velZ < 0.0025) {
        this.velX = 0;
        this.velZ = 0;
      }
    }

    const moving = Math.hypot(this.velX, this.velZ) > 0.05;
    this._isMoving = moving || Math.abs(this.yaw - this.smoothYaw) > 0.002 || Math.abs(this.pitch - this.smoothPitch) > 0.002;
    if (moving && dt > 0) {
      // Axis-separated sliding so player glides along walls & straight through doorways!
      const dxStep = this.velX * dt;
      const dxAmt = Math.abs(dxStep);
      if (dxAmt > 0.0001) {
        this._dxDir.set(Math.sign(dxStep), 0, 0);
        if (this._canMoveHoriz(this.playerPos, this._dxDir, dxAmt)) {
          this.playerPos.x += dxStep;
        } else {
          this.velX = 0;
        }
      }
      const dzStep = this.velZ * dt;
      const dzAmt = Math.abs(dzStep);
      if (dzAmt > 0.0001) {
        this._dzDir.set(0, 0, Math.sign(dzStep));
        if (this._canMoveHoriz(this.playerPos, this._dzDir, dzAmt)) {
          this.playerPos.z += dzStep;
        } else {
          this.velZ = 0;
        }
      }
    }

    if (this.flyMode) {
      const up = (this.keys.has('Space') ? 1 : 0) - (this.keys.has('KeyC') || this.keys.has('ControlLeft') ? 1 : 0);
      const targetVy = up * (sprint ? 16 : 9);
      const flyK = dt > 0 ? 1 - Math.exp(-16 * dt) : 1;
      this.flyVelY += (targetVy - this.flyVelY) * flyK;
      this.playerPos.y = Math.max(-2, this.playerPos.y + this.flyVelY * dt);
      this.isGrounded = false;
    } else if (moving || !this.isGrounded || Math.abs(this.velY) > 0.001) {
      this.velY += GRAVITY * dt;
      this.playerPos.y += this.velY * dt;

      const groundY = this._sampleGroundY(this.playerPos.x, this.playerPos.y + STEP_UP_MAX + 0.35, this.playerPos.z);
      if (groundY !== null) {
        if (this.playerPos.y <= groundY && this.velY <= 0) {
          this.playerPos.y = groundY;
          this.velY = 0;
          this.isGrounded = true;
        } else if (this.isGrounded && groundY > this.playerPos.y && groundY - this.playerPos.y <= STEP_UP_MAX) {
          this.playerPos.y = groundY;
        } else if (this.playerPos.y > groundY + 0.14) {
          this.isGrounded = false;
        }
      } else if (this.playerPos.y < 0) {
        this.playerPos.y = 0;
        this.velY = 0;
        this.isGrounded = true;
      }
    }

    // Smooth stair step-ups without delaying jumps or teleports
    if (dt > 0 && this.isGrounded && !this.flyMode) {
      const yK = 1 - Math.exp(-18 * dt);
      this.smoothY += (this.playerPos.y - this.smoothY) * yK;
      if (Math.abs(this.playerPos.y - this.smoothY) > 0.7) this.smoothY = this.playerPos.y;
    } else {
      this.smoothY = this.playerPos.y;
    }

    // Subtle natural walking head-bob
    let bobY = 0;
    if (moving && !this.flyMode && this.isGrounded) {
      const speedFrac = Math.min(1, Math.hypot(this.velX, this.velZ) / WALK_SPEED);
      this.bobPhase += dt * (sprint ? 12.5 : 8.8);
      bobY = Math.sin(this.bobPhase) * (sprint ? 0.044 : 0.024) * speedFrac;
    }

    this.camera.position.set(this.playerPos.x, this.smoothY + EYE_HEIGHT + bobY, this.playerPos.z);
    this.camera.rotation.set(this.smoothPitch, this.smoothYaw, 0, 'YXZ');
  }

  _positionSun() {
    this.skyDome.position.copy(this.camera.position);
    const sunDir = this.skyUniforms.sunDir.value;
    const moved = this._shadowAnchor.distanceToSquared(this.playerPos) > this._shadowMoveSq;
    const sunChanged = this._shadowSunDir.dot(sunDir) < 0.99999;
    if (moved || sunChanged || this.renderer.shadowMap.needsUpdate) {
      // Snap shadow anchor to 2m grid to avoid texel swimming while moving.
      this._shadowAnchor.set(
        Math.round(this.playerPos.x * 0.5) * 2,
        Math.round(this.playerPos.y * 0.5) * 2,
        Math.round(this.playerPos.z * 0.5) * 2
      );
      this._shadowSunDir.copy(sunDir);
      this.sunLight.target.position.copy(this._shadowAnchor);
      this.sunLight.target.updateMatrixWorld();
      const distance = this.currentSeason === 'winter' ? Math.hypot(...SEASON_PRESETS.winter.sunPos) * .75 : 270;
      this.sunLight.position.copy(this._shadowAnchor).addScaledVector(sunDir, distance);
      this.renderer.shadowMap.needsUpdate = true;
    }
  }

  _updateSnow(dt) {
    if (!this.snowPoints.visible) return;
    const pos = this.snowPoints.geometry.attributes.position.array;
    const cx = this.camera.position.x;
    const cy = this.camera.position.y;
    const cz = this.camera.position.z;
    const halfSpan = this.snowSpan * 0.5;
    const halfH = this.snowHeight * 0.5;
    const t = this.elapsed;

    for (let i = 0; i < this.snowSpeeds.length; i++) {
      const i3 = i * 3;
      pos[i3 + 1] -= this.snowSpeeds[i] * dt;
      pos[i3 + 0] += Math.sin(t * 0.7 + this.snowDrifts[i]) * 0.65 * dt;
      pos[i3 + 2] += Math.cos(t * 0.55 + this.snowDrifts[i]) * 0.45 * dt;

      // Wrap smoothly inside camera-centered box
      if (pos[i3 + 1] < cy - 8) pos[i3 + 1] = cy + halfH + 14;
      if (pos[i3 + 0] < cx - halfSpan) pos[i3 + 0] += this.snowSpan;
      else if (pos[i3 + 0] > cx + halfSpan) pos[i3 + 0] -= this.snowSpan;
      if (pos[i3 + 2] < cz - halfSpan) pos[i3 + 2] += this.snowSpan;
      else if (pos[i3 + 2] > cz + halfSpan) pos[i3 + 2] -= this.snowSpan;
    }
    this.snowPoints.geometry.attributes.position.needsUpdate = true;
  }

  _animate() {
    requestAnimationFrame(this._animate);
    const now = performance.now();
    if (this._lastFrameTs > 0 && this.loadedModels.normal) {
      this.drs.record(now - this._lastFrameTs, this._isMoving);
    }
    this._lastFrameTs = now;
    const dt = Math.min(this.clock.getDelta(), 0.05);
    this.elapsed += dt;
    this.windTime.value = this.elapsed;

    this.campusClock.update();
    this._updateMovement(dt);
    this.activeOpt?.updateCulling(this.camera.position);
    this._positionSun();
    this._updateSnow(dt);

    if (this.phoneVM.isVisible || this.phoneVM.state !== 'idle') {
      this.phoneVM.update(dt, this.elapsed, this.musicApp.getState());
    }

    this.renderer.clear();
    this.renderer.render(this.scene, this.camera);
    this.phoneVM.render(this.renderer);

    if (this.loadedModels.normal) {
      if (!this._fpsSince || now - this._fpsSince > 2500) {
        this._fpsSince = now;
        this._frames = 0;
      }
      this._frames++;
      if (now - this._fpsSince >= 1000) {
        this._fps = Math.round(this._frames * 1000 / (now - this._fpsSince)) + ' FPS · ';
        this._fpsSince = now;
        this._frames = 0;
      }
    }
    // Update telemetry DOM only when displayed coordinates or mode change
    const tel = `${this._gpuLabel} · ${this._fps}X: ${this.playerPos.x.toFixed(1)} · Y: ${this.playerPos.y.toFixed(1)} · Z: ${this.playerPos.z.toFixed(1)} · ${this.flyMode ? '飞行' : '步行'}`;
    if (tel !== this._lastTelemetry) {
      this._lastTelemetry = tel;
      this.telemetry.textContent = tel;
    }
  }
}

window.addEventListener('DOMContentLoaded', () => {
  window.__campusViewer = new CampusWalkthrough();
});
