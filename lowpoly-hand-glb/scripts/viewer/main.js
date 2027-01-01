// model.glb と wire.json（四角形の辺）を表示する。?sheet=1 で左手の6方向、&zoom=1 で指の股の拡大、&wire=1 でワイヤー表示。準備できたら title が ok になる
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
const q = new URLSearchParams(location.search);
const r = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true }); document.body.append(r.domElement);
const s = new THREE.Scene(); s.background = new THREE.Color(0x404040); s.add(new THREE.HemisphereLight(0xffffff, 0xd8ccd0, 1.3));
const l = new THREE.DirectionalLight(0xffffff, 1.5); s.add(l, l.target);
Promise.all([new GLTFLoader().loadAsync('model.glb'), fetch('wire.json').then(x => x.json())]).then(([g, w]) => {
  s.add(g.scene); const wires = [];
  for (const [n, k] of [['Hand_L', 1], ['Hand_R', -1]]) {
    const o = g.scene.getObjectByName(n), b = new THREE.BufferGeometry(); b.setAttribute('position', new THREE.Float32BufferAttribute(w, 3));
    o.material = o.material.clone(); o.material.polygonOffset = true; o.material.polygonOffsetFactor = 1; o.material.polygonOffsetUnits = 1;
    const e = new THREE.LineSegments(b, new THREE.LineBasicMaterial({ color: 0x222233 })); e.scale.x = k; e.visible = !!q.get('wire'); o.add(e); wires.push(e);
  }
  const L = g.scene.getObjectByName('Hand_L'), R = g.scene.getObjectByName('Hand_R');
  const light = c => { l.position.copy(c.position).add(new THREE.Vector3(-.7, .8, 0).applyQuaternion(c.quaternion)); };
  if (q.get('sheet')) {
    r.setSize(1500, 1000); r.setScissorTest(true); R.visible = false; const Z = q.get('zoom'), box = new THREE.Box3().setFromObject(L), c = box.getCenter(new THREE.Vector3()), z = box.getSize(new THREE.Vector3()), h = Math.max(z.x, z.z) * (Z ? .27 : .58);
    [[[0, 1, 0], [1, 0, 0]], [[0, -1, 0], [1, 0, 0]], [[0, 0, 1], [0, 1, 0]], [[.55, .7, .5], [0, 1, 0]], [[.5, -.7, .6], [0, 1, 0]], [[1, .15, .1], [0, 1, 0]]].forEach(([d, u], i) => {
      const k = new THREE.OrthographicCamera(-h, h, h, -h, .001, 5); k.up.set(...u); k.position.set(...d).normalize().add(c); k.lookAt(c); k.updateMatrixWorld(); light(k); l.target.position.copy(c); l.target.updateMatrixWorld();
      const x = i % 3 * 500, y = i < 3 ? 500 : 0; r.setViewport(x, y, 500, 500); r.setScissor(x, y, 500, 500); r.render(s, k);
    }); document.title = 'ok'; return;
  }
  const b = document.createElement('button'); b.textContent = 'ワイヤー切替'; b.onclick = () => wires.forEach(e => e.visible = !e.visible); document.body.append(b);
  const k = new THREE.PerspectiveCamera(25, 1, .01, 10), o = new OrbitControls(k, r.domElement); const w0 = new THREE.Box3().setFromObject(g.scene).getSize(new THREE.Vector3()).x; k.position.set(0, .62, .6).multiplyScalar(w0 / .46);
  let fit = 1; const f = () => { r.setPixelRatio(Math.min(devicePixelRatio, 2)); r.setSize(innerWidth, innerHeight); k.aspect = innerWidth / innerHeight; const n = Math.max(1, 1.35 / k.aspect); k.position.sub(o.target).multiplyScalar(n / fit).add(o.target); fit = n; k.updateProjectionMatrix(); }; onresize = f; f();
  r.setAnimationLoop(() => { o.update(); light(k); r.render(s, k); }); document.title = 'ok';
});
