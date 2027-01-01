// model.glb を表示する。?sheet=1 で6方向の一覧、&wire=1 でワイヤー表示。準備できたら title が ok になる
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
const q = new URLSearchParams(location.search);
const r = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
r.setPixelRatio(Math.min(devicePixelRatio, 2)); document.body.append(r.domElement);
const s = new THREE.Scene(); s.background = new THREE.Color(0x5a5a5a); s.add(new THREE.HemisphereLight(0xffffff, 0xb8b0b8, 2.2));
const l = new THREE.DirectionalLight(0xffffff, 1.3); l.position.set(-.5, .8, 1); s.add(l);
new GLTFLoader().load('model.glb', g => {
  s.add(g.scene); const box = new THREE.Box3().setFromObject(g.scene), c = box.getCenter(new THREE.Vector3()), z = box.getSize(new THREE.Vector3()), h = Math.max(z.x, z.y, z.z) * .57;
  const wires = []; g.scene.traverse(o => { if (o.isMesh && o.name === 'Head') wires.push([o, new THREE.LineSegments(new THREE.WireframeGeometry(o.geometry), new THREE.LineBasicMaterial({ color: 0x222233 }))]); });
  for (const [o, w] of wires) { o.add(w); w.visible = !!q.get('wire'); }
  if (q.get('sheet')) {
    r.setPixelRatio(1); r.setSize(1500, 1000); r.setScissorTest(true);
    [[0, 0], [90, 0], [-35, 5], [40, -15], [180, 0], [-60, -35]].forEach(([a, e], i) => {
      a *= Math.PI / 180; e *= Math.PI / 180; const cam = new THREE.OrthographicCamera(-h, h, h, -h, .001, h * 20);
      cam.position.set(Math.sin(a) * Math.cos(e), Math.sin(e), Math.cos(a) * Math.cos(e)).multiplyScalar(h * 8).add(c); cam.lookAt(c);
      const x = i % 3 * 500, y = i < 3 ? 500 : 0; r.setViewport(x, y, 500, 500); r.setScissor(x, y, 500, 500); r.render(s, cam);
    });
    document.title = 'ok'; return;
  }
  const b = document.createElement('button'); b.id = 'b'; b.textContent = 'ワイヤー切替'; b.onclick = () => wires.forEach(([, w]) => { w.visible = !w.visible; }); document.body.append(b);
  const cam = new THREE.PerspectiveCamera(25, 1, h * .05, h * 50), o = new OrbitControls(cam, r.domElement); cam.position.set(-.33, .05, 1).multiplyScalar(h * 5.2).add(c); o.target.copy(c);
  const f = () => { r.setSize(innerWidth, innerHeight); cam.aspect = innerWidth / innerHeight; cam.updateProjectionMatrix(); }; onresize = f; f();
  r.setAnimationLoop(() => { o.update(); r.render(s, cam); }); document.title = 'ok';
});
