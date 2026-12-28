/**
 * ATLAS Global Fixed-Angle 3D Smoked Mercury + CNC Emblem Wallpaper
 * - Locked default 100% zoom & fixed studio camera angle (no zoom/UI controls)
 * - Uses local vendored Three.js (zero external CDN dependency)
 * - Static shadow map baked once on init, adaptive mesh density, 30fps cap,
 *   auto-paused when tab is hidden, static single frame on reduced-motion.
 */
import * as THREE from 'three';

const viewport = document.getElementById('mercury-bg-viewport');

if (viewport) {
  try {
    const isCompactViewport = window.innerWidth <= 768;
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    const createBrushedGrain = (baseHex, streakCount, minVal, maxVal, alpha) => {
      const size = 512;
      const c = document.createElement('canvas');
      c.width = size;
      c.height = size;
      const ctx = c.getContext('2d');
      ctx.fillStyle = baseHex;
      ctx.fillRect(0, 0, size, size);
      for (let i = 0; i < streakCount; i++) {
        const v = minVal + Math.floor(Math.random() * (maxVal - minVal));
        ctx.fillStyle = `rgba(${v},${v},${v},${alpha})`;
        ctx.fillRect(
          Math.random() * size,
          Math.random() * size,
          Math.random() < 0.8 ? 1 : 2,
          20 + Math.random() * 120
        );
      }
      const t = new THREE.CanvasTexture(c);
      t.wrapS = t.wrapT = THREE.RepeatWrapping;
      t.repeat.set(2.5, 2.5);
      t.anisotropy = 4;
      return t;
    };

    const createLeftGrad = () => {
      const size = 512;
      const c = document.createElement('canvas');
      c.width = size;
      c.height = size;
      const ctx = c.getContext('2d');
      const g = ctx.createLinearGradient(0, 0, 0, size);
      g.addColorStop(0.0, '#949aa4');
      g.addColorStop(0.35, '#727883');
      g.addColorStop(0.68, '#3f444d');
      g.addColorStop(1.0, '#23262c');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, size, size);
      for (let i = 0; i < 2400; i++) {
        ctx.fillStyle = Math.random() > 0.5 ? 'rgba(255,255,255,0.045)' : 'rgba(0,0,0,0.065)';
        ctx.fillRect(Math.random() * size, Math.random() * size, 1, 20 + Math.random() * 110);
      }
      const t = new THREE.CanvasTexture(c);
      t.colorSpace = THREE.SRGBColorSpace;
      t.anisotropy = 4;
      return t;
    };

    const createEnv = (renderer) => {
      const pmrem = new THREE.PMREMGenerator(renderer);
      pmrem.compileEquirectangularShader();
      const envScene = new THREE.Scene();
      envScene.background = new THREE.Color(0x000000);
      const addP = (w, h, r, g, b, pos) => {
        const m = new THREE.Mesh(
          new THREE.PlaneGeometry(w, h),
          new THREE.MeshBasicMaterial({ color: new THREE.Color(r, g, b), side: THREE.DoubleSide })
        );
        m.position.set(...pos);
        m.lookAt(0, 0, 0);
        envScene.add(m);
      };
      addP(14, 4.2, 3.0, 3.1, 3.3, [0.0, 10.0, -1.8]);
      addP(10, 3.0, 2.6, 2.7, 2.9, [0.5, 9.6, 3.6]);
      addP(3.4, 13, 2.8, 3.0, 3.3, [9.5, 4.8, 1.5]);
      addP(3.2, 13, 2.4, 2.6, 3.0, [-9.5, 4.5, -1.8]);
      addP(12, 2.8, 2.6, 2.7, 2.9, [0.0, 3.4, -9.8]);
      addP(12, 2.6, 2.2, 2.3, 2.5, [0.0, 3.0, 9.8]);
      addP(10, 6, 0.72, 0.78, 0.88, [-6.0, 7.2, 5.5]);
      addP(10, 6, 0.65, 0.70, 0.80, [6.2, 6.8, -5.2]);
      const rt = pmrem.fromScene(envScene, 0.025);
      pmrem.dispose();
      return rt.texture;
    };

    const buildEmblem = (mats) => {
      const { leftGunmetalMat, rightPlatinumMat, mirrorChromeMat, obsidianChromeMat } = mats;
      const group = new THREE.Group();
      const Y_MIN = -2.28;
      const Y_MAX = 2.38;
      const X_MIN = -1.65;
      const X_MAX = 1.65;
      const applyUV = (geo) => {
        const pos = geo.attributes.position;
        const uv = geo.attributes.uv;
        for (let i = 0; i < pos.count; i++) {
          uv.setXY(
            i,
            (pos.getX(i) - X_MIN) / (X_MAX - X_MIN),
            (pos.getY(i) - Y_MIN) / (Y_MAX - Y_MIN)
          );
        }
        uv.needsUpdate = true;
      };
      const segs = isCompactViewport ? 24 : 36;
      const plinthS = { depth: 0.14, bevelEnabled: true, bevelThickness: 0.032, bevelSize: 0.056, bevelOffset: 0.018, bevelSegments: 4, curveSegments: segs };
      const rimS    = { depth: 0.22, bevelEnabled: true, bevelThickness: 0.044, bevelSize: 0.034, bevelOffset: 0.008, bevelSegments: 5, curveSegments: segs };
      const faceS   = { depth: 0.23, bevelEnabled: true, bevelThickness: 0.026, bevelSize: 0.016, bevelOffset: -0.014, bevelSegments: 5, curveSegments: segs };
      const rRimS   = { depth: 0.26, bevelEnabled: true, bevelThickness: 0.046, bevelSize: 0.034, bevelOffset: 0.008, bevelSegments: 5, curveSegments: segs };
      const rFaceS  = { depth: 0.27, bevelEnabled: true, bevelThickness: 0.028, bevelSize: 0.016, bevelOffset: -0.014, bevelSegments: 5, curveSegments: segs };
      const pockS   = { depth: 0.08, bevelEnabled: true, bevelThickness: 0.016, bevelSize: 0.012, bevelSegments: 3, curveSegments: segs };
      const grvS    = { depth: 0.04, bevelEnabled: true, bevelThickness: 0.012, bevelSize: 0.010, bevelSegments: 3, curveSegments: 18 };

      const addM = (sh, mat, s, zOff = 0, planar = false) => {
        const geo = new THREE.ExtrudeGeometry(sh, s);
        if (planar) applyUV(geo);
        geo.computeBoundingBox();
        geo.translate(0, 0, -(geo.boundingBox.min.z + geo.boundingBox.max.z) * 0.5 + zOff);
        geo.computeVertexNormals();
        const m = new THREE.Mesh(geo, mat);
        m.castShadow = true;
        m.receiveShadow = true;
        group.add(m);
      };
      const addPiece = (sh, mat, z = 0, rib = false, left = false) => {
        addM(sh, obsidianChromeMat, plinthS, -0.085 + z, false);
        addM(sh, mirrorChromeMat, rib ? rRimS : rimS, z, false);
        addM(sh, mat, rib ? rFaceS : faceS, 0.024 + z, left);
      };
      const ribbon = (pts, hw) => {
        const L = [];
        const R = [];
        const n = pts.length;
        for (let i = 0; i < n; i++) {
          const p = pts[i];
          const dx = i === 0 ? pts[1][0] - p[0] : (i === n - 1 ? p[0] - pts[n - 2][0] : pts[i + 1][0] - pts[i - 1][0]);
          const dy = i === 0 ? pts[1][1] - p[1] : (i === n - 1 ? p[1] - pts[n - 2][1] : pts[i + 1][1] - pts[i - 1][1]);
          const l = Math.hypot(dx, dy) || 1;
          L.push([p[0] - (dy / l) * hw, p[1] + (dx / l) * hw]);
          R.push([p[0] + (dy / l) * hw, p[1] - (dx / l) * hw]);
        }
        const s = new THREE.Shape();
        s.moveTo(L[0][0], L[0][1]);
        for (let i = 1; i < n; i++) s.lineTo(L[i][0], L[i][1]);
        for (let i = n - 1; i >= 0; i--) s.lineTo(R[i][0], R[i][1]);
        s.closePath();
        return s;
      };

      const cy = 0.92;
      const R = 1.45;
      const seam = 0.026;
      const gp = new THREE.Shape();
      gp.absarc(0, cy, R - 0.04, 0, Math.PI * 2, false);
      addM(gp, obsidianChromeMat, pockS, -0.105);

      const buildHalf = (side, mat, isLeft) => {
        const barH = 0.064;
        const ringH = 0.074;
        const ringM = R - ringH;
        const outer = [];
        const a0 = side < 0 ? Math.PI * 0.514 : Math.PI * 0.486;
        const a1 = side < 0 ? Math.PI * 1.31 : -Math.PI * 0.31;
        for (let i = 0; i <= 36; i++) {
          const a = a0 + (a1 - a0) * (i / 36);
          outer.push([Math.cos(a) * ringM, cy + Math.sin(a) * ringM]);
        }
        addPiece(ribbon(outer, ringH), mat, 0, false, isLeft);
        const cb = new THREE.Shape();
        const x0 = side < 0 ? -(seam + 0.098) : seam;
        const x1 = side < 0 ? -seam : (seam + 0.098);
        cb.moveTo(x0, cy - 0.09);
        cb.lineTo(x1, cy - 0.09);
        cb.lineTo(x1, cy + R - 0.05);
        cb.lineTo(x0, cy + R - 0.05);
        cb.closePath();
        addPiece(cb, mat, 0, false, isLeft);
        const mer = [];
        for (let i = 0; i <= 22; i++) {
          const y = (cy - 0.90) + (i / 22) * (R + 0.78);
          const dy = (y - cy) / R;
          mer.push([side * 0.68 * Math.sqrt(Math.max(0.04, 1 - dy * dy)), y]);
        }
        addPiece(ribbon(mer, barH), mat, 0, false, isLeft);
        const addLat = (yc, bend, minX) => {
          const pts = [];
          const maxX = ringM * Math.sqrt(Math.max(0.05, 1 - ((yc - cy) / ringM) ** 2));
          if (maxX <= minX + 0.06) return;
          for (let i = 0; i <= 18; i++) {
            const x = minX + (maxX - minX) * (i / 18);
            pts.push([side * x, yc + bend * (1 - (x / R) ** 2)]);
          }
          addPiece(ribbon(pts, barH), mat, 0, false, isLeft);
        };
        addLat(cy + 0.62, -0.20, seam + 0.03);
        addLat(cy + 0.03, 0, seam + 0.03);
        addLat(cy - 0.56, 0.14, 0.40);
      };
      buildHalf(-1, leftGunmetalMat, true);
      buildHalf(1, rightPlatinumMat, false);

      const ap = new THREE.Shape();
      ap.moveTo(0, 0.25);
      ap.lineTo(-0.46, -0.92);
      ap.lineTo(0.46, -0.92);
      ap.closePath();
      addM(ap, obsidianChromeMat, pockS, -0.105);

      const la = new THREE.Shape();
      la.moveTo(-1.54, -2.26);
      la.lineTo(-0.88, -2.26);
      la.quadraticCurveTo(-0.48, -0.88, -0.022, 0.72);
      la.lineTo(-0.022, 0.08);
      la.lineTo(-0.46, -0.88);
      la.quadraticCurveTo(-1.16, -0.44, -1.56, 0.56);
      la.lineTo(-1.62, 0.66);
      la.quadraticCurveTo(-1.62, -0.48, -1.12, -1.18);
      la.quadraticCurveTo(-1.32, -1.74, -1.54, -2.26);
      la.closePath();
      addPiece(la, leftGunmetalMat, 0, false, true);

      const lv = new THREE.Shape();
      lv.moveTo(-1.26, -2.00);
      lv.lineTo(-1.08, -2.00);
      lv.quadraticCurveTo(-0.90, -1.36, -0.80, -0.92);
      lv.quadraticCurveTo(-1.02, -1.30, -1.26, -2.00);
      lv.closePath();
      addM(lv, obsidianChromeMat, grvS, 0.148);

      const da = new THREE.Shape();
      da.moveTo(0.08, -1.14);
      da.quadraticCurveTo(0.46, -1.56, 0.72, -2.26);
      da.lineTo(0.98, -2.26);
      da.quadraticCurveTo(0.66, -1.38, 0.24, -0.96);
      da.closePath();
      addPiece(da, leftGunmetalMat, -0.02, false, true);

      const rp = new THREE.Shape();
      rp.moveTo(0.022, 0.72);
      rp.lineTo(0.52, -0.64);
      rp.lineTo(0.28, -0.78);
      rp.lineTo(0.022, 0.06);
      rp.closePath();
      addPiece(rp, rightPlatinumMat, 0, false, false);

      const rr = new THREE.Shape();
      rr.moveTo(-0.80, -2.26);
      rr.lineTo(-0.52, -2.26);
      rr.bezierCurveTo(-0.26, -1.56, 0.34, -1.16, 0.92, -0.94);
      rr.quadraticCurveTo(0.80, -1.54, 1.02, -2.26);
      rr.lineTo(1.54, -2.26);
      rr.quadraticCurveTo(1.32, -1.74, 1.12, -1.18);
      rr.quadraticCurveTo(1.62, -0.48, 1.62, 0.66);
      rr.lineTo(1.56, 0.56);
      rr.quadraticCurveTo(1.14, -0.46, 0.48, -0.88);
      rr.bezierCurveTo(-0.12, -1.16, -0.54, -1.54, -0.80, -2.26);
      rr.closePath();
      addPiece(rr, rightPlatinumMat, 0.058, true, false);

      const rv = new THREE.Shape();
      rv.moveTo(1.12, -2.00);
      rv.lineTo(1.30, -2.00);
      rv.quadraticCurveTo(1.12, -1.38, 1.00, -1.04);
      rv.quadraticCurveTo(1.03, -1.46, 1.12, -2.00);
      rv.closePath();
      addM(rv, obsidianChromeMat, grvS, 0.228);

      const center = new THREE.Box3().setFromObject(group).getCenter(new THREE.Vector3());
      group.children.forEach((c) => c.position.sub(center));
      group.scale.setScalar(0.72);
      group.rotation.x = -Math.PI / 2;
      group.position.y = 0.085;
      return group;
    };

    const createPool = () => {
      const gridSegs = isCompactViewport ? 56 : 96;
      const geo = new THREE.PlaneGeometry(34, 34, gridSegs, gridSegs);
      geo.rotateX(-Math.PI / 2);
      const uniforms = {
        uTime: { value: 1.8 },
        uMouseWorld: { value: new THREE.Vector2(99, 99) },
        uMouseStrength: { value: 0 },
      };
      const shared = /* glsl */ `
        float smin(float a, float b, float k){ float h=clamp(0.5+0.5*(b-a)/k,0.0,1.0); return mix(b,a,h)-k*h*(1.0-h); }
        float sdBox(vec2 p, vec2 b){ vec2 d=abs(p)-b; return length(max(d,0.0))+min(max(d.x,d.y),0.0); }
        float emblemSDF(vec2 p){
          float g=length(p-vec2(0.0,-0.68))-1.06;
          vec2 q=p-vec2(0.0,0.62); float wt=mix(0.86,1.14,smoothstep(-0.6,1.1,q.y));
          float b=sdBox(vec2(q.x/wt,q.y),vec2(0.98,1.06))-0.14;
          float d=smin(g,b,0.36);
          d=smin(d,length(p-vec2(-0.96,-0.05))-0.36,0.28);
          return smin(d,length(p-vec2(0.96,-0.05))-0.36,0.28);
        }
        float mercuryHeight(vec2 p, float t, vec2 mw, float ms){
          float d=emblemSDF(p);
          vec2 warp=vec2(sin(p.y*1.1+t*0.34)*0.18+cos(p.x*0.82-t*0.24)*0.12, cos(p.x*1.05-t*0.28)*0.18+sin(p.y*0.88+t*0.22)*0.12);
          float dw=emblemSDF(p+warp*smoothstep(0.0,2.2,max(d,0.0)));
          float om=smoothstep(-0.14,0.14,d);
          float tw=sin(dw*6.5-t*0.95)*0.082*exp(-max(d,0.0)*0.34);
          float mwv=sin(dw*3.2-t*0.62+1.0)*0.10*exp(-max(d,0.0)*0.15);
          vec2 q=p*0.50;
          float br=sin(q.x*1.85+sin(q.y*1.45+t*0.26))*0.072+cos(q.y*2.05-sin(q.x*1.35-t*0.20))*0.062;
          float men=exp(-abs(d)*5.0)*0.048;
          float md=length(p-mw);
          float mr=exp(-md*md*0.52)*cos(md*5.0-t*2.8)*0.11*ms;
          float ic=-0.025+sin(p.x*3.0+t*0.4)*cos(p.y*3.0-t*0.35)*0.01;
          return mix(ic, tw+mwv+br+men, om)+mr;
        }
      `;
      const vertexShader = /* glsl */ `
        uniform float uTime; uniform vec2 uMouseWorld; uniform float uMouseStrength;
        varying vec3 vWorldPos; varying float vSdf;
        ${shared}
        void main(){
          vec4 wp=modelMatrix*vec4(position,1.0);
          wp.y+=mercuryHeight(wp.xz,uTime,uMouseWorld,uMouseStrength);
          vWorldPos=wp.xyz; vSdf=emblemSDF(wp.xz);
          gl_Position=projectionMatrix*viewMatrix*wp;
        }
      `;
      const fragmentShader = /* glsl */ `
        precision highp float;
        uniform float uTime; uniform vec2 uMouseWorld; uniform float uMouseStrength;
        varying vec3 vWorldPos; varying float vSdf;
        ${shared}
        vec3 smokedEnv(vec3 r){
          vec3 col=vec3(0.008,0.010,0.014);
          col+=vec3(0.90,0.94,1.0)*smoothstep(0.45,0.96,r.y)*0.48;
          col+=vec3(0.84,0.90,0.98)*smoothstep(0.62,0.96,sin(r.x*4.5+r.y*3.3+sin(r.z*2.8)))*0.42;
          col+=vec3(0.70,0.78,0.88)*smoothstep(0.72,0.98,cos(r.z*3.9-r.y*4.7+r.x*2.1))*0.28;
          col+=vec3(1.0)*pow(max(dot(r,normalize(vec3(0.55,0.80,0.42))),0.0),44.0)*1.22;
          col+=vec3(0.80,0.87,0.98)*pow(max(dot(r,normalize(vec3(-0.72,0.55,-0.45))),0.0),18.0)*0.45;
          return col;
        }
        void main(){
          float e=0.022;
          float hC=mercuryHeight(vWorldPos.xz,uTime,uMouseWorld,uMouseStrength);
          float hX=mercuryHeight(vWorldPos.xz+vec2(e,0.0),uTime,uMouseWorld,uMouseStrength);
          float hZ=mercuryHeight(vWorldPos.xz+vec2(0.0,e),uTime,uMouseWorld,uMouseStrength);
          vec3 n=normalize(vec3(hC-hX, e*0.80, hC-hZ));
          vec3 vd=normalize(cameraPosition-vWorldPos);
          float fres=pow(1.0-max(dot(n,vd),0.0),3.4);
          vec3 env=smokedEnv(reflect(-vd,n));
          vec3 col=env*(0.42+0.68*fres)+env*env*0.20;
          col*=mix(0.18,1.0,smoothstep(-0.04,0.34,vSdf));
          col+=vec3(0.75,0.82,0.92)*exp(-abs(vSdf-0.06)*14.0)*(0.14+0.24*fres);
          col*=mix(1.0,0.15,1.0-smoothstep(-0.10,0.02,vSdf));
          col*=mix(0.10,1.0,smoothstep(15.5,4.5,length(vWorldPos.xz)));
          col=(col*(2.51*col+0.03))/(col*(2.43*col+0.59)+0.14);
          gl_FragColor=vec4(pow(clamp(col,0.0,1.0),vec3(0.4545)),1.0);
        }
      `;
      const mesh = new THREE.Mesh(
        geo,
        new THREE.ShaderMaterial({ uniforms, vertexShader, fragmentShader })
      );
      mesh.receiveShadow = true;
      return { mesh, uniforms };
    };

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x020304);
    const camera = new THREE.PerspectiveCamera(38, window.innerWidth / window.innerHeight, 0.1, 100);
    const renderer = new THREE.WebGLRenderer({ antialias: !isCompactViewport, powerPreference: 'high-performance' });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isCompactViewport ? 1.0 : 1.25));
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.12;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    // Emblem & key light are completely fixed — bake shadow map once instead of 60x/sec
    renderer.shadowMap.autoUpdate = false;
    renderer.shadowMap.needsUpdate = true;
    viewport.appendChild(renderer.domElement);

    scene.environment = createEnv(renderer);
    const brushedTex = createBrushedGrain('#7c7c7c', 3000, 80, 175, 0.24);
    const microTex   = createBrushedGrain('#444444', 1800, 58, 95, 0.14);
    const leftGrad   = createLeftGrad();

    scene.add(buildEmblem({
      leftGunmetalMat: new THREE.MeshPhysicalMaterial({ map: leftGrad, bumpMap: brushedTex, bumpScale: 0.0055, roughnessMap: brushedTex, metalness: 0.88, roughness: 0.34, clearcoat: 0.25, clearcoatRoughness: 0.25, envMapIntensity: 1.55 }),
      rightPlatinumMat: new THREE.MeshPhysicalMaterial({ color: 0xf0f3f7, roughnessMap: microTex, metalness: 0.22, roughness: 0.16, clearcoat: 1.0, clearcoatRoughness: 0.08, envMapIntensity: 1.3 }),
      mirrorChromeMat: new THREE.MeshPhysicalMaterial({ color: 0xe8ecf2, metalness: 1.0, roughness: 0.06, envMapIntensity: 1.95 }),
      obsidianChromeMat: new THREE.MeshPhysicalMaterial({ color: 0x101216, metalness: 0.95, roughness: 0.14, envMapIntensity: 1.2 }),
    }));

    const { mesh: liquidPool, uniforms: liquidUniforms } = createPool();
    scene.add(liquidPool);

    const keyLight = new THREE.DirectionalLight(0xffffff, 2.35);
    keyLight.position.set(3.4, 8.2, 2.6);
    keyLight.castShadow = true;
    keyLight.shadow.mapSize.set(isCompactViewport ? 512 : 1024, isCompactViewport ? 512 : 1024);
    keyLight.shadow.camera.left = -3.4;
    keyLight.shadow.camera.right = 3.4;
    keyLight.shadow.camera.top = 3.4;
    keyLight.shadow.camera.bottom = -3.4;
    keyLight.shadow.bias = -0.0005;
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight(0xdbe8ff, 1.9);
    rimLight.position.set(-5.2, 4.6, -4.4);
    scene.add(rimLight);
    const fillLight = new THREE.DirectionalLight(0xf6f0e8, 0.8);
    fillLight.position.set(4.5, 3.2, -3.5);
    scene.add(fillLight);

    // Fixed Studio Angle + Locked Default 100% Zoom (No Zoom Buttons, No Hide UI Button)
    const FIXED_TARGET = new THREE.Vector3(0.0, -0.04, 0.12);
    const FIXED_DIR    = new THREE.Vector3(0.42, 5.4, 3.55).normalize();
    const FIXED_DIST   = 7.2;

    const raycaster = new THREE.Raycaster();
    const pointerNDC = new THREE.Vector2();
    const smoothNDC = new THREE.Vector2();
    const waterPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
    const hitPoint = new THREE.Vector3();
    const targetMouseWorld = new THREE.Vector2(99, 99);
    let targetMouseStrength = 0;

    if (!isCompactViewport && !reducedMotion) {
      window.addEventListener('pointermove', (e) => {
        pointerNDC.set((e.clientX / window.innerWidth) * 2 - 1, -(e.clientY / window.innerHeight) * 2 + 1);
        raycaster.setFromCamera(pointerNDC, camera);
        if (raycaster.ray.intersectPlane(waterPlane, hitPoint)) {
          targetMouseWorld.set(hitPoint.x, hitPoint.z);
          targetMouseStrength = 1;
        }
      }, { passive: true });
      window.addEventListener('pointerleave', () => { targetMouseStrength = 0; }, { passive: true });
    }

    const positionCamera = () => {
      camera.position.copy(FIXED_TARGET).addScaledVector(FIXED_DIR, FIXED_DIST);
      camera.position.x += smoothNDC.x * 0.22;
      camera.position.z -= smoothNDC.y * 0.16;
      camera.lookAt(FIXED_TARGET);
    };

    window.addEventListener('resize', () => {
      camera.aspect = window.innerWidth / window.innerHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(window.innerWidth, window.innerHeight);
      if (reducedMotion) {
        positionCamera();
        renderer.render(scene, camera);
      }
    }, { passive: true });

    // Render crisp initial frame immediately
    positionCamera();
    renderer.render(scene, camera);

    if (!reducedMotion) {
      let simTime = 1.8;
      let lastRender = performance.now();
      let active = !document.hidden;
      // Smooth 30fps cap keeps slow mercury ripples buttery while cutting GPU usage in half
      const FRAME_MS = isCompactViewport ? 48 : 33;

      document.addEventListener('visibilitychange', () => {
        active = !document.hidden;
        if (active) {
          lastRender = performance.now();
          requestAnimationFrame(animate);
        }
      });

      function animate(now) {
        if (!active) return;
        requestAnimationFrame(animate);
        const elapsed = now - lastRender;
        if (elapsed < FRAME_MS) return;
        lastRender = now;
        const dt = Math.min(0.06, elapsed * 0.001);
        simTime += dt;
        liquidUniforms.uTime.value = simTime;
        liquidUniforms.uMouseWorld.value.lerp(targetMouseWorld, 0.1);
        liquidUniforms.uMouseStrength.value += (targetMouseStrength - liquidUniforms.uMouseStrength.value) * 0.07;
        smoothNDC.lerp(pointerNDC, 0.05);
        positionCamera();
        renderer.render(scene, camera);
      }
      requestAnimationFrame(animate);
    }
  } catch (err) {
    console.warn('Smoked Mercury wallpaper skipped:', err);
  }
}
