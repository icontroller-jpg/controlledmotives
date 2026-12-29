import { useEffect, useMemo, useRef, useState } from 'react';

import { day } from './ui';
import './corridor.css';

// Metres. The hall bends in one constant-radius arc (to the left). Works hang on the two long walls,
// alternating sides; the visitor walks down the middle along the arc. `s` is distance along it.
const SPACING = 5.4, HALL_W = 4.6, HALF = HALL_W / 2, HALL_H = 3.8, EYE = 1.6, ART_Y = 1.7;
const BOX_W = 2.5, BOX_H = 2.0, FACE_DIST = 2.6, LOOK_AHEAD_ROWS = 2;
const MIN_RADIUS = 22, MAX_SWEEP = 4.9;   // radians of arc a hall may use before it would meet itself

// The advisor picks one of these for each room (room.hall_style). Anything unknown falls back to atelier.
const THEMES = {
  // Sculpted white hall, warm light spilling from a cove, satin grey floor, thin pale frames on cream mats.
  atelier: {
    bg: 0xeeece8, fog: [10, 32], wall: 0xf7f5f1, ceiling: 0xfbfaf8,
    floor: 0xaaa69d, floorRough: 0.3, floorMetal: 0.15, base: 0x8c8880,
    hemi: [0xffffff, 0xe6e1d6, 1.9], lamp: [0xfff3e0, 9],
    cove: 0xffe7bd, well: true, discs: false, led: false,
    frame: 0xbdb9b0, frameMetal: 0.6, frameW: 0.035, mat: 0xe8e2d0, matW: 0.13, glow: 0.08,
  },
  // Black floor, white walls, a line of light along both floor edges, round ceiling lights, black frames.
  noir: {
    bg: 0x0f0f11, fog: [8, 26], wall: 0xf4f4f2, ceiling: 0x17171a,
    floor: 0x0b0b0c, floorRough: 0.7, floorMetal: 0, base: null,
    hemi: [0xffffff, 0x303034, 2.0], lamp: [0xffffff, 11],
    cove: null, well: false, discs: true, led: true,
    frame: 0x0b0b0b, frameMetal: 0.1, frameW: 0.045, mat: 0xf6f6f3, matW: 0.1, glow: 0.12,
  },
};
export const hallName = (room) => (THEMES[room?.hall_style] ? room.hall_style : 'atelier');

export const webglOK = () => {
  try { return !!document.createElement('canvas').getContext('webgl2'); } catch { return false; }
};

function layout(works) {
  return works.map((w, i) => {
    const img = w.images[0];
    const ratio = img ? img.width / img.height : 1;
    let aw = BOX_W, ah = aw / ratio;
    if (ah > BOX_H) { ah = BOX_H; aw = ah * ratio; }
    return { i, w, aw, ah, side: i % 2 === 0 ? -1 : 1, s: 5 + Math.floor(i / 2) * SPACING };
  });
}

const fit = (ctx, text, max) => {
  let t = text;
  while (t.length > 1 && ctx.measureText(t).width > max) t = t.slice(0, -2) + '…';
  return t;
};

function plaqueCanvas(w) {
  const c = document.createElement('canvas');
  c.width = 512; c.height = 160;
  const g = c.getContext('2d');
  g.fillStyle = '#f5f1e8'; g.fillRect(0, 0, 512, 160);
  g.strokeStyle = '#cfc8b8'; g.lineWidth = 3; g.strokeRect(2, 2, 508, 156);
  g.fillStyle = '#26221c'; g.textAlign = 'left';
  g.font = '600 34px Georgia, serif'; g.fillText(fit(g, w.artist_name, 450), 28, 60);
  g.font = 'italic 28px Georgia, serif'; g.fillText(fit(g, w.title + (w.year ? `, ${w.year}` : ''), 450), 28, 108);
  return c;
}

// Soft fade used for light washes: opaque at v=0, clear at v=1. Tinted by the material colour.
function fadeCanvas() {
  const c = document.createElement('canvas');
  c.width = 4; c.height = 256;
  const g = c.getContext('2d');
  const r = g.createLinearGradient(0, 0, 0, 256);
  r.addColorStop(0, 'rgba(255,255,255,0)'); r.addColorStop(1, 'rgba(255,255,255,1)');
  g.fillStyle = r; g.fillRect(0, 0, 4, 256);
  return c;
}

function shadowCanvas() {
  const c = document.createElement('canvas');
  c.width = c.height = 256;
  const g = c.getContext('2d');
  const r = g.createRadialGradient(128, 128, 60, 128, 128, 128);
  r.addColorStop(0, 'rgba(0,0,0,.5)'); r.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = r; g.fillRect(0, 0, 256, 256);
  return c;
}

function glowCanvas() {
  const c = document.createElement('canvas');
  c.width = c.height = 256;
  const g = c.getContext('2d');
  const r = g.createRadialGradient(128, 128, 8, 128, 128, 128);
  r.addColorStop(0, 'rgba(255,236,200,1)'); r.addColorStop(1, 'rgba(255,236,200,0)');
  g.fillStyle = r; g.fillRect(0, 0, 256, 256);
  return c;
}

export default function Corridor({ room, call, onFocus, onList, onUnsupported, renderPiece }) {
  const mount = useRef(null);
  const wrap = useRef(null);
  const api = useRef({});
  const callRef = useRef(call);
  callRef.current = call;
  const [sel, setSel] = useState(null);
  const [hover, setHover] = useState(null);
  const [near, setNear] = useState(0);
  const works = room.works;
  const items = useMemo(() => layout(works), [works]);
  const n = works.length;

  useEffect(() => { onFocus(sel === null ? null : works[sel].item); }, [sel]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    let disposed = false;
    let stop = () => {};
    (async () => {
      let THREE;
      try { THREE = await import('three'); } catch { onUnsupported(); return; }
      if (disposed) return;
      const el = mount.current;
      let renderer;
      try {
        renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
      } catch { onUnsupported(); return; }
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      const canvas = renderer.domElement;
      canvas.style.touchAction = 'none';
      el.appendChild(canvas);

      const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      const accent = new THREE.Color(room.brand.accent || '#6B5A3E');
      const T = THEMES[hallName(room)];
      const scene = new THREE.Scene();
      scene.background = new THREE.Color(T.bg);
      scene.fog = new THREE.Fog(T.bg, T.fog[0], T.fog[1]);
      const camera = new THREE.PerspectiveCamera(62, 1, 0.1, 80);
      camera.rotation.order = 'YXZ';

      const rows = Math.ceil(Math.max(n, 1) / 2);
      const lastS = 5 + (rows - 1) * SPACING;
      const sBack = -6, sEnd = lastS + 7, sStart = -2, sMax = lastS + 2.5;
      const R = Math.max(MIN_RADIUS, (sEnd - sBack) / MAX_SWEEP);   // constant curvature
      const aBack = sBack / R, aEnd = sEnd / R;
      const arcPoint = (a, off, y) => [-R + (R + off) * Math.cos(a), y, -(R + off) * Math.sin(a)];

      const disposables = [];
      const track = (o) => { disposables.push(o); return o; };
      const tex = (canvasEl, repeat) => {
        const t = track(new THREE.CanvasTexture(canvasEl));
        t.colorSpace = THREE.SRGBColorSpace;
        t.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
        if (repeat) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(...repeat); }
        return t;
      };
      const mat = (m) => track(m);
      // A strip swept along the arc between two (radial offset, height) edges.
      const ribbon = (offA, yA, offB, yB, uvU = 1, uvV = 1) => {
        const steps = Math.max(2, Math.ceil((aEnd - aBack) / 0.035));
        const pos = [], uv = [], idx = [];
        for (let i = 0; i <= steps; i += 1) {
          const a = aBack + ((aEnd - aBack) * i) / steps;
          pos.push(...arcPoint(a, offA, yA), ...arcPoint(a, offB, yB));
          const u = (a - aBack) * R * uvU;
          uv.push(u, 0, u, uvV);
          if (i < steps) { const k = i * 2; idx.push(k, k + 1, k + 2, k + 1, k + 3, k + 2); }
        }
        const g = new THREE.BufferGeometry();
        g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
        g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
        g.setIndex(idx); g.computeVertexNormals();
        return track(g);
      };
      const both = { side: THREE.DoubleSide };

      // Hall
      const basic = (color, extra = {}) => mat(new THREE.MeshBasicMaterial({ color, ...both, ...extra }));
      const wash = (color, opacity) => basic(color, { map: fadeTex, transparent: true, opacity, blending: THREE.AdditiveBlending, depthWrite: false });
      const fadeTex = tex(fadeCanvas());
      const floorMat = mat(new THREE.MeshStandardMaterial({ color: T.floor, roughness: T.floorRough, metalness: T.floorMetal, ...both }));
      scene.add(new THREE.Mesh(ribbon(-HALF, 0, HALF, 0), floorMat));
      const wallMat = mat(new THREE.MeshLambertMaterial({ color: T.wall, ...both }));
      [-1, 1].forEach((sd) => scene.add(new THREE.Mesh(ribbon(sd * HALF, 0, sd * HALF, HALL_H), wallMat)));
      scene.add(new THREE.Mesh(ribbon(-HALF, HALL_H, HALF, HALL_H), mat(new THREE.MeshLambertMaterial({ color: T.ceiling, ...both }))));
      const capGeo = track(new THREE.PlaneGeometry(HALL_W, HALL_H));
      const endWall = new THREE.Mesh(capGeo, wallMat);
      endWall.position.set(...arcPoint(aEnd, 0, HALL_H / 2)); endWall.rotation.y = aEnd; scene.add(endWall);
      const backWall = new THREE.Mesh(capGeo, wallMat);
      backWall.position.set(...arcPoint(aBack, 0, HALL_H / 2)); backWall.rotation.y = aBack + Math.PI; scene.add(backWall);

      if (T.well) {            // sculpted ceiling: a luminous recess down the middle, lowered soffit either side
        const DROP = 0.3, SLOT = 0.95;
        const soffitMat = mat(new THREE.MeshLambertMaterial({ color: T.ceiling, ...both }));
        scene.add(new THREE.Mesh(ribbon(-SLOT, HALL_H - 0.01, SLOT, HALL_H - 0.01), basic(0xfff7e8)));
        [-1, 1].forEach((sd) => {
          scene.add(new THREE.Mesh(ribbon(sd * SLOT, HALL_H - DROP, sd * HALF, HALL_H - DROP), soffitMat));
          scene.add(new THREE.Mesh(ribbon(sd * SLOT, HALL_H - DROP, sd * SLOT, HALL_H), soffitMat));
        });
        // recessed downlights set into the soffits: a dark rim, a bright lens and a soft pool of light
        const lensGeo = track(new THREE.CircleGeometry(0.1, 28));
        const rimGeo = track(new THREE.RingGeometry(0.1, 0.15, 28));
        const poolGeo = track(new THREE.PlaneGeometry(1.1, 1.1));
        const lensMat = basic(0xfffaf0);
        const rimMat = basic(0x77736b);
        const poolMat = basic(0xffe6bd, { map: tex(glowCanvas()), transparent: true, opacity: 0.4, blending: THREE.AdditiveBlending, depthWrite: false });
        const spotY = HALL_H - DROP - 0.006;
        for (let r = 0; r < rows; r += 1) {
          [-1.3, 1.3].forEach((k) => [-1, 1].forEach((sd) => {
            const at = arcPoint((5 + r * SPACING + k) / R, sd * (SLOT + (HALF - SLOT) / 2), spotY);
            [[poolGeo, poolMat, 0], [rimGeo, rimMat, 0.002], [lensGeo, lensMat, 0.004]].forEach(([geo, m, lift]) => {
              const d = new THREE.Mesh(geo, m);
              d.rotation.x = Math.PI / 2; d.position.set(at[0], at[1] - lift, at[2]); scene.add(d);
            });
          }));
        }
      }
      if (T.base !== null) {   // brushed-metal skirting
        const baseMat = mat(new THREE.MeshStandardMaterial({ color: T.base, roughness: 0.4, metalness: 0.6, ...both }));
        [-1, 1].forEach((sd) => scene.add(new THREE.Mesh(ribbon(sd * (HALF - 0.01), 0, sd * (HALF - 0.01), 0.12), baseMat)));
      }
      if (T.cove) {            // warm light running along the top of both walls, washing down the plaster
        const coveMat = basic(T.cove);
        const washMat = wash(T.cove, 0.5);
        [-1, 1].forEach((sd) => {
          scene.add(new THREE.Mesh(ribbon(sd * (HALF - 0.03), HALL_H - 0.5, sd * (HALF - 0.03), HALL_H - 0.44), coveMat));
          scene.add(new THREE.Mesh(ribbon(sd * (HALF - 0.008), HALL_H - 0.46, sd * (HALF - 0.008), HALL_H - 1.9), washMat));
        });
      }
      if (T.led) {             // a thin line of light at the foot of each wall, glowing onto the floor
        const ledMat = basic(0xffffff);
        const floorGlow = wash(0xffffff, 0.35);
        [-1, 1].forEach((sd) => {
          scene.add(new THREE.Mesh(ribbon(sd * (HALF - 0.03), 0.03, sd * (HALF - 0.03), 0.075), ledMat));
          scene.add(new THREE.Mesh(ribbon(sd * (HALF - 0.04), 0.012, sd * (HALF - 1.0), 0.012), floorGlow));
        });
      }
      if (T.discs) {           // round ceiling lights, one above each pair of works
        const discGeo = track(new THREE.CylinderGeometry(0.34, 0.34, 0.05, 32));
        const discMat = basic(0xffffff);
        for (let r = 0; r < rows; r += 1) {
          const disc = new THREE.Mesh(discGeo, discMat);
          disc.position.set(...arcPoint((5 + r * SPACING) / R, 0, HALL_H - 0.03)); scene.add(disc);
        }
      }
      scene.add(new THREE.HemisphereLight(T.hemi[0], T.hemi[1], T.hemi[2]));
      const lamp = new THREE.PointLight(T.lamp[0], T.lamp[1], 16, 2);
      scene.add(lamp);

      // Works
      const glowTex = tex(glowCanvas());
      const frameMat = mat(new THREE.MeshStandardMaterial({ color: T.frame, roughness: 0.5, metalness: T.frameMetal }));
      const passeMat = mat(new THREE.MeshLambertMaterial({ color: T.mat }));
      const frameHot = mat(new THREE.MeshStandardMaterial({ color: accent, roughness: 0.5, metalness: 0.2 }));
      const shadowMat = mat(new THREE.MeshBasicMaterial({ map: tex(shadowCanvas()), transparent: true, opacity: 0.55, depthWrite: false }));
      const glowMat = mat(new THREE.MeshBasicMaterial({ map: glowTex, transparent: true, opacity: T.glow, blending: THREE.AdditiveBlending, depthWrite: false }));
      const pickables = [];
      const nodes = items.map((it) => {
        const a = it.s / R;
        const g = new THREE.Group();
        g.position.set(...arcPoint(a, it.side * HALF, ART_Y));
        g.rotation.y = (it.side < 0 ? Math.PI / 2 : -Math.PI / 2) + a;   // faces the middle of the hall
        const glow = new THREE.Mesh(track(new THREE.PlaneGeometry(it.aw + 2.6, it.ah + 2.4)), glowMat);
        glow.position.z = 0.01; g.add(glow);
        const shadow = new THREE.Mesh(track(new THREE.PlaneGeometry(it.aw + 1.5, it.ah + 1.5)), shadowMat);
        shadow.position.z = 0.02; g.add(shadow);
        const edge = (T.matW + T.frameW) * 2;
        const frame = new THREE.Mesh(track(new THREE.BoxGeometry(it.aw + edge, it.ah + edge, 0.07)), frameMat);
        frame.position.z = 0.06; g.add(frame);
        const passe = new THREE.Mesh(track(new THREE.PlaneGeometry(it.aw + T.matW * 2, it.ah + T.matW * 2)), passeMat);
        passe.position.z = 0.098; g.add(passe);
        const artMat = mat(new THREE.MeshBasicMaterial({ color: 0xaaa497 }));
        const art = new THREE.Mesh(track(new THREE.PlaneGeometry(it.aw, it.ah)), artMat);
        art.position.z = 0.102; art.userData.index = it.i; g.add(art); pickables.push(art);
        const pq = new THREE.Mesh(track(new THREE.PlaneGeometry(0.95, 0.3)), mat(new THREE.MeshBasicMaterial({ map: tex(plaqueCanvas(it.w)) })));
        pq.position.set(0, -(it.ah / 2) - 0.3, 0.03); g.add(pq);
        scene.add(g);
        return { art, artMat, frame, loaded: false };
      });

      // Textures come only from the signed-in room API, one image per work, nearest first.
      const ensure = (i) => {
        const node = nodes[i], img = items[i]?.w.images[0];
        if (!node || node.loaded || !img) return;
        node.loaded = true;
        callRef.current(`room/images/${img.id}/`, { blob: true }).then((blob) => {
          if (disposed) return;
          const url = URL.createObjectURL(blob);
          new THREE.TextureLoader().load(url, (t) => {
            URL.revokeObjectURL(url);
            if (disposed) { t.dispose(); return; }
            t.colorSpace = THREE.SRGBColorSpace;
            t.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
            disposables.push(t);
            node.artMat.map = t; node.artMat.color.set(0xffffff); node.artMat.needsUpdate = true;
          }, undefined, () => URL.revokeObjectURL(url));
        }).catch(() => { node.loaded = false; });
      };
      const loadAround = (at) => {
        items.forEach((it) => { if (Math.abs(it.s - at) < SPACING * (LOOK_AHEAD_ROWS + 1.2)) ensure(it.i); });
      };

      // Navigation state
      const nav = { x: 0, z: sStart, yaw: 0, pitch: 0, tx: 0, tz: sStart, tyaw: 0, tpitch: 0, dragYaw: 0, lookX: 0, lookY: 0, shiftX: 0, shiftY: 0, tShiftX: 0, tShiftY: 0 };
      let open = null, hot = null, nearIdx = 0, size = { w: 1, h: 1 };
      const pointer = { x: 0, y: 0, inside: false, moved: false };
      const clampZ = (v) => Math.max(sStart, Math.min(sMax, v));   // along the arc
      const nearest = () => items.reduce((b, it) => (Math.abs(it.s - nav.tz) < Math.abs(items[b].s - nav.tz) ? it.i : b), 0);

      const doClose = () => {
        open = null; setSel(null);
        nav.tx = 0; nav.tyaw = 0; nav.tpitch = 0; nav.tShiftX = 0; nav.tShiftY = 0;
      };
      const doSelect = (i) => {
        const it = items[i]; if (!it) return;
        open = i; setSel(i); nearIdx = i; setNear(i);
        nav.tz = it.s; nav.tx = it.side * (HALF - FACE_DIST); nav.tyaw = it.side < 0 ? Math.PI / 2 : -Math.PI / 2; nav.tpitch = 0.04;
        const sheet = size.w < 900 && size.h > size.w;   // portrait phones: details slide up from the bottom
        nav.tShiftX = sheet ? 0 : size.w * 0.21; nav.tShiftY = sheet ? size.h * 0.27 : 0;
        loadAround(it.s);
      };
      const doGoTo = (i) => {
        const it = items[i]; if (!it) return;
        nearIdx = i; setNear(i);
        nav.tz = it.s;
        if (open === null) { nav.tx = 0; nav.tyaw = 0; }
        loadAround(it.s);
      };
      const step = (d) => {
        const next = Math.max(0, Math.min(n - 1, (open ?? nearIdx) + d));
        if (open !== null) doSelect(next); else doGoTo(next);
      };
      api.current = { select: doSelect, close: doClose, goTo: doGoTo, next: () => step(1), prev: () => step(-1) };

      // Input
      const ray = new THREE.Raycaster();
      const ndc = new THREE.Vector2();
      const pick = (cx, cy) => {
        const r = canvas.getBoundingClientRect();
        ndc.set(((cx - r.left) / r.width) * 2 - 1, -((cy - r.top) / r.height) * 2 + 1);
        ray.setFromCamera(ndc, camera);
        const hit = ray.intersectObjects(pickables, false)[0];
        return hit ? hit.object.userData.index : null;
      };
      let down = null;
      const onDown = (e) => { canvas.setPointerCapture?.(e.pointerId); down = { x: e.clientX, y: e.clientY, t: Date.now(), px: e.clientX, py: e.clientY, drag: false }; };
      const onMove = (e) => {
        const r = canvas.getBoundingClientRect();
        pointer.x = ((e.clientX - r.left) / r.width) * 2 - 1; pointer.y = -((e.clientY - r.top) / r.height) * 2 + 1;
        pointer.cx = e.clientX; pointer.cy = e.clientY; pointer.inside = true; pointer.moved = true;
        if (!down) return;
        if (!down.drag && Math.hypot(e.clientX - down.x, e.clientY - down.y) > 6) down.drag = true;
        if (down.drag && open === null) {
          nav.tz = clampZ(nav.tz - (e.clientY - down.py) * 0.03);
          nav.dragYaw = Math.max(-0.9, Math.min(0.9, nav.dragYaw + (e.clientX - down.px) * 0.004));
        }
        down.px = e.clientX; down.py = e.clientY;
      };
      const onUp = (e) => {
        if (down && !down.drag && Date.now() - down.t < 600) {
          const i = pick(e.clientX, e.clientY);
          if (i !== null) doSelect(i);
        }
        down = null; nav.dragYaw = 0;
      };
      const onLeave = () => { pointer.inside = false; };
      const onWheel = (e) => {
        e.preventDefault();
        if (open !== null) return;
        const unit = e.deltaMode === 1 ? 32 : 1;
        nav.tz = clampZ(nav.tz + e.deltaY * unit * 0.012);
      };
      canvas.addEventListener('pointerdown', onDown);
      canvas.addEventListener('pointermove', onMove);
      canvas.addEventListener('pointerup', onUp);
      canvas.addEventListener('pointercancel', onUp);
      canvas.addEventListener('pointerleave', onLeave);
      canvas.addEventListener('wheel', onWheel, { passive: false });
      const onLost = (e) => { e.preventDefault(); onUnsupported(); };
      canvas.addEventListener('webglcontextlost', onLost);

      const onKey = (e) => {
        if (e.target.closest?.('input, textarea, select')) return;
        const k = e.key;
        if (k === 'ArrowUp' || k === 'w') { if (open === null) nav.tz = clampZ(nav.tz + 1.4); }
        else if (k === 'ArrowDown' || k === 's') { if (open === null) nav.tz = clampZ(nav.tz - 1.4); }
        else if (k === 'ArrowRight') step(1);
        else if (k === 'ArrowLeft') step(-1);
        else if ((k === 'Enter' || k === ' ') && open === null && e.target === wrap.current) doSelect(nearIdx);
        else if (k === 'Escape') doClose();
        else return;
        e.preventDefault();
      };
      wrap.current.addEventListener('keydown', onKey);

      const resize = () => {
        const w = el.clientWidth || 1, h = el.clientHeight || 1;
        size = { w, h };
        renderer.setSize(w, h, false);
        canvas.style.width = '100%'; canvas.style.height = '100%';
        camera.aspect = w / h;
        camera.fov = w / h < 0.8 ? 84 : 62;      // a taller view on portrait screens so a whole work fits
        camera.updateProjectionMatrix();
        if (open !== null) doSelect(open);
      };
      const ro = new ResizeObserver(resize);
      ro.observe(el);
      resize();
      loadAround(sStart);

      // Loop
      const clock = new THREE.Clock();
      let frame = 0;
      renderer.setAnimationLoop(() => {
        const dt = Math.min(clock.getDelta(), 0.1);
        const k = reduce ? 1 : 1 - Math.pow(0.0015, dt);
        const looking = open === null && pointer.inside && !down;
        nav.lookX += (((looking ? -pointer.x * 0.06 : 0) - nav.lookX)) * k;
        nav.lookY += (((looking ? pointer.y * 0.02 : 0) - nav.lookY)) * k;
        nav.dragYaw += (0 - nav.dragYaw) * (down && down.drag ? 0 : k * 0.5);
        nav.x += (nav.tx - nav.x) * k; nav.z += (nav.tz - nav.z) * k;
        nav.yaw += (nav.tyaw - nav.yaw) * k; nav.pitch += (nav.tpitch - nav.pitch) * k;
        nav.shiftX += (nav.tShiftX - nav.shiftX) * k; nav.shiftY += (nav.tShiftY - nav.shiftY) * k;
        const heading = nav.z / R;               // the hall turns as you walk
        camera.position.set(...arcPoint(heading, nav.x, EYE));
        camera.rotation.set(nav.pitch + nav.lookY, heading + nav.yaw + nav.lookX + nav.dragYaw, 0);
        if (Math.abs(nav.shiftX) > 0.5 || Math.abs(nav.shiftY) > 0.5 || nav.tShiftX || nav.tShiftY) {
          camera.setViewOffset(size.w, size.h, nav.shiftX, nav.shiftY, size.w, size.h);
        } else if (camera.view && camera.view.enabled) camera.clearViewOffset();
        lamp.position.set(...arcPoint((nav.z + 1.2) / R, 0, HALL_H - 0.9));

        frame += 1;
        if (frame % 15 === 0) {
          const idx = open ?? nearest();
          if (idx !== nearIdx && open === null) { nearIdx = idx; setNear(idx); }
          loadAround(nav.z);
        }
        if (looking && pointer.moved) {
          pointer.moved = false;
          const h = pick(pointer.cx, pointer.cy);
          if (h !== hot) {
            if (hot !== null) nodes[hot].frame.material = frameMat;
            hot = h;
            if (hot !== null) nodes[hot].frame.material = frameHot;
            canvas.style.cursor = hot !== null ? 'pointer' : 'grab';
            setHover(hot);
          }
        }
        renderer.render(scene, camera);
      });

      stop = () => {
        renderer.setAnimationLoop(null);
        ro.disconnect();
        canvas.removeEventListener('pointerdown', onDown);
        canvas.removeEventListener('pointermove', onMove);
        canvas.removeEventListener('pointerup', onUp);
        canvas.removeEventListener('pointercancel', onUp);
        canvas.removeEventListener('pointerleave', onLeave);
        canvas.removeEventListener('wheel', onWheel);
        canvas.removeEventListener('webglcontextlost', onLost);
        wrap.current?.removeEventListener('keydown', onKey);
        disposables.forEach((d) => d.dispose?.());
        renderer.dispose();
        renderer.forceContextLoss?.();
        canvas.remove();
      };
      // A window.__corridor handle is not exposed: nothing outside this component can steer the camera.
    })();
    return () => { disposed = true; stop(); };
  }, [items, room.hall_style]); // eslint-disable-line react-hooks/exhaustive-deps

  const current = sel ?? near;
  const w = works[current];

  return (
    <div className={`cor cor--${hallName(room)}`} ref={wrap} tabIndex={0} style={{ '--accent': room.brand.accent }} aria-label={`Gallery: ${room.title}`}>
      <div className="cor-canvas" ref={mount} aria-hidden="true" />
      <header className="cor-head">
        <p className="brand">{room.brand.name}</p>
        <h1>{room.title}</h1>
        <p className="muted">Prepared for {room.prepared_for} · Until {day(room.expires_at)}</p>
      </header>
      <div className="cor-tools"><button type="button" className="linkish" onClick={onList}>List view</button></div>

      {sel === null && (
        <div className="cor-bottom">
          {hover !== null
            ? <p className="cor-read"><strong>{works[hover].artist_name}</strong> <em>{works[hover].title}</em></p>
            : <p className="cor-hint">Scroll, drag or use the arrow keys to walk. Select a work to see it.</p>}
        </div>
      )}
      <nav className="cor-nav" aria-label="Move between works">
        <button type="button" onClick={() => api.current.prev?.()} disabled={current === 0} aria-label="Previous work">‹</button>
        <span>{current + 1} / {n}</span>
        <button type="button" onClick={() => api.current.next?.()} disabled={current === n - 1} aria-label="Next work">›</button>
        {sel === null && w && <button type="button" className="cor-open" onClick={() => api.current.select?.(current)}>View this work</button>}
      </nav>

      <ul className="sr-only">
        {works.map((x, i) => <li key={x.item}><button type="button" onClick={() => api.current.select?.(i)}>{x.artist_name}, {x.title}</button></li>)}
      </ul>

      {sel !== null && (
        <aside className="cor-panel" role="dialog" aria-label={`${works[sel].artist_name}, ${works[sel].title}`}>
          <button type="button" className="cor-close" onClick={() => api.current.close?.()} aria-label="Back to the gallery" autoFocus>← Back to the gallery</button>
          {renderPiece(works[sel], sel)}
        </aside>
      )}
      <p className="cor-foot">
        {room.brand.contact ? `${room.brand.contact} · ` : ''}Confidential. {room.brand.name} can see when you visit and which works you open. Images carry your mark.
      </p>
    </div>
  );
}