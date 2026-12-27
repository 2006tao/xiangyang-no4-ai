// Use the actual local viewer. Fixed viewport, clock, route and pixel ratio.
const {chromium} = require('playwright-core');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const path = require('node:path');
const out = process.argv[2];
const quality = process.argv[3] || 'medium';
assert(out && ['high','medium','low'].includes(quality));
fs.mkdirSync(out,{recursive:true});
(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROME || '/usr/bin/google-chrome',
    args:['--enable-gpu','--ozone-platform=x11','--use-angle=gl']});
  try {
    const p = await browser.newPage({viewport:{width:1280,height:720}});
    const errors = [];
    p.on('pageerror', e=>errors.push(e.message));
    p.on('console', m=>{if(/Shader Error|Using GLB foliage|Lake reflection unavailable/.test(m.text())) errors.push(m.text())});
    await p.addInitScript(q=>localStorage.setItem('campus-quality',q),quality);
    await p.goto('http://127.0.0.1:5173/viewer/');
    await p.waitForFunction(()=>window.__campusViewer?.loadedModels?.normal &&
      document.querySelector('#loading-overlay').style.display==='none', null, {timeout:90000});
    const report = await p.evaluate(()=>{
      const v=window.__campusViewer, gl=v.renderer.getContext();
      v.drs.adaptive=false;
      // High intentionally keeps the viewer's native supersampling.
      if (v.quality==='medium') v.renderer.setPixelRatio(1);
      const ext=gl.getExtension('WEBGL_debug_renderer_info');
      return {gpu:gl.getParameter(ext?ext.UNMASKED_RENDERER_WEBGL:gl.RENDERER),quality:v.quality,
        width:gl.drawingBufferWidth,height:gl.drawingBufferHeight,ready_ms:Math.round(performance.now()),shots:{}};
    });
    console.log(report);
    for (const [key,params] of Object.entries({
      gate:[28.4,1.76,170,26,5,155,750], plaza:[21,29,123,-12,6,48,655],
      lake:[53,2.2,-62,6,7,-49,1140]
    })) {
      const {image,...stats}=await p.evaluate(async ([x,y,z,a,b,c,m])=>{
        const v=window.__campusViewer, r=v.renderer;
        v.campusClock.set('manual',m);
        v.flyMode=true; v.playerPos.set(x,y-1.68,z);
        v.pitch=Math.atan2(b-y,Math.hypot(x-a,z-c));
        v.yaw=Math.atan2(x-a,z-c);
        v._updateMovement(0);
        const tick=()=>new Promise(resolve=>requestAnimationFrame(()=>resolve(performance.now())));
        for(let i=0;i<10;i++)await tick();
        const ms=[];let last=await tick();
        while(ms.length<120 && (ms.length<16 || performance.now()-last+ms.reduce((a,b)=>a+b,0)<2200)){
          const t=await tick();ms.push(t-last);last=t;
        }
        const {calls,triangles}=r.info.render;
        ms.sort((a,b)=>a-b);
        v.windTime.value=0;
        r.clear(); r.render(v.scene,v.camera);
        return {fps:+(1000*ms.length/ms.reduce((a,b)=>a+b,0)).toFixed(1),
          p95_ms:+ms[Math.floor(ms.length*.95)].toFixed(1),calls,triangles,
          image:r.domElement.toDataURL('image/png').split(',')[1]};
      },params);
      console.log(key,stats);
      fs.writeFileSync(path.join(out,key+'.png'),Buffer.from(image,'base64'));
      report.shots[key]=stats;
    }
    report.telemetry=await p.locator('#telemetry').textContent();
    assert.match(report.telemetry,/FPS/);
    assert.deepEqual(errors,[]);
    const file=path.join(out,'bench.json');
    if(fs.existsSync(file)){
      const previous=JSON.parse(fs.readFileSync(file));
      if(previous.gpu===report.gpu && previous.quality===report.quality){
        for(const [view,stats] of Object.entries(report.shots)){
          if(stats.fps < previous.shots[view].fps*.8 || stats.triangles>previous.shots[view].triangles*1.2)
            console.warn('Review regression',view,previous.shots[view],stats);
        }
        if(report.ready_ms>previous.ready_ms*1.2) console.warn('Review startup',previous.ready_ms,report.ready_ms);
      }
      fs.copyFileSync(file,path.join(out,'previous.json'));
    }
    fs.writeFileSync(file,JSON.stringify(report,null,2));
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1});
