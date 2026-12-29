// Real-time cinematic rendering pipeline for Xiangyang No. 4 3D Campus Walkthrough:
// - Dynamic physical Sky + Cloud + Treeline + Ground-Bounce PMREM Environment
// - Live L2 Spherical Harmonics PRT (THREE.LightProbe) multi-directional indirect bounce
// - Shared single-render View-Space Normal + Depth G-Buffer (hiding sky & alpha-cutout leaf cards)
// - Ground-Truth Ambient Occlusion (GTAOPass + Poisson denoiser)
// - Unified Screen-Space Global Illumination (SSGI) + Glossy Architectural SSR + Volumetric Sunshafts
// - Hardware-occluded Optical Lens Flare (THREE.Lensflare) + Subtle Physical Bloom + ACES OutputPass
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { Lensflare, LensflareElement } from 'three/addons/objects/Lensflare.js';

export const DEFAULT_FX = {
  prt: true,
  gtao: true,
  ssgi: true,
  ssr: true,
  sunshafts: true,
  lensFlare: true,
  bloom: true,
  prtStrength: 0.78,
  gtaoStrength: 0.54,
  gtaoRadius: 0.72,
  ssgiStrength: 0.34,
  ssrStrength: 0.82,
  sunshaftStrength: 0.40,
  bloomStrength: 0.11,
  exposureBias: 0.0,
};

// Unified Screen-Space Global Illumination + Architectural SSR + Volumetric Sunshafts shader.
// Reads the single shared G-Buffer depth & view-space normals written once per frame.
const CinematicLightShader = {
  uniforms: {
    tDiffuse: { value: null },
    tDepth: { value: null },
    tNormal: { value: null },
    uResolution: { value: new THREE.Vector2(1280, 720) },
    uProj: { value: new THREE.Matrix4() },
    uProjInv: { value: new THREE.Matrix4() },
    uCamWorld: { value: new THREE.Matrix4() },
    uNear: { value: 0.08 },
    uFar: { value: 2800.0 },
    uGiStrength: { value: 0.42 },
    uSsrStrength: { value: 0.78 },
    uSunshaftStrength: { value: 0.40 },
    uSunScreen: { value: new THREE.Vector3(0.5, 0.5, 0.0) },
    uSunFacing: { value: 0.0 },
    uSunColor: { value: new THREE.Color(0xfff1d6) },
    uSkyTint: { value: new THREE.Color(0x7cb4ea) },
    uHorizonTint: { value: new THREE.Color(0xdfeffd) },
    uSunVisible: { value: 1.0 },
    uTwilight: { value: 0.0 },
    uNight: { value: 0.0 },
    uLowPower: { value: 0.0 },
  },
  vertexShader: /* glsl */ `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `,
  fragmentShader: /* glsl */ `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D tDiffuse;
    uniform sampler2D tDepth;
    uniform sampler2D tNormal;
    uniform vec2 uResolution;
    uniform mat4 uProj;
    uniform mat4 uProjInv;
    uniform mat4 uCamWorld;
    uniform float uNear;
    uniform float uFar;
    uniform float uGiStrength;
    uniform float uSsrStrength;
    uniform float uSunshaftStrength;
    uniform vec3 uSunScreen;
    uniform float uSunFacing;
    uniform vec3 uSunColor;
    uniform vec3 uSkyTint;
    uniform vec3 uHorizonTint;
    uniform float uSunVisible;
    uniform float uTwilight;
    uniform float uNight;
    uniform float uLowPower;

    float hash12(vec2 p) {
      vec3 p3 = fract(vec3(p.xyx) * 0.1031);
      p3 += dot(p3, p3.yzx + 33.33);
      return fract((p3.x + p3.y) * p3.z);
    }

    vec3 reconstructViewPos(vec2 uv, float depth) {
      vec4 clip = vec4(uv * 2.0 - 1.0, depth * 2.0 - 1.0, 1.0);
      vec4 view = uProjInv * clip;
      return view.xyz / max(1e-5, view.w);
    }

    vec2 projectToUv(vec3 viewPos, out float ndcZ) {
      vec4 clip = uProj * vec4(viewPos, 1.0);
      vec3 ndc = clip.xyz / max(1e-5, clip.w);
      ndcZ = ndc.z * 0.5 + 0.5;
      return ndc.xy * 0.5 + 0.5;
    }

    float luma(vec3 c) {
      return dot(c, vec3(0.299, 0.587, 0.114));
    }

    void main() {
      vec4 base = texture2D(tDiffuse, vUv);
      vec3 col = base.rgb;
      float depth = texture2D(tDepth, vUv).r;
      bool isSky = depth >= 0.9994;

      if (!isSky && (uGiStrength > 0.005 || uSsrStrength > 0.005)) {
        vec3 encN = texture2D(tNormal, vUv).rgb;
        vec3 vN = normalize(encN * 2.0 - 1.0);
        vec3 vPos = reconstructViewPos(vUv, depth);
        float viewDist = length(vPos);
        vec3 wPos = (uCamWorld * vec4(vPos, 1.0)).xyz;
        vec3 wN = normalize(mat3(uCamWorld) * vN);
        vec3 V = normalize(-vPos);
        float NdotV = clamp(dot(vN, V), 0.0, 1.0);
        float jitter = hash12(gl_FragCoord.xy);

        // --- 1. Screen-Space Global Illumination (1-bounce warm/cool indirect color bleed) ---
        if (uGiStrength > 0.005 && viewDist < 185.0) {
          float distFade = 1.0 - smoothstep(95.0, 185.0, viewDist);
          vec3 giSum = vec3(0.0);
          float wSum = 0.0001;
          float angleStep = 2.3999632; // golden angle
          float baseAng = jitter * 6.283185;
          int nSamples = uLowPower > 0.5 ? 6 : 10;
          vec2 aspectFix = vec2(uResolution.y / max(1.0, uResolution.x), 1.0);

          for (int i = 0; i < 10; i++) {
            if (i >= nSamples) break;
            float fi = (float(i) + 0.5) / float(nSamples);
            float rad = mix(0.018, 0.082, fi * fi) * (1.0 - 0.35 * smoothstep(20.0, 140.0, viewDist));
            float ang = baseAng + float(i) * angleStep;
            vec2 sUv = vUv + vec2(cos(ang), sin(ang)) * rad * aspectFix;
            if (sUv.x < 0.004 || sUv.x > 0.996 || sUv.y < 0.004 || sUv.y > 0.996) continue;

            float sDepth = texture2D(tDepth, sUv).r;
            if (sDepth >= 0.9994) continue;
            vec3 sPos = reconstructViewPos(sUv, sDepth);
            vec3 diff = sPos - vPos;
            float d2 = dot(diff, diff);
            // Reject huge depth discontinuities so distant buildings/sky never bleed onto foreground piers
            if (d2 < 0.02 || d2 > 68.0) continue;
            float dLen = sqrt(d2);
            vec3 dir = diff / dLen;
            float ndotl = max(dot(vN, dir), 0.0);
            if (ndotl < 0.06) continue;

            vec3 sN = normalize(texture2D(tNormal, sUv).rgb * 2.0 - 1.0);
            float emitterFacing = max(dot(sN, -dir), 0.12);
            vec3 sCol = min(texture2D(tDiffuse, sUv).rgb, vec3(2.4));
            float w = ndotl * emitterFacing / (1.0 + d2 * 0.24);
            giSum += sCol * w;
            wSum += w;
          }

          vec3 indirect = giSum / (wSum + 0.85);
          // Soft energy-conserving boost: stronger in shaded alcoves, corridors, soffits & building reveals!
          float shadeWeight = 1.0 - smoothstep(0.32, 0.95, luma(col));
          vec3 albedoEst = clamp(col * 1.15 + vec3(0.14), vec3(0.12), vec3(0.92));
          col += indirect * albedoEst * uGiStrength * distFade * (0.48 + 0.72 * shadeWeight);
        }

        // --- 2. Screen-Space Reflections (Architectural Glass, Curtain Walls & Polished Floors) ---
        if (uSsrStrength > 0.005 && viewDist < 190.0) {
          float distFade = 1.0 - smoothstep(105.0, 190.0, viewDist);
          float cLuma = luma(col);
          float fresnel = 0.04 + 0.96 * pow(1.0 - NdotV, 4.0);

          // Identify strictly glossy architectural glazing & polished floors (ZERO mirror ghosting on painted white columns or matte navy louvers!)
          float isVertical = 1.0 - smoothstep(0.18, 0.36, abs(wN.y));
          float coolGlass = smoothstep(0.048, 0.130, col.b - col.r * 0.94) * (1.0 - smoothstep(0.32, 0.56, cLuma));
          float darkGlass = (1.0 - smoothstep(0.06, 0.16, cLuma)) * smoothstep(0.025, 0.088, col.b - col.r * 0.90);
          float glassMask = isVertical * max(coolGlass, darkGlass) * smoothstep(0.45, 1.5, wPos.y);

          // Polished corridor / atrium / piloti floors (honed terrazzo & marble)
          float isFloor = smoothstep(0.84, 0.96, wN.y);
          float indoorFloor = isFloor * (
            smoothstep(3.4, 4.0, wPos.y)
            + (1.0 - smoothstep(8.0, 26.0, length(wPos.xz - vec2(4.0, 24.0)))) * 0.75
            + (1.0 - smoothstep(8.0, 26.0, length(wPos.xz - vec2(-168.0, 12.0)))) * 0.68
          );
          float floorMask = clamp(indoorFloor, 0.0, 1.0) * (0.16 + 0.42 * fresnel);

          float reflWeight = clamp(
            glassMask * (0.38 + 0.62 * fresnel) + floorMask,
            0.0, 0.78
          ) * uSsrStrength * distFade;

          if (reflWeight > 0.025) {
            vec3 R = normalize(reflect(-V, vN));
            // Only trace forward/sideward reflections that won't immediately point behind the camera
            if (R.z < 0.45) {
              int maxSteps = uLowPower > 0.5 ? 12 : 18;
              float stepLen = mix(0.45, 2.2, smoothstep(5.0, 90.0, viewDist));
              vec3 rayPos = vPos + vN * 0.08 + R * (stepLen * (0.35 + 0.65 * jitter));
              bool hit = false;
              vec2 hitUv = vUv;
              vec3 prevPos = vPos;

              for (int s = 0; s < 18; s++) {
                if (s >= maxSteps) break;
                float rayZ;
                vec2 uv = projectToUv(rayPos, rayZ);
                if (uv.x < 0.0 || uv.x > 1.0 || uv.y < 0.0 || uv.y > 1.0 || rayPos.z > -uNear) break;

                float sceneDepth = texture2D(tDepth, uv).r;
                if (sceneDepth < 0.9994) {
                  vec3 scenePos = reconstructViewPos(uv, sceneDepth);
                  float deltaZ = scenePos.z - rayPos.z; // positive when ray passed behind surface
                  float thickness = max(0.32, stepLen * 1.45);
                  if (deltaZ > 0.0 && deltaZ < thickness) {
                    // 3-step binary refinement for razor-sharp building & tree reflections
                    vec3 lo = prevPos;
                    vec3 hi = rayPos;
                    for (int b = 0; b < 3; b++) {
                      vec3 mid = 0.5 * (lo + hi);
                      float mz;
                      vec2 muv = projectToUv(mid, mz);
                      float md = texture2D(tDepth, clamp(muv, 0.001, 0.999)).r;
                      vec3 mp = reconstructViewPos(clamp(muv, 0.001, 0.999), md);
                      if (mp.z - mid.z > 0.0) hi = mid;
                      else lo = mid;
                    }
                    float hz;
                    hitUv = projectToUv(hi, hz);
                    hit = true;
                    break;
                  }
                }
                prevPos = rayPos;
                stepLen *= 1.16;
                rayPos += R * stepLen;
              }

              if (hit) {
                vec2 edge = smoothstep(vec2(0.0), vec2(0.09), min(hitUv, 1.0 - hitUv));
                float edgeFade = edge.x * edge.y;
                vec3 reflCol = min(texture2D(tDiffuse, hitUv).rgb, vec3(2.8));
                // Preserve crisp glass/terrazzo tint while reflecting surrounding buildings & sakura trees!
                vec3 tint = mix(vec3(0.94, 0.97, 1.0), vec3(0.84, 0.91, 0.96), glassMask);
                col = mix(col, reflCol * tint, reflWeight * edgeFade * 0.72);
              }
            }
          }
        }
      }

      // --- 3. Volumetric Screen-Space Sunshafts (Crepuscular God Rays) ---
      if (uSunshaftStrength > 0.005 && uSunFacing > 0.01 && uSunVisible > 0.02) {
        vec2 sunUv = uSunScreen.xy;
        vec2 toSun = sunUv - vUv;
        float distSun = length(toSun);
        // Only cast shafts within a wide natural scattering cone around the sun
        float cone = 1.0 - smoothstep(0.18, 1.25, distSun);
        if (cone > 0.005) {
          int nSteps = uLowPower > 0.5 ? 18 : 26;
          vec2 delta = (toSun / float(nSteps)) * 0.88;
          vec2 sampleUv = vUv + delta * hash12(gl_FragCoord.xy + 19.7);
          float illum = 1.0;
          float shaft = 0.0;

          for (int i = 0; i < 26; i++) {
            if (i >= nSteps) break;
            sampleUv += delta;
            if (sampleUv.x < 0.0 || sampleUv.x > 1.0 || sampleUv.y < 0.0 || sampleUv.y > 1.0) break;
            float sDepth = texture2D(tDepth, sampleUv).r;
            // Combine hardware building depth + bright sky color luma so individual sakura leaves cast feathered rays!
            float openSky = step(0.9992, sDepth);
            if (openSky > 0.5) {
              vec3 sc = texture2D(tDiffuse, sampleUv).rgb;
              float skyBright = smoothstep(0.42, 0.92, luma(sc));
              shaft += skyBright * illum;
            }
            illum *= 0.925;
          }
          shaft /= float(nSteps);
          vec3 rayTint = mix(uSunColor, vec3(1.0, 0.76, 0.44), clamp(uTwilight * 1.25 + 0.18, 0.0, 1.0));
          float rayPower = shaft * cone * uSunFacing * uSunVisible * uSunshaftStrength * (1.0 + 0.55 * uTwilight);
          // Screen-blend gently so sunlit surfaces never blow out into milky white!
          col += rayTint * rayPower * (1.0 - clamp(luma(col) * 0.42, 0.0, 0.45));
        }
      }

      // --- 4. Subtle Contrast-Adaptive Sharpening (CAS) for razor-sharp stonework, mullions & foliage ---
      {
        vec2 px = 1.0 / max(uResolution, vec2(1.0));
        vec3 n0 = texture2D(tDiffuse, vUv + vec2( px.x,  0.0)).rgb;
        vec3 n1 = texture2D(tDiffuse, vUv + vec2(-px.x,  0.0)).rgb;
        vec3 n2 = texture2D(tDiffuse, vUv + vec2( 0.0,  px.y)).rgb;
        vec3 n3 = texture2D(tDiffuse, vUv + vec2( 0.0, -px.y)).rgb;
        vec3 avgN = 0.25 * (n0 + n1 + n2 + n3);
        vec3 detail = base.rgb - avgN;
        float localContrast = clamp(length(detail) * 4.0, 0.0, 1.0);
        // Clamp micro-sharpening to avoid ringing on high-contrast sky/wire edges
        vec3 sharpDelta = clamp(detail * mix(0.26, 0.10, localContrast), vec3(-0.075), vec3(0.075));
        col = max(col + sharpDelta, vec3(0.0));
      }

      gl_FragColor = vec4(col, base.a);
    }
  `,
};

function makeFlareTexture(size, drawFn) {
  const c = document.createElement('canvas');
  c.width = size;
  c.height = size;
  const ctx = c.getContext('2d');
  drawFn(ctx, size);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

export class CinematicPipeline {
  constructor(renderer, scene, camera, skyUniforms, { lowPower = false, quality = 'high', skyDome = null } = {}) {
    this.renderer = renderer;
    this.scene = scene;
    this.camera = camera;
    this.skyUniforms = skyUniforms;
    this.lowPower = lowPower;
    this.quality = quality;
    this.skyDome = skyDome;
    this.fx = { ...DEFAULT_FX };
    this._extraHidden = [];
    this._lastSunDir = new THREE.Vector3(0, -1, 0);
    this._lastSeason = '';
    this._envRT = null;
    this._night = 0;

    // 1. Dynamic Physical Sky + Cloud + Treeline + Ground-Bounce PMREM Scene
    this._pmrem = new THREE.PMREMGenerator(renderer);
    this._pmrem.compileEquirectangularShader?.();
    this._envScene = new THREE.Scene();
    this._envMat = new THREE.ShaderMaterial({
      side: THREE.BackSide,
      depthWrite: false,
      uniforms: {
        topColor: skyUniforms.topColor,
        midColor: skyUniforms.midColor,
        bottomColor: skyUniforms.bottomColor,
        sunDir: skyUniforms.sunDir,
        sunColor: skyUniforms.sunColor,
        daylight: skyUniforms.daylight,
        twilight: skyUniforms.twilight,
        grain: skyUniforms.grain,
        drift: skyUniforms.drift,
        groundColor: { value: new THREE.Color(0x525747) },
        plazaColor: { value: new THREE.Color(0x9a9589) },
      },
      vertexShader: `
        varying vec3 vDir;
        void main() {
          vDir = normalize(position);
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        uniform vec3 topColor, midColor, bottomColor, sunDir, sunColor, groundColor, plazaColor;
        uniform float daylight, twilight, drift;
        uniform sampler2D grain;
        varying vec3 vDir;
        void main() {
          vec3 d = normalize(vDir);
          float h = d.y;
          vec3 sky = mix(bottomColor, midColor, smoothstep(-0.02, 0.24, h));
          sky = mix(sky, topColor, smoothstep(0.18, 0.85, h));
          float sunAmt = max(dot(d, normalize(sunDir)), 0.0);
          float dl = max(0.0, daylight);
          // Crisp cumulus clouds for realistic glass reflections!
          if (h > 0.01) {
            vec2 uv = d.xz / max(0.08, h + 0.08) * vec2(0.015, 0.017) + vec2(drift, 0.23);
            float v = 0.0;
            for (int i = 0; i < 4; i++) {
              v += (texture2D(grain, uv).r - 0.5) * exp2(-0.68 * float(i));
              uv = mat2(1.72, 1.12, -1.12, 1.72) * uv;
            }
            float cl = smoothstep(0.03, 0.34, v) * smoothstep(0.02, 0.18, h);
            vec3 clCol = mix(vec3(0.96, 0.98, 1.0), vec3(1.0, 0.68, 0.44), twilight);
            sky = mix(sky, clCol, cl * (0.76 * dl + 0.24 * twilight));
          }
          sky += sunColor * dl * (pow(sunAmt, 240.0) * 2.4 + pow(sunAmt, 24.0) * 0.32);
          sky = mix(sky, vec3(1.0, 0.36, 0.14), pow(sunAmt, 4.5) * twilight * 0.55);

          // Realistic campus treeline silhouette & warm ground bounce on lower hemisphere!
          float treeRim = smoothstep(-0.03, 0.02, h) * (1.0 - smoothstep(0.03, 0.09, h));
          vec3 campusTrees = vec3(0.14, 0.24, 0.12) * (0.28 + 0.72 * dl);
          vec3 gnd = mix(plazaColor, groundColor, smoothstep(-0.04, -0.55, h)) * (0.22 + 0.78 * dl);
          vec3 col = h >= 0.0 ? mix(sky, campusTrees, treeRim * 0.45) : mix(bottomColor * 0.55, gnd, smoothstep(0.0, -0.14, h));
          gl_FragColor = vec4(col, 1.0);
        }
      `,
    });
    this._envScene.add(new THREE.Mesh(new THREE.SphereGeometry(24, 24, 16), this._envMat));

    // 2. Live Analytical L2 Spherical Harmonics PRT LightProbe
    this.lightProbe = new THREE.LightProbe();
    this.lightProbe.intensity = this.fx.prtStrength;
    this.scene.add(this.lightProbe);

    // 3. Hardware-Occluded Optical Lens Flare mounted to sun direction
    this._setupLensflare();

    // 4. Shared External G-Buffer & Multi-Pass EffectComposer (allocated ONLY on discrete GPUs;
    // Intel UHD / iGPU runs single-pass hardware-MSAA forward rendering with zero-cost PMREM + PRT + Lensflare at 45-60 FPS!)
    this._tmpSunWorld = new THREE.Vector3();
    this._tmpCamFwd = new THREE.Vector3();
    this._tmpSunNdc = new THREE.Vector3();

    if (!this.lowPower) {
      const size = new THREE.Vector2();
      renderer.getSize(size);
      const pr = renderer.getPixelRatio();
      const w = Math.max(2, Math.round(size.x * pr));
      const h = Math.max(2, Math.round(size.y * pr));

      this._gbufScale = this._computeGbufScale();
      const gw = Math.max(256, Math.round(w * this._gbufScale));
      const gh = Math.max(144, Math.round(h * this._gbufScale));

      const depthTex = new THREE.DepthTexture(gw, gh);
      depthTex.format = THREE.DepthStencilFormat;
      depthTex.type = THREE.UnsignedInt248Type;
      this.gBufferRT = new THREE.WebGLRenderTarget(gw, gh, {
        minFilter: THREE.NearestFilter,
        magFilter: THREE.NearestFilter,
        type: THREE.HalfFloatType,
        depthTexture: depthTex,
      });
      this._normalMat = new THREE.MeshNormalMaterial({ blending: THREE.NoBlending });
      this._visCache = [];
      this._origClearColor = new THREE.Color();

      const maxSamples = renderer.capabilities.isWebGL2 ? Math.min(4, renderer.capabilities.maxSamples || 0) : 0;
      const composerRT = new THREE.WebGLRenderTarget(w, h, {
        type: THREE.HalfFloatType,
        samples: maxSamples,
      });
      this.composer = new EffectComposer(renderer, composerRT);
      this.composer.setPixelRatio(pr);
      this.composer.setSize(size.x, size.y);

      this.renderPass = new RenderPass(scene, camera);
      this.composer.addPass(this.renderPass);

      this.gtaoPass = new GTAOPass(scene, camera, gw, gh, {
        depthTexture: this.gBufferRT.depthTexture,
        normalTexture: this.gBufferRT.texture,
      }, {
        radius: this.fx.gtaoRadius,
        distanceExponent: 1.75,
        thickness: 1.30,
        distanceFallOff: 0.90,
        scale: 1.0,
        samples: 12,
      }, {
        lumaPhi: 10.0,
        depthPhi: 2.2,
        normalPhi: 3.2,
        radius: 6,
        rings: 2,
        samples: 12,
      });
      this.gtaoPass.output = GTAOPass.OUTPUT.Default;
      this.gtaoPass.blendIntensity = this.fx.gtaoStrength;
      this.gtaoPass.setSize = (cw, ch) => {
        const tw = Math.max(256, Math.round(cw * this._gbufScale));
        const th = Math.max(144, Math.round(ch * this._gbufScale));
        GTAOPass.prototype.setSize.call(this.gtaoPass, tw, th);
      };
      this.composer.addPass(this.gtaoPass);

      this.lightPass = new ShaderPass(CinematicLightShader);
      this.lightPass.uniforms.tDepth.value = this.gBufferRT.depthTexture;
      this.lightPass.uniforms.tNormal.value = this.gBufferRT.texture;
      this.lightPass.uniforms.uResolution.value.set(w, h);
      this.lightPass.uniforms.uLowPower.value = 0.0;
      this.composer.addPass(this.lightPass);

      this.bloomPass = new UnrealBloomPass(new THREE.Vector2(Math.round(w * 0.5), Math.round(h * 0.5)), this.fx.bloomStrength, 0.30, 0.98);
      this.composer.addPass(this.bloomPass);

      this.outputPass = new OutputPass();
      this.composer.addPass(this.outputPass);
    }

    this.setQuality(quality);
  }

  _computeGbufScale() {
    if (this.quality === 'low') return 0.45;
    if (this.lowPower) return this.quality === 'high' ? 0.52 : 0.45;
    return this.quality === 'high' ? 0.80 : 0.62;
  }

  _setupLensflare() {
    // 1. Soft sunlit starburst core texture
    const starTex = makeFlareTexture(256, (ctx, s) => {
      const c = s / 2;
      const g = ctx.createRadialGradient(c, c, 0, c, c, c);
      g.addColorStop(0.0, 'rgba(255, 252, 238, 0.95)');
      g.addColorStop(0.12, 'rgba(255, 232, 185, 0.58)');
      g.addColorStop(0.38, 'rgba(255, 200, 130, 0.14)');
      g.addColorStop(1.0, 'rgba(255, 180, 100, 0.0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, s, s);
      // Subtle 6-blade optical diffraction rays
      ctx.save();
      ctx.translate(c, c);
      for (let i = 0; i < 6; i++) {
        ctx.rotate(Math.PI / 6);
        const lg = ctx.createLinearGradient(-c * 0.85, 0, c * 0.85, 0);
        lg.addColorStop(0.0, 'rgba(255,240,210,0)');
        lg.addColorStop(0.5, 'rgba(255,244,220,0.22)');
        lg.addColorStop(1.0, 'rgba(255,240,210,0)');
        ctx.fillStyle = lg;
        ctx.fillRect(-c * 0.85, -1.5, c * 1.7, 3);
      }
      ctx.restore();
    });

    // 2. Delicate soft circular rainbow halo ring
    const ringTex = makeFlareTexture(128, (ctx, s) => {
      const c = s / 2;
      const g = ctx.createRadialGradient(c, c, c * 0.56, c, c, c);
      g.addColorStop(0.0, 'rgba(255, 220, 175, 0.0)');
      g.addColorStop(0.55, 'rgba(255, 215, 170, 0.14)');
      g.addColorStop(0.75, 'rgba(175, 215, 255, 0.12)');
      g.addColorStop(1.0, 'rgba(160, 200, 255, 0.0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, s, s);
    });

    // 3. Soft hexagonal lens aperture ghost
    const hexTex = makeFlareTexture(128, (ctx, s) => {
      const c = s / 2;
      const r = c * 0.82;
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const a = (i * Math.PI) / 3 + Math.PI / 6;
        const x = c + Math.cos(a) * r;
        const y = c + Math.sin(a) * r;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.closePath();
      const g = ctx.createRadialGradient(c, c, 0, c, c, r);
      g.addColorStop(0.0, 'rgba(255, 232, 196, 0.24)');
      g.addColorStop(0.75, 'rgba(255, 216, 172, 0.14)');
      g.addColorStop(1.0, 'rgba(255, 200, 150, 0.0)');
      ctx.fillStyle = g;
      ctx.fill();
    });

    this.lensflare = new Lensflare();
    this.lensflare.addElement(new LensflareElement(starTex, 260, 0.0, new THREE.Color(0xfff4df)));
    this.lensflare.addElement(new LensflareElement(ringTex, 150, 0.26, new THREE.Color(0xffe1b8)));
    this.lensflare.addElement(new LensflareElement(hexTex, 58, 0.48, new THREE.Color(0xffd2a8)));
    this.lensflare.addElement(new LensflareElement(hexTex, 38, 0.72, new THREE.Color(0xcde2ff)));
    this.lensflare.addElement(new LensflareElement(ringTex, 86, 0.94, new THREE.Color(0xffdab2)));
    this.lensflare.frustumCulled = false;

    this._flareAnchor = new THREE.Object3D();
    this._flareAnchor.add(this.lensflare);
    this.scene.add(this._flareAnchor);
  }

  registerGBufferHidden(obj) {
    if (obj && !this._extraHidden.includes(obj)) this._extraHidden.push(obj);
  }

  setQuality(level) {
    this.quality = level;
    // One-step baked lighting calibration:
    // - Intel UHD / lowPower: ALWAYS single-pass hardware-MSAA forward + Dynamic PMREM + L2 PRT + Optical Lensflare (45-60 FPS!)
    // - Discrete GPU: '流畅' forward, '标准' GTAO+Sunshafts+Bloom, '高画质' full GTAO+SSGI+SSR+Sunshafts+Bloom!
    if (this.lowPower || level === 'low') {
      this.fx.gtao = false;
      this.fx.ssgi = false;
      this.fx.ssr = false;
      this.fx.sunshafts = false;
      this.fx.bloom = false;
      this.fx.prt = true;
      this.fx.lensFlare = true;
    } else if (level === 'medium') {
      this.fx.prt = true;
      this.fx.gtao = true;
      this.fx.ssgi = false;
      this.fx.ssr = false;
      this.fx.sunshafts = true;
      this.fx.lensFlare = true;
      this.fx.bloom = true;
      this.fx.gtaoStrength = 0.48;
      this.fx.sunshaftStrength = 0.34;
      this.fx.bloomStrength = 0.09;
    } else {
      this.fx.prt = true;
      this.fx.gtao = true;
      this.fx.ssgi = true;
      this.fx.ssr = true;
      this.fx.sunshafts = true;
      this.fx.lensFlare = true;
      this.fx.bloom = true;
      this.fx.gtaoStrength = 0.54;
      this.fx.ssgiStrength = 0.34;
      this.fx.ssrStrength = 0.84;
      this.fx.sunshaftStrength = 0.42;
      this.fx.bloomStrength = 0.11;
    }
    if (this.composer) {
      this._gbufScale = this._computeGbufScale();
      const samples = level === 'high' ? 12 : 8;
      this.gtaoPass.updateGtaoMaterial({ samples, radius: this.fx.gtaoRadius });
      this.gtaoPass.updatePdMaterial({ samples });
      this.resize();
    }
    this.syncParams();
  }

  setParam(key, value) {
    if (!(key in this.fx)) return;
    this.fx[key] = value;
    if (key === 'gtaoRadius' && this.gtaoPass) {
      this.gtaoPass.updateGtaoMaterial({ radius: value });
    }
    this.syncParams();
  }

  resetParams() {
    Object.assign(this.fx, DEFAULT_FX);
    this.setQuality(this.quality);
  }

  isComposerActive() {
    return !!this.composer && !!(this.fx.gtao || this.fx.ssgi || this.fx.ssr || this.fx.sunshafts || this.fx.bloom);
  }

  syncParams() {
    this.lightProbe.intensity = this.fx.prt ? this.fx.prtStrength : 0.0;
    if (this.composer) {
      this.gtaoPass.enabled = !!this.fx.gtao;
      this.gtaoPass.blendIntensity = this.fx.gtaoStrength;
      const anyLightFx = !!(this.fx.ssgi || this.fx.ssr || this.fx.sunshafts);
      this.lightPass.enabled = anyLightFx;
      this.lightPass.uniforms.uGiStrength.value = this.fx.ssgi ? this.fx.ssgiStrength : 0.0;
      this.lightPass.uniforms.uSsrStrength.value = this.fx.ssr ? this.fx.ssrStrength : 0.0;
      this.lightPass.uniforms.uSunshaftStrength.value = this.fx.sunshafts ? this.fx.sunshaftStrength : 0.0;
      this.bloomPass.enabled = !!this.fx.bloom;
      const nightBoost = 1.0 + this._night * 2.45;
      this.bloomPass.strength = this.fx.bloomStrength * nightBoost;
      this.bloomPass.threshold = THREE.MathUtils.lerp(0.98, 0.66, this._night);
    }
    this.lensflare.visible = !!this.fx.lensFlare && (this.skyUniforms.daylight.value > 0.04 || this.skyUniforms.daylight.value < -0.5);
  }

  resize(width, height) {
    if (!this.composer) return;
    const size = new THREE.Vector2();
    if (width && height) size.set(width, height);
    else this.renderer.getSize(size);
    const pr = this.renderer.getPixelRatio();
    const w = Math.max(2, Math.round(size.x * pr));
    const h = Math.max(2, Math.round(size.y * pr));
    const gw = Math.max(256, Math.round(w * this._gbufScale));
    const gh = Math.max(144, Math.round(h * this._gbufScale));

    this.gBufferRT.setSize(gw, gh);
    this.composer.setPixelRatio(pr);
    this.composer.setSize(size.x, size.y);
    this.lightPass.uniforms.uResolution.value.set(w, h);
    this.bloomPass.setSize(Math.max(128, Math.round(w * 0.5)), Math.max(72, Math.round(h * 0.5)));
  }

  // Update dynamic Sky+Cloud+Ground PMREM cubemap (throttled) AND analytical L2 SH PRT probe every sun change!
  updateLighting(season = 'sunny', night = 0, forceEnv = false) {
    this._night = night;
    const sky = this.skyUniforms;
    const sunDir = sky.sunDir.value;
    const dl = sky.daylight.value < 0 ? 0.72 : Math.max(0, sky.daylight.value);
    const tw = sky.twilight.value;

    // 1. Analytical L2 Spherical Harmonics PRT LightProbe (0.01ms CPU — real directional sky + warm campus ground bounce!)
    const sh = this.lightProbe.sh.coefficients;
    const top = sky.topColor.value;
    const mid = sky.midColor.value;
    const bot = sky.bottomColor.value;
    const sun = sky.sunColor.value;
    // Clean neutral stone-grey lower hemisphere bounce (keeps indoor ceilings & soffits crisp off-white with zero olive cast!)
    const gndR = THREE.MathUtils.lerp(0.05, season === 'winter' ? 0.42 : 0.26, dl);
    const gndG = THREE.MathUtils.lerp(0.06, season === 'winter' ? 0.45 : 0.26, dl);
    const gndB = THREE.MathUtils.lerp(0.10, season === 'winter' ? 0.50 : 0.25, dl);

    // L0 (omnidirectional average irradiance)
    const skyWeight = 0.24 + 0.32 * dl + 0.14 * tw;
    sh[0].set(
      (top.r * 0.25 + mid.r * 0.45 + bot.r * 0.30) * skyWeight + gndR * 0.45,
      (top.g * 0.25 + mid.g * 0.45 + bot.g * 0.30) * skyWeight + gndG * 0.45,
      (top.b * 0.25 + mid.b * 0.45 + bot.b * 0.30) * skyWeight + gndB * 0.45
    );
    // L1 directional bands (Y = sky-to-ground gradient, X/Z = sun sky-scattering lobe!)
    const sunLobe = (0.16 * dl + 0.10 * tw);
    sh[1].set(
      (top.r * 0.55 + mid.r * 0.45) * skyWeight - gndR * 0.65 + sun.r * sunDir.y * sunLobe,
      (top.g * 0.55 + mid.g * 0.45) * skyWeight - gndG * 0.65 + sun.g * sunDir.y * sunLobe,
      (top.b * 0.55 + mid.b * 0.45) * skyWeight - gndB * 0.65 + sun.b * sunDir.y * sunLobe
    );
    sh[2].set(sun.r * sunDir.z * sunLobe, sun.g * sunDir.z * sunLobe, sun.b * sunDir.z * sunLobe);
    sh[3].set(sun.r * sunDir.x * sunLobe, sun.g * sunDir.x * sunLobe, sun.b * sunDir.x * sunLobe);
    // L2 subtle horizon ring & zenith contrast
    sh[4].set(0, 0, 0);
    sh[5].set(0, 0, 0);
    sh[6].set(
      (top.r - bot.r) * 0.08 * dl,
      (top.g - bot.g) * 0.08 * dl,
      (top.b - bot.b) * 0.08 * dl
    );
    sh[7].set(0, 0, 0);
    sh[8].set(0, 0, 0);

    // 2. Regenerate Dynamic Sky + Cloud + Treeline + Ground-Bounce PMREM when sun shifts > 6 deg or season changes
    const dotChange = this._lastSunDir.dot(sunDir);
    if (forceEnv || season !== this._lastSeason || dotChange < 0.9945) {
      this._lastSunDir.copy(sunDir);
      this._lastSeason = season;
      this._envMat.uniforms.plazaColor.value.setHex(season === 'winter' ? 0xd2dce8 : 0x989691);
      this._envMat.uniforms.groundColor.value.setHex(season === 'winter' ? 0xb8c6d8 : 0x6f726b);
      try {
        const nextRT = this._pmrem.fromScene(this._envScene, 0.032);
        this.scene.environment = nextRT.texture;
        this._envRT?.dispose();
        this._envRT = nextRT;
      } catch {
        // non-fatal on software WebGL
      }
    }

    this.syncParams();
  }

  _renderSharedGBuffer() {
    const cache = this._visCache;
    cache.length = 0;

    // Hide skyDome, particle clouds, lens flare, alpha-cutout leaf sprites & transparent water/glass
    // so GTAO / SSGI / SSR / Sunshafts stay 100% artifact-free AND ultra-fast!
    if (this.skyDome?.visible) { this.skyDome.visible = false; cache.push(this.skyDome); }
    if (this._flareAnchor?.visible) { this._flareAnchor.visible = false; cache.push(this._flareAnchor); }
    for (let i = 0; i < this._extraHidden.length; i++) {
      const o = this._extraHidden[i];
      if (o?.visible) { o.visible = false; cache.push(o); }
    }
    this.scene.traverse((obj) => {
      if (!obj.visible) return;
      if (obj.isPoints || obj.isLine || obj.isLine2 || obj.isLensflare) {
        obj.visible = false;
        cache.push(obj);
        return;
      }
      if (obj.isMesh && obj.material && !Array.isArray(obj.material)) {
        const m = obj.material;
        const mn = m.name || '';
        if (mn.startsWith('spray_') || mn === 'water_lake' || mn === 'water_river' || mn === 'water_han'
            || (m.transparent && m.opacity < 0.72)) {
          obj.visible = false;
          cache.push(obj);
        }
      }
    });

    this.renderer.getClearColor(this._origClearColor);
    const origAlpha = this.renderer.getClearAlpha();
    const origAuto = this.renderer.autoClear;
    const origTarget = this.renderer.getRenderTarget();

    this.renderer.setRenderTarget(this.gBufferRT);
    this.renderer.autoClear = false;
    this.renderer.setClearColor(0x7777ff, 1.0);
    this.renderer.clear(true, true, true);

    const prevOverride = this.scene.overrideMaterial;
    this.scene.overrideMaterial = this._normalMat;
    try {
      this.renderer.render(this.scene, this.camera);
    } finally {
      this.scene.overrideMaterial = prevOverride;
      this.renderer.setRenderTarget(origTarget);
      this.renderer.setClearColor(this._origClearColor, origAlpha);
      this.renderer.autoClear = origAuto;
      for (let i = 0; i < cache.length; i++) cache[i].visible = true;
      cache.length = 0;
    }
  }

  _updateSunAndFlare() {
    const sky = this.skyUniforms;
    const sunDir = sky.sunDir.value;
    const sunVis = sky.daylight.value < 0 ? 0.55 : Math.max(0.0, sky.daylight.value);

    // Position optical lensflare along true sun direction in sky!
    this._tmpSunWorld.copy(this.camera.position).addScaledVector(sunDir, 1400);
    this._flareAnchor.position.copy(this._tmpSunWorld);
    this.lensflare.visible = !!this.fx.lensFlare && sunVis > 0.05 && sunDir.y > 0.01;

    // Project sun direction to screen UV for Volumetric Sunshafts (only when composer exists!)
    if (!this.lightPass) return;
    this.camera.getWorldDirection(this._tmpCamFwd);
    const sunDot = this._tmpCamFwd.dot(sunDir);
    this._tmpSunNdc.copy(this._tmpSunWorld).project(this.camera);

    const u = this.lightPass.uniforms;
    u.uProj.value.copy(this.camera.projectionMatrix);
    u.uProjInv.value.copy(this.camera.projectionMatrixInverse);
    u.uCamWorld.value.copy(this.camera.matrixWorld);
    u.uNear.value = this.camera.near;
    u.uFar.value = this.camera.far;
    u.uSunScreen.value.set(this._tmpSunNdc.x * 0.5 + 0.5, this._tmpSunNdc.y * 0.5 + 0.5, sunDot > 0 ? 1.0 : 0.0);
    u.uSunFacing.value = THREE.MathUtils.smoothstep(sunDot, 0.12, 0.72);
    u.uSunColor.value.copy(sky.sunColor.value);
    u.uSkyTint.value.copy(sky.midColor.value);
    u.uHorizonTint.value.copy(sky.bottomColor.value);
    u.uSunVisible.value = sunVis;
    u.uTwilight.value = sky.twilight.value;
    u.uNight.value = this._night;
  }

  render() {
    this._updateSunAndFlare();

    if (!this.isComposerActive()) {
      this.renderer.setRenderTarget(null);
      this.renderer.clear();
      this.renderer.render(this.scene, this.camera);
      return;
    }

    const needGBuffer = !!(this.fx.gtao || this.fx.ssgi || this.fx.ssr || this.fx.sunshafts);
    if (needGBuffer) {
      this._renderSharedGBuffer();
    }

    // Keep GTAO camera uniforms fresh when active
    if (this.gtaoPass.enabled) {
      this.gtaoPass.gtaoMaterial.uniforms.cameraProjectionMatrix.value.copy(this.camera.projectionMatrix);
      this.gtaoPass.gtaoMaterial.uniforms.cameraProjectionMatrixInverse.value.copy(this.camera.projectionMatrixInverse);
      this.gtaoPass.gtaoMaterial.uniforms.cameraWorldMatrix.value.copy(this.camera.matrixWorld);
    }

    this.composer.render();
  }
}
