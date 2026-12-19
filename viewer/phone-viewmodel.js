import * as THREE from 'three';

/**
 * Helper to create a rounded rectangle THREE.Shape centered at (0, 0).
 */
function roundedRectShape(width, height, radius) {
  const hw = width * 0.5;
  const hh = height * 0.5;
  const r = Math.min(radius, hw, hh);
  const s = new THREE.Shape();
  s.moveTo(-hw + r, -hh);
  s.lineTo(hw - r, -hh);
  s.quadraticCurveTo(hw, -hh, hw, -hh + r);
  s.lineTo(hw, hh - r);
  s.quadraticCurveTo(hw, hh, hw - r, hh);
  s.lineTo(-hw + r, hh);
  s.quadraticCurveTo(-hw, hh, -hw, hh - r);
  s.lineTo(-hw, -hh + r);
  s.quadraticCurveTo(-hw, -hh, -hw + r, -hh);
  return s;
}

function drawRoundedRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

function fmtTime(sec) {
  if (!Number.isFinite(sec) || sec < 0) return '0:00';
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${String(s).padStart(2, '0')}`;
}

function easeOutCubic(t) {
  return 1 - Math.pow(1 - t, 3);
}

function easeInOutCubic(t) {
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}

/**
 * Isolated 1st-person sculpted 3D hand + brushed-titanium smartphone viewmodel.
 * Rendered in a dedicated depth-cleared overlay scene so it never clips walls.
 */
export class PhoneViewmodel {
  constructor(aspect, fov = 68, callbacks = {}) {
    this.callbacks = callbacks;
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(Math.min(fov, 60), aspect, 0.04, 10);

    // Dedicated clean studio/rim lighting so hand & screen stay legible in dark interiors
    const hemi = new THREE.HemisphereLight(0xeef4ff, 0x3b332e, 1.35);
    this.scene.add(hemi);

    const key = new THREE.DirectionalLight(0xfff1dc, 1.9);
    key.position.set(1.2, 2.0, 2.2);
    this.scene.add(key);

    const rim = new THREE.DirectionalLight(0x9bc4ff, 1.15);
    rim.position.set(-1.6, 0.8, -1.0);
    this.scene.add(rim);

    // Subtle screen bounce light onto thumb/palm
    this.screenLight = new THREE.PointLight(0x6b9cff, 0.38, 0.45);
    this.screenLight.position.set(0.0, 0.01, 0.09);

    // Root rig
    this.rig = new THREE.Group();
    this.scene.add(this.rig);

    // Build live OLED CanvasTexture
    this.screenCanvas = document.createElement('canvas');
    this.screenCanvas.width = 512;
    this.screenCanvas.height = 1060;
    this.screenCtx = this.screenCanvas.getContext('2d');
    this.screenTex = new THREE.CanvasTexture(this.screenCanvas);
    this.screenTex.colorSpace = THREE.SRGBColorSpace;
    this.screenTex.anisotropy = 4;

    this.coverImg = null;
    this.coverUrlLoaded = '';
    this.screenDirty = true;
    this.lastScreenDraw = 0;

    this.phoneGroup = this._buildSmartphone();
    this.phoneGroup.add(this.screenLight);
    this.rig.add(this.phoneGroup);

    this.handGroup = this._buildRightHand();
    this.rig.add(this.handGroup);

    // Animation state machine: 'idle' | 'raising' | 'zooming' | 'open' | 'lowering'
    this.state = 'idle';
    this.stateTime = 0;
    this.isVisible = false;

    this.restPos = new THREE.Vector3(0.30, -0.52, -0.44);
    this.restRot = new THREE.Euler(0.38, -0.42, 0.16);
    this.holdPos = new THREE.Vector3(0.0, -0.02, -0.295);
    this.holdRot = new THREE.Euler(-0.02, 0.0, 0.0);
    this.zoomPos = new THREE.Vector3(0.0, 0.0, -0.155);
    this.zoomRot = new THREE.Euler(0.0, 0.0, 0.0);

    this.rig.position.copy(this.restPos);
    this.rig.rotation.copy(this.restRot);
    this.rig.visible = false;

    this._redrawScreen({
      title: '晴日课间钢琴曲',
      artist: '襄阳四中校园原声',
      album: '至善四季 · 校园轻音乐',
      accent: '#f5b963',
      playing: false,
      currentTime: 0,
      duration: 40.09,
      spectrum: null,
    }, 0);
  }

  _buildSmartphone() {
    const g = new THREE.Group();
    const W = 0.076;
    const H = 0.160;
    const D = 0.0086;
    const R = 0.0115;

    const titaniumMat = new THREE.MeshStandardMaterial({
      color: 0xaab0b8,
      metalness: 0.88,
      roughness: 0.28,
    });
    const darkGlassMat = new THREE.MeshStandardMaterial({
      color: 0x0b0d12,
      metalness: 0.35,
      roughness: 0.14,
    });
    const backGlassMat = new THREE.MeshStandardMaterial({
      color: 0x262932,
      metalness: 0.45,
      roughness: 0.34,
    });

    // Brushed titanium chassis frame
    const chassisGeo = new THREE.ExtrudeGeometry(roundedRectShape(W, H, R), {
      depth: D,
      bevelEnabled: true,
      bevelThickness: 0.0014,
      bevelSize: 0.0012,
      bevelSegments: 4,
      curveSegments: 16,
    });
    chassisGeo.center();
    const chassis = new THREE.Mesh(chassisGeo, titaniumMat);
    g.add(chassis);

    // Back frosted glass plate
    const backGeo = new THREE.ShapeGeometry(roundedRectShape(W - 0.003, H - 0.003, R - 0.0015), 14);
    const backPlate = new THREE.Mesh(backGeo, backGlassMat);
    backPlate.position.z = -D * 0.5 - 0.0015;
    backPlate.rotation.y = Math.PI;
    g.add(backPlate);

    // Triple camera bump on back
    const camBumpGeo = new THREE.ExtrudeGeometry(roundedRectShape(0.032, 0.034, 0.007), {
      depth: 0.0035,
      bevelEnabled: true,
      bevelSize: 0.001,
      bevelThickness: 0.0008,
      bevelSegments: 2,
    });
    const camBump = new THREE.Mesh(camBumpGeo, backGlassMat);
    camBump.position.set(-0.017, 0.052, -D * 0.5 - 0.005);
    g.add(camBump);

    const lensGeo = new THREE.CylinderGeometry(0.0068, 0.0072, 0.0025, 20);
    lensGeo.rotateX(Math.PI / 2);
    const lensMat = new THREE.MeshStandardMaterial({ color: 0x101828, metalness: 0.9, roughness: 0.08 });
    [[-0.024, 0.061], [-0.024, 0.044], [-0.010, 0.052]].forEach(([lx, ly]) => {
      const ring = new THREE.Mesh(lensGeo, titaniumMat);
      ring.position.set(lx, ly, -D * 0.5 - 0.006);
      g.add(ring);
      const glass = new THREE.Mesh(new THREE.CylinderGeometry(0.0048, 0.0048, 0.003, 16).rotateX(Math.PI / 2), lensMat);
      glass.position.set(lx, ly, -D * 0.5 - 0.0062);
      g.add(glass);
    });

    // Front obsidian glass bezel
    const bezelGeo = new THREE.ShapeGeometry(roundedRectShape(W - 0.0012, H - 0.0012, R - 0.0008), 16);
    const bezel = new THREE.Mesh(bezelGeo, darkGlassMat);
    bezel.position.z = D * 0.5 + 0.00148;
    g.add(bezel);

    // Side buttons (power right, volume left)
    const btnGeoR = new THREE.BoxGeometry(0.0018, 0.021, 0.0032);
    const powerBtn = new THREE.Mesh(btnGeoR, titaniumMat);
    powerBtn.position.set(W * 0.5 + 0.0018, 0.024, 0);
    g.add(powerBtn);

    const volUp = new THREE.Mesh(new THREE.BoxGeometry(0.0018, 0.014, 0.0032), titaniumMat);
    volUp.position.set(-W * 0.5 - 0.0018, 0.032, 0);
    const volDn = new THREE.Mesh(new THREE.BoxGeometry(0.0018, 0.014, 0.0032), titaniumMat);
    volDn.position.set(-W * 0.5 - 0.0018, 0.013, 0);
    g.add(volUp, volDn);

    // OLED live CanvasTexture screen
    const scrW = W - 0.0072;
    const scrH = H - 0.0076;
    const screenShape = roundedRectShape(scrW, scrH, R - 0.0032);
    const screenGeo = new THREE.ShapeGeometry(screenShape, 18);
    // Normalize UVs to [0..1]
    const uvAttr = screenGeo.attributes.uv;
    const posAttr = screenGeo.attributes.position;
    for (let i = 0; i < posAttr.count; i++) {
      const px = posAttr.getX(i);
      const py = posAttr.getY(i);
      uvAttr.setXY(i, (px + scrW * 0.5) / scrW, (py + scrH * 0.5) / scrH);
    }
    uvAttr.needsUpdate = true;

    this.screenMat = new THREE.MeshBasicMaterial({
      map: this.screenTex,
      toneMapped: false,
    });
    const screenMesh = new THREE.Mesh(screenGeo, this.screenMat);
    screenMesh.position.z = D * 0.5 + 0.00175;
    g.add(screenMesh);

    // Dynamic Island pill
    const islandGeo = new THREE.ShapeGeometry(roundedRectShape(0.021, 0.0056, 0.0028), 10);
    const island = new THREE.Mesh(islandGeo, new THREE.MeshBasicMaterial({ color: 0x050608 }));
    island.position.set(0, scrH * 0.5 - 0.0068, D * 0.5 + 0.00192);
    g.add(island);

    return g;
  }

  _buildRightHand() {
    const g = new THREE.Group();
    const skinMat = new THREE.MeshStandardMaterial({
      color: 0xd9a888,
      roughness: 0.62,
      metalness: 0.02,
    });
    const nailMat = new THREE.MeshStandardMaterial({
      color: 0xebd0c0,
      roughness: 0.34,
      metalness: 0.05,
    });
    const sleeveMat = new THREE.MeshStandardMaterial({
      color: 0x1d2b44, // Campus navy jacket cuff
      roughness: 0.85,
      metalness: 0.04,
    });
    const cuffTrimMat = new THREE.MeshStandardMaterial({
      color: 0xe6e8ee,
      roughness: 0.8,
      metalness: 0.02,
    });

    // Helper for tapered phalanx segment
    const seg = (rTop, rBot, len, mat = skinMat) => {
      const m = new THREE.Mesh(new THREE.CapsuleGeometry((rTop + rBot) * 0.5, len, 6, 12), mat);
      return m;
    };

    // Forearm & campus jacket sleeve
    const wrist = new THREE.Mesh(new THREE.CylinderGeometry(0.027, 0.032, 0.085, 16), skinMat);
    wrist.position.set(0.048, -0.105, -0.028);
    wrist.rotation.set(0.18, 0.0, 0.24);
    g.add(wrist);

    const sleeve = new THREE.Mesh(new THREE.CylinderGeometry(0.038, 0.046, 0.16, 18), sleeveMat);
    sleeve.position.set(0.072, -0.205, -0.048);
    sleeve.rotation.set(0.20, 0.0, 0.24);
    g.add(sleeve);

    const cuffTrim = new THREE.Mesh(new THREE.TorusGeometry(0.037, 0.0045, 10, 20), cuffTrimMat);
    cuffTrim.position.set(0.055, -0.132, -0.034);
    cuffTrim.rotation.set(Math.PI * 0.5 + 0.18, 0.24, 0.0);
    g.add(cuffTrim);

    // Palm pad tucked naturally behind lower-right of smartphone
    const palmGeo = new THREE.BoxGeometry(0.068, 0.078, 0.022);
    const palm = new THREE.Mesh(new THREE.CapsuleGeometry(0.032, 0.034, 8, 16), skinMat);
    palm.scale.set(1.12, 1.18, 0.48);
    palm.position.set(0.026, -0.046, -0.020);
    palm.rotation.set(0.08, -0.18, 0.14);
    g.add(palm);

    // Thumb gripping right bevel cleanly
    const thumbBase = new THREE.Group();
    thumbBase.position.set(0.044, -0.024, -0.004);
    thumbBase.rotation.set(0.12, -0.28, 0.26);
    const tSeg1 = seg(0.011, 0.0125, 0.024);
    tSeg1.position.set(0.004, 0.012, 0.008);
    tSeg1.rotation.set(-0.35, 0, -0.18);
    thumbBase.add(tSeg1);
    const tSeg2 = seg(0.009, 0.0105, 0.020);
    tSeg2.position.set(-0.004, 0.030, 0.016);
    tSeg2.rotation.set(-0.55, 0, 0.36);
    thumbBase.add(tSeg2);
    const tNail = new THREE.Mesh(new THREE.BoxGeometry(0.009, 0.008, 0.002), nailMat);
    tNail.position.set(-0.008, 0.037, 0.020);
    tNail.rotation.set(-0.3, -0.2, 0.35);
    thumbBase.add(tNail);
    g.add(thumbBase);

    // 4 curved fingers wrapping naturally behind the phone and peeking over left bevel!
    const fingerSpecs = [
      { y: 0.038, r: 0.0084, len: 0.036, curl: 0.05 }, // Index
      { y: 0.018, r: 0.0088, len: 0.040, curl: 0.06 }, // Middle
      { y: -0.003, r: 0.0082, len: 0.037, curl: 0.05 }, // Ring
      { y: -0.024, r: 0.0072, len: 0.028, curl: 0.04 }, // Pinky
    ];
    fingerSpecs.forEach((f) => {
      // Back span behind phone
      const back = seg(f.r, f.r, 0.052);
      back.rotation.z = Math.PI * 0.5;
      back.position.set(-0.006, f.y, -0.016);
      g.add(back);

      // Tip wrapping gently onto left titanium bevel without covering OLED text
      const tip = seg(f.r * 0.88, f.r * 0.96, 0.016);
      tip.rotation.x = Math.PI * 0.48;
      tip.rotation.z = -0.14;
      tip.position.set(-0.0435, f.y, -0.0025);
      g.add(tip);

      // Subtle fingertip nail highlight peeking on left edge
      const nail = new THREE.Mesh(new THREE.BoxGeometry(0.0035, 0.0085, 0.0075), nailMat);
      nail.position.set(-0.0495, f.y, 0.0035);
      nail.rotation.y = 0.25;
      g.add(nail);
    });

    // Little knuckle pad along bottom right for solid silhouette
    const pad = new THREE.Mesh(palmGeo, skinMat);
    pad.visible = false;
    g.add(pad);

    return g;
  }

  raise() {
    if (this.state === 'raising' || this.state === 'zooming' || this.state === 'open') return;
    this.state = 'raising';
    this.stateTime = 0;
    this.isVisible = true;
    this.rig.visible = true;
    this.screenDirty = true;
  }

  lower() {
    if (this.state === 'idle' || this.state === 'lowering') return;
    this.state = 'lowering';
    this.stateTime = 0;
    this.rig.visible = true;
    this.callbacks.onLowerStart?.();
  }

  toggle() {
    if (this.isOpenOrOpening()) this.lower();
    else this.raise();
  }

  isOpenOrOpening() {
    return this.state === 'raising' || this.state === 'zooming' || this.state === 'open';
  }

  resize(aspect, fov = 68) {
    this.camera.aspect = aspect;
    this.camera.fov = Math.min(fov, 60);
    this.camera.updateProjectionMatrix();
  }

  _ensureCoverLoaded(url) {
    if (!url || url === this.coverUrlLoaded) return;
    this.coverUrlLoaded = url;
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      this.coverImg = img;
      this.screenDirty = true;
    };
    img.onerror = () => {
      this.coverImg = null;
    };
    img.src = url;
  }

  _redrawScreen(trackState, elapsedSec) {
    const ctx = this.screenCtx;
    const W = this.screenCanvas.width;
    const H = this.screenCanvas.height;
    const accent = trackState?.accent || '#f5b963';

    if (trackState?.coverUrl) this._ensureCoverLoaded(trackState.coverUrl);
    else if (this.coverUrlLoaded) {
      this.coverUrlLoaded = '';
      this.coverImg = null;
    }

    // Dynamic ambient gradient background matching album mood
    const bg = ctx.createLinearGradient(0, 0, W, H);
    bg.addColorStop(0, '#141720');
    bg.addColorStop(0.45, accent + '66');
    bg.addColorStop(1, '#0b0e15');
    ctx.fillStyle = '#0e1118';
    ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    // Subtle specular glass diagonal sheen
    const sheen = ctx.createLinearGradient(0, 0, W, H * 0.65);
    sheen.addColorStop(0, 'rgba(255,255,255,0.10)');
    sheen.addColorStop(0.4, 'rgba(255,255,255,0.0)');
    ctx.fillStyle = sheen;
    ctx.fillRect(0, 0, W, H);

    // Status bar clock
    const now = new Date();
    const hh = String(now.getHours()).padStart(2, '0');
    const mm = String(now.getMinutes()).padStart(2, '0');
    ctx.fillStyle = 'rgba(255,255,255,0.92)';
    ctx.font = '600 24px -apple-system, PingFang SC, sans-serif';
    ctx.textAlign = 'left';
    ctx.fillText(`${hh}:${mm}`, 36, 46);
    ctx.textAlign = 'right';
    ctx.fillText('5G ▮▮▮', W - 36, 46);

    // Header label
    ctx.textAlign = 'center';
    ctx.fillStyle = 'rgba(255,255,255,0.68)';
    ctx.font = '600 21px -apple-system, PingFang SC, sans-serif';
    ctx.fillText('YesPlayMusic · 随身听', W * 0.5, 118);

    // Album cover square
    const artSize = 368;
    const artX = (W - artSize) * 0.5;
    const artY = 160;
    ctx.save();
    drawRoundedRect(ctx, artX, artY, artSize, artSize, 36);
    ctx.clip();
    if (this.coverImg) {
      ctx.drawImage(this.coverImg, artX, artY, artSize, artSize);
    } else {
      const ag = ctx.createLinearGradient(artX, artY, artX + artSize, artY + artSize);
      ag.addColorStop(0, accent);
      ag.addColorStop(1, '#335eea');
      ctx.fillStyle = ag;
      ctx.fillRect(artX, artY, artSize, artSize);
      ctx.fillStyle = 'rgba(255,255,255,0.9)';
      ctx.font = '700 132px -apple-system, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText('♪', W * 0.5, artY + artSize * 0.52);
    }
    ctx.restore();

    // Soft border on cover
    ctx.strokeStyle = 'rgba(255,255,255,0.22)';
    ctx.lineWidth = 2;
    drawRoundedRect(ctx, artX, artY, artSize, artSize, 36);
    ctx.stroke();

    // Song title & artist
    ctx.textBaseline = 'alphabetic';
    ctx.textAlign = 'left';
    ctx.fillStyle = '#ffffff';
    ctx.font = '700 34px -apple-system, PingFang SC, sans-serif';
    const title = String(trackState?.title || '未播放音乐').slice(0, 14);
    ctx.fillText(title, 56, 610);

    ctx.fillStyle = 'rgba(255,255,255,0.72)';
    ctx.font = '500 24px -apple-system, PingFang SC, sans-serif';
    const artist = String(trackState?.artist || '襄阳四中校园原声').slice(0, 18);
    ctx.fillText(artist, 56, 650);

    // Animated Audio Equalizer Bars
    const bars = 24;
    const eqX = 56;
    const eqW = W - 112;
    const eqBaseY = 768;
    const step = eqW / bars;
    const spec = trackState?.spectrum;
    for (let i = 0; i < bars; i++) {
      let level = 0.08;
      if (trackState?.playing) {
        if (spec && spec.length) {
          const idx = Math.floor((i / bars) * spec.length * 0.65);
          level = Math.max(0.12, spec[idx] / 255);
        } else {
          level = 0.25 + 0.65 * Math.abs(Math.sin(elapsedSec * 4.5 + i * 0.55) * Math.cos(elapsedSec * 2.1 - i * 0.3));
        }
      }
      const bh = 8 + level * 66;
      const gx = eqX + i * step;
      ctx.fillStyle = i % 2 === 0 ? accent : 'rgba(255,255,255,0.85)';
      drawRoundedRect(ctx, gx + 2, eqBaseY - bh, step - 6, bh, 4);
      ctx.fill();
    }

    // Progress bar
    const cur = trackState?.currentTime || 0;
    const dur = Math.max(trackState?.duration || 1, 0.1);
    const ratio = Math.max(0, Math.min(1, cur / dur));
    ctx.fillStyle = 'rgba(255,255,255,0.22)';
    drawRoundedRect(ctx, 56, 822, W - 112, 10, 5);
    ctx.fill();
    ctx.fillStyle = '#ffffff';
    drawRoundedRect(ctx, 56, 822, Math.max(10, (W - 112) * ratio), 10, 5);
    ctx.fill();

    ctx.fillStyle = 'rgba(255,255,255,0.72)';
    ctx.font = '500 20px ui-monospace, Menlo, monospace';
    ctx.textAlign = 'left';
    ctx.fillText(fmtTime(cur), 56, 862);
    ctx.textAlign = 'right';
    ctx.fillText(fmtTime(dur), W - 56, 862);

    // Transport icon glyphs
    ctx.textAlign = 'center';
    ctx.fillStyle = '#fff';
    ctx.font = '600 42px -apple-system, sans-serif';
    ctx.fillText('⏮', W * 0.25, 956);
    ctx.fillStyle = '#335eea';
    ctx.beginPath();
    ctx.arc(W * 0.5, 942, 48, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = '#fff';
    ctx.font = '700 40px -apple-system, sans-serif';
    ctx.fillText(trackState?.playing ? '⏸' : '▶', W * 0.5 + (trackState?.playing ? 0 : 3), 956);
    ctx.font = '600 42px -apple-system, sans-serif';
    ctx.fillText('⏭', W * 0.75, 956);

    // Home indicator bar
    ctx.fillStyle = 'rgba(255,255,255,0.55)';
    drawRoundedRect(ctx, W * 0.5 - 86, H - 28, 172, 8, 4);
    ctx.fill();

    this.screenTex.needsUpdate = true;
    this.screenLight.color.set(accent);
  }

  update(dt, elapsedSec, trackState) {
    if (!this.isVisible && this.state === 'idle') return;

    this.stateTime += dt;
    const t = this.stateTime;

    if (this.state === 'raising') {
      const p = Math.min(1, t / 0.42);
      const e = easeOutCubic(p);
      this.rig.position.lerpVectors(this.restPos, this.holdPos, e);
      this.rig.rotation.set(
        THREE.MathUtils.lerp(this.restRot.x, this.holdRot.x, e),
        THREE.MathUtils.lerp(this.restRot.y, this.holdRot.y, e),
        THREE.MathUtils.lerp(this.restRot.z, this.holdRot.z, e),
      );
      this.rig.scale.setScalar(THREE.MathUtils.lerp(0.9, 1.04, e));
      if (p >= 1) {
        this.state = 'zooming';
        this.stateTime = 0;
        this.callbacks.onZoomStart?.();
      }
    } else if (this.state === 'zooming') {
      const p = Math.min(1, t / 0.30);
      const e = easeInOutCubic(p);
      this.rig.position.lerpVectors(this.holdPos, this.zoomPos, e);
      this.rig.rotation.set(
        THREE.MathUtils.lerp(this.holdRot.x, this.zoomRot.x, e),
        THREE.MathUtils.lerp(this.holdRot.y, this.zoomRot.y, e),
        THREE.MathUtils.lerp(this.holdRot.z, this.zoomRot.z, e),
      );
      this.rig.scale.setScalar(THREE.MathUtils.lerp(1.04, 1.38, e));
      if (p >= 1) {
        this.state = 'open';
        this.stateTime = 0;
        this.rig.visible = false;
        this.callbacks.onOpenComplete?.();
      }
    } else if (this.state === 'lowering') {
      const p = Math.min(1, t / 0.46);
      const e = easeInOutCubic(p);
      this.rig.position.lerpVectors(this.holdPos, this.restPos, e);
      this.rig.rotation.set(
        THREE.MathUtils.lerp(this.holdRot.x, this.restRot.x, e),
        THREE.MathUtils.lerp(this.holdRot.y, this.restRot.y, e),
        THREE.MathUtils.lerp(this.holdRot.z, this.restRot.z, e),
      );
      this.rig.scale.setScalar(THREE.MathUtils.lerp(1.04, 0.88, e));
      if (p >= 1) {
        this.state = 'idle';
        this.stateTime = 0;
        this.isVisible = false;
        this.rig.visible = false;
        this.callbacks.onLowerComplete?.();
      }
    }

    // Subtle gentle alive sway when visible in raising/lowering
    if (this.rig.visible && (this.state === 'raising' || this.state === 'lowering')) {
      this.rig.position.y += Math.sin(elapsedSec * 2.2) * 0.002;
    }

    // Throttle OLED redraw to ~24 fps while visible
    if (this.rig.visible && (this.screenDirty || elapsedSec - this.lastScreenDraw > 0.042)) {
      this.screenDirty = false;
      this.lastScreenDraw = elapsedSec;
      this._redrawScreen(trackState, elapsedSec);
    }
  }

  render(renderer) {
    if (!this.rig.visible) return;
    renderer.clearDepth();
    renderer.render(this.scene, this.camera);
  }
}
