import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const canvas = document.getElementById("globe-canvas");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x08060c);

const camera = new THREE.PerspectiveCamera(40, 1, 0.05, 50);
// Align sphere UV (equirectangular) cleanly with our geographic formula:
// Standard Three.js SphereGeometry puts lon=-180..+180 around Y; rotating Y by -90 deg aligns +Z = Prime Meridian.
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
controls.dampingFactor = 0.055;
controls.enablePan = false;
controls.minDistance = 1.18;
controls.maxDistance = 4.2;
controls.rotateSpeed = 0.65;
controls.zoomSpeed = 0.8;
controls.autoRotate = true;
controls.autoRotateSpeed = 0.45;

function latLonToVec3(latDeg, lonDeg, radius = 1.0) {
  const lat = THREE.MathUtils.degToRad(latDeg);
  const lon = THREE.MathUtils.degToRad(lonDeg);
  const clat = Math.cos(lat);
  return new THREE.Vector3(
    radius * clat * Math.sin(lon),
    radius * Math.sin(lat),
    radius * clat * Math.cos(lon)
  );
}

// Start looking nicely at India / Eurasia
camera.position.copy(latLonToVec3(20, 76, 2.75));
controls.target.set(0, 0, 0);
controls.update();

// Load Python-generated HarfBuzz multilingual atlases
const texLoader = new THREE.TextureLoader();
const loadTex = (url) => {
  const tex = texLoader.load(url);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  tex.wrapS = THREE.ClampToEdgeWrapping;
  tex.wrapT = THREE.ClampToEdgeWrapping;
  return tex;
};

const worldAtlas = loadTex("../cache/world_atlas_4096x2048.png");
const indiaDetail = loadTex("../cache/india_detail_2048x2048.png");
const europeDetail = loadTex("../cache/europe_detail_2048x1024.png");
const americasDetail = loadTex("../cache/americas_detail_2048x1024.png");
const worldMask = texLoader.load("../cache/world_land_mask.png");

// Custom GLSL shader combining high-DPI regional overlays, ocean cyan stipples, and rose Fresnel glow
const globeUniforms = {
  uWorld: { value: worldAtlas },
  uIndia: { value: indiaDetail },
  uEurope: { value: europeDetail },
  uAmericas: { value: americasDetail },
  uMask: { value: worldMask },
  uTime: { value: 0 },
  uReveal: { value: 1.0 },
  uDetailBlend: { value: 0.0 },
  uLightDir: { value: new THREE.Vector3(0.38, 0.55, 0.74).normalize() },
};

const globeMat = new THREE.ShaderMaterial({
  uniforms: globeUniforms,
  vertexShader: `
    varying vec2 vUv;
    varying vec3 vNormalW;
    varying vec3 vPosW;
    varying vec3 vLocalPos;
    void main() {
      vUv = uv;
      vLocalPos = position;
      vec4 wp = modelMatrix * vec4(position, 1.0);
      vPosW = wp.xyz;
      vNormalW = normalize(mat3(modelMatrix) * normal);
      gl_Position = projectionMatrix * viewMatrix * wp;
    }
  `,
  fragmentShader: `
    uniform sampler2D uWorld;
    uniform sampler2D uIndia;
    uniform sampler2D uEurope;
    uniform sampler2D uAmericas;
    uniform sampler2D uMask;
    uniform float uTime;
    uniform float uReveal;
    uniform float uDetailBlend;
    uniform vec3 uLightDir;

    varying vec2 vUv;
    varying vec3 vNormalW;
    varying vec3 vPosW;
    varying vec3 vLocalPos;

    vec3 sampleRegion(vec2 lonLat, float lon0, float lon1, float lat0, float lat1, sampler2D tex, out float inside) {
      float u = (lonLat.x - lon0) / (lon1 - lon0);
      float v = (lonLat.y - lat0) / (lat1 - lat0);
      inside = step(0.0, u) * step(u, 1.0) * step(0.0, v) * step(v, 1.0);
      return texture2D(tex, clamp(vec2(u, v), 0.001, 0.999)).rgb;
    }

    void main() {
      // Derive exact lat/lon directly from normalized local sphere point so texture seams match our projection 1:1
      vec3 p = normalize(vLocalPos);
      float latDeg = degrees(asin(clamp(p.y, -1.0, 1.0)));
      float lonDeg = degrees(atan(p.x, p.z));
      vec2 worldUv = vec2((lonDeg + 180.0) / 360.0, (latDeg + 90.0) / 180.0);

      vec3 worldRgb = texture2D(uWorld, worldUv).rgb;
      float isLand = texture2D(uMask, worldUv).r;

      if (uDetailBlend > 0.01) {
        float inInd;
        vec3 indRgb = sampleRegion(vec2(lonDeg, latDeg), 67.0, 97.0, 6.0, 36.0, uIndia, inInd);
        worldRgb = mix(worldRgb, indRgb, inInd * uDetailBlend);

        float inEur;
        vec3 eurRgb = sampleRegion(vec2(lonDeg, latDeg), -12.0, 34.0, 35.0, 68.0, uEurope, inEur);
        worldRgb = mix(worldRgb, eurRgb, inEur * uDetailBlend);

        float inAm;
        vec3 amRgb = sampleRegion(vec2(lonDeg, latDeg), -126.0, -64.0, 14.0, 52.0, uAmericas, inAm);
        worldRgb = mix(worldRgb, amRgb, inAm * uDetailBlend);
      }

      vec3 V = normalize(cameraPosition - vPosW);
      vec3 N = normalize(vNormalW);
      float ndotv = clamp(dot(N, V), 0.0, 1.0);
      float fresnel = pow(1.0 - ndotv, 3.1);
      float shade = 0.56 + 0.52 * clamp(dot(N, uLightDir), 0.0, 1.0);

      // Dark midnight-plum oceans with animated cyan/teal stipples
      vec3 ocean = vec3(0.036, 0.024, 0.075) * shade;
      float stippleGrid = sin(lonDeg * 2.8 + uTime * 0.45) * cos(latDeg * 4.2) * sin((lonDeg + latDeg) * 5.1 - uTime * 0.25);
      float dots = clamp((stippleGrid - 0.83) * 8.0, 0.0, 1.0);
      ocean += dots * vec3(0.20, 0.53, 0.61) * shade * (1.0 - isLand);

      // Luminous rose word typography over continents
      float wordLuma = max(worldRgb.r, max(worldRgb.g, worldRgb.b));
      vec3 landCol = ocean + isLand * vec3(0.045, 0.016, 0.042) * shade;
      vec3 litWords = worldRgb * (1.28 * clamp(shade + 0.22, 0.72, 1.25));
      vec3 col = mix(landCol, litWords, smoothstep(0.04, 0.16, wordLuma) * uReveal);

      // Rose-magenta Fresnel atmosphere rim
      col += fresnel * vec3(1.0, 0.37, 0.63) * 0.90;
      gl_FragColor = vec4(col, 1.0);
    }
  `,
});

const globeMesh = new THREE.Mesh(new THREE.SphereGeometry(1.0, 128, 96), globeMat);
scene.add(globeMesh);

// Outer atmospheric glow shell
const atmoMat = new THREE.ShaderMaterial({
  side: THREE.BackSide,
  transparent: true,
  blending: THREE.AdditiveBlending,
  depthWrite: false,
  vertexShader: `
    varying vec3 vNormalW;
    varying vec3 vPosW;
    void main() {
      vec4 wp = modelMatrix * vec4(position, 1.0);
      vPosW = wp.xyz;
      vNormalW = normalize(mat3(modelMatrix) * normal);
      gl_Position = projectionMatrix * viewMatrix * wp;
    }
  `,
  fragmentShader: `
    varying vec3 vNormalW;
    varying vec3 vPosW;
    void main() {
      vec3 V = normalize(cameraPosition - vPosW);
      float rim = clamp(0.65 - dot(normalize(vNormalW), -V), 0.0, 1.0);
      float glow = pow(rim, 3.2) * 0.52;
      gl_FragColor = vec4(1.0, 0.32, 0.58, glow);
    }
  `,
});
scene.add(new THREE.Mesh(new THREE.SphereGeometry(1.09, 64, 48), atmoMat));

// Subtle deep-space background starfield
{
  const starGeo = new THREE.BufferGeometry();
  const count = 900;
  const pos = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) {
    const r = 8 + Math.random() * 14;
    const theta = Math.random() * Math.PI * 2;
    const phi = Math.acos(2 * Math.random() - 1);
    pos[i * 3] = r * Math.sin(phi) * Math.cos(theta);
    pos[i * 3 + 1] = r * Math.cos(phi);
    pos[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta);
  }
  starGeo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  scene.add(new THREE.Points(starGeo, new THREE.PointsMaterial({ color: 0xd8c4e8, size: 0.045, transparent: true, opacity: 0.65 })));
}

// Camera fly-to state & Cinema Tour
const PRESETS = {
  world: { lat: 20, lon: 76, dist: 2.75 },
  india: { lat: 19.5, lon: 77.0, dist: 1.38 },
  europe: { lat: 47.0, lon: 10.0, dist: 1.40 },
  americas: { lat: 26.0, lon: -99.0, dist: 1.44 },
};

let flyAnim = null;
let autoTour = false;
let tourTime = 0;
let languages = [];

function startFlyTo(presetKey) {
  const target = PRESETS[presetKey];
  if (!target) return;
  autoTour = false;
  document.getElementById("btn-tour").classList.remove("active");
  controls.autoRotate = presetKey === "world";
  flyAnim = {
    startPos: camera.position.clone(),
    endPos: latLonToVec3(target.lat, target.lon, target.dist),
    progress: 0,
    duration: 1.35,
  };
}

document.querySelectorAll("[data-preset]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-preset]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById("quote-overlay").classList.remove("visible");
    startFlyTo(btn.dataset.preset);
  });
});

document.getElementById("btn-tour").addEventListener("click", (e) => {
  autoTour = !autoTour;
  e.currentTarget.classList.toggle("active", autoTour);
  if (autoTour) {
    tourTime = 0;
    flyAnim = null;
    controls.autoRotate = false;
  } else {
    controls.autoRotate = true;
    document.getElementById("quote-overlay").classList.remove("visible");
  }
});

document.getElementById("btn-split").addEventListener("click", (e) => {
  const isSplit = document.body.classList.toggle("mode-split");
  document.body.classList.toggle("mode-explore", !isSplit);
  e.currentTarget.classList.toggle("active", isSplit);
  setTimeout(handleResize, 20);
});

// Load 189 languages.json for live Dev Split-Screen editor
fetch("../languages.json")
  .then((r) => r.json())
  .then((data) => {
    languages = data;
    renderEditorWindow(languages.length);
  })
  .catch(() => {});

function renderEditorWindow(activeCount) {
  const box = document.getElementById("code-stream");
  if (!box || !languages.length) return;
  const maxRows = 9;
  const end = Math.max(1, Math.min(languages.length, activeCount));
  const start = Math.max(0, end - maxRows + 1);
  let html = "";
  for (let i = start; i < end; i++) {
    const it = languages[i];
    const isLast = i === end - 1;
    html += `<div class="code-line"><span class="ln">${String(i + 2).padStart(3, " ")}</span><span class="p">{ "lang": </span><span class="k">"${it.lang}"</span><span class="p">, "n": </span><span class="n">${it.n}</span><span class="p">, "txt": </span><span class="s">"${it.text}"</span><span class="p"> },</span>${isLast ? '<span class="cursor-block"></span>' : ""}</div>`;
  }
  if (end === languages.length) {
    html += `<div class="code-line"><span class="ln">192</span><span class="cm">// 189 languages → 23,733 sentences → one world</span></div>`;
  }
  box.innerHTML = html;
  const posEl = document.getElementById("ed-cursor-pos");
  if (posEl) posEl.textContent = `Ln ${Math.min(192, end + 1)}, Col 48`;
}

function handleResize() {
  const wrap = document.getElementById("canvas-wrap");
  const w = Math.max(100, wrap.clientWidth);
  const h = Math.max(100, wrap.clientHeight);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  renderer.setSize(w, h, false);
}
window.addEventListener("resize", handleResize);
handleResize();

const clock = new THREE.Clock();
const TOUR_STOPS = [
  { t: 0.0, lat: 22, lon: -65, dist: 2.75, phase: "words" },
  { t: 4.5, lat: 26, lon: -100, dist: 1.42, phase: "fly-in" },
  { t: 8.5, lat: 47, lon: 10, dist: 1.38, phase: "fly-in" },
  { t: 12.5, lat: 19.5, lon: 77, dist: 1.36, phase: "fly-in" },
  { t: 17.5, lat: 16, lon: 76, dist: 2.82, phase: "quote" },
  { t: 22.0, lat: 16, lon: 110, dist: 2.82, phase: "quote" },
];

function animate() {
  requestAnimationFrame(animate);
  const dt = Math.min(0.05, clock.getDelta());
  globeUniforms.uTime.value += dt;

  if (flyAnim) {
    flyAnim.progress += dt / flyAnim.duration;
    const u = Math.min(1, flyAnim.progress);
    const eased = u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2;
    const dirA = flyAnim.startPos.clone().normalize();
    const dirB = flyAnim.endPos.clone().normalize();
    const dir = dirA.lerp(dirB, eased).normalize();
    const dist = THREE.MathUtils.lerp(flyAnim.startPos.length(), flyAnim.endPos.length(), eased);
    camera.position.copy(dir.multiplyScalar(dist));
    if (u >= 1) flyAnim = null;
  } else if (autoTour) {
    tourTime = (tourTime + dt) % 22.0;
    for (let i = 0; i < TOUR_STOPS.length - 1; i++) {
      const a = TOUR_STOPS[i];
      const b = TOUR_STOPS[i + 1];
      if (tourTime >= a.t && tourTime <= b.t) {
        const u = (tourTime - a.t) / (b.t - a.t);
        const eased = u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2;
        const pA = latLonToVec3(a.lat, a.lon, 1);
        const pB = latLonToVec3(b.lat, b.lon, 1);
        const dir = pA.lerp(pB, eased).normalize();
        const dist = THREE.MathUtils.lerp(a.dist, b.dist, eased);
        camera.position.copy(dir.multiplyScalar(dist));

        document.querySelectorAll(".phase").forEach((el) => el.classList.toggle("active", el.dataset.phase === a.phase));
        document.getElementById("quote-overlay").classList.toggle("visible", a.phase === "quote");
        document.getElementById("clock-readout").textContent = `00:${String(Math.floor(tourTime)).padStart(2, "0")} / 00:22`;
        if (languages.length) {
          const cnt = tourTime < 4.5 ? Math.max(1, Math.floor((tourTime / 4.5) * 189)) : 189;
          renderEditorWindow(cnt);
          document.getElementById("cnt-languages").textContent = String(cnt);
        }
        break;
      }
    }
  }

  controls.update();
  const camDist = camera.position.length();
  globeUniforms.uDetailBlend.value = THREE.MathUtils.clamp((2.25 - camDist) / 0.55, 0.0, 1.0);
  renderer.render(scene, camera);
}
animate();
