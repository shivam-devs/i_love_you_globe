import * as THREE from "three";

const W = 1440;
const H = 2560;
const FPS = 60;
const DURATION = 24.0;
const TOTAL_FRAMES = Math.round(DURATION * FPS); // 1440 frames

const VP_X = 36;
const VP_Y = 34;
const VP_W = 1368;
const VP_H = 1544;
const GL_X = 38;
const GL_Y = 116;
const GL_W = 1364;
const GL_H = 1380;

const outCanvas = document.getElementById("out-canvas");
const ctx = outCanvas.getContext("2d", { alpha: false });

const glCanvas = document.createElement("canvas");
glCanvas.width = GL_W;
glCanvas.height = GL_H;

const bloomCanvas = document.createElement("canvas");
bloomCanvas.width = 341;
bloomCanvas.height = 345;
const bloomCtx = bloomCanvas.getContext("2d", { alpha: false });

async function postLog(msg) {
  try {
    await fetch("/log", { method: "POST", body: String(msg) });
  } catch (_) {}
}

window.addEventListener("error", (e) => {
  postLog(`WINDOW_ERROR: ${e.message} (${e.filename}:${e.lineno})`);
});
window.addEventListener("unhandledrejection", (e) => {
  postLog(`PROMISE_ERROR: ${e.reason}`);
});

function clamp01(x) {
  return x < 0 ? 0 : x > 1 ? 1 : x;
}
function smoothstep(x) {
  const u = clamp01(x);
  return u * u * (3 - 2 * u);
}
function easeInOutCubic(x) {
  const u = clamp01(x);
  return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2;
}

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

// Smooth orbital & low-altitude grazing fly-in keyframes (0..24s)
const CAM_KEYS = [
  [0.0, 22.0, -75.0, 2.76, 0.0, 0.0, 0.0],
  [3.8, 20.0, -35.0, 2.68, 0.0, 0.0, 0.0],
  [7.5, 25.0, -96.0, 2.50, 22.0, -96.0, 0.28],
  [9.4, 28.5, -104.0, 1.38, 23.0, -96.0, 0.72],  // Americas: USA, Navajo, Mexico
  [11.4, 34.0, -90.0, 1.48, 32.0, -78.0, 0.65],
  [13.4, 47.0, 6.0, 1.36, 48.5, 13.0, 0.74],     // Western & Central Europe
  [15.4, 43.0, 20.0, 1.46, 39.0, 30.0, 0.66],
  [17.5, 19.5, 76.5, 1.35, 21.0, 79.0, 0.75],    // India state-by-state
  [19.4, 20.5, 82.0, 1.54, 16.0, 80.0, 0.60],
  [21.2, 16.0, 72.0, 2.86, -8.5, 72.0, 0.14],    // Pull-back above climax quote
  [24.0, 14.0, 105.0, 2.86, -8.5, 105.0, 0.14],
];

function evalCamera(t) {
  if (t <= CAM_KEYS[0][0]) return CAM_KEYS[0].slice(1);
  if (t >= CAM_KEYS[CAM_KEYS.length - 1][0]) return CAM_KEYS[CAM_KEYS.length - 1].slice(1);
  for (let i = 0; i < CAM_KEYS.length - 1; i++) {
    const a = CAM_KEYS[i];
    const b = CAM_KEYS[i + 1];
    if (t >= a[0] && t <= b[0]) {
      const u = easeInOutCubic((t - a[0]) / Math.max(1e-5, b[0] - a[0]));
      return a.slice(1).map((v, j) => v + (b[j + 1] - v) * u);
    }
  }
  return CAM_KEYS[CAM_KEYS.length - 1].slice(1);
}

function loadTextureAsync(loader, url, isMask = false, maxAniso = 8) {
  return new Promise((resolve, reject) => {
    loader.load(
      url,
      (tex) => {
        if (isMask) {
          tex.colorSpace = THREE.NoColorSpace;
          tex.minFilter = THREE.NearestFilter;
          tex.magFilter = THREE.NearestFilter;
          tex.generateMipmaps = false;
        } else {
          tex.colorSpace = THREE.SRGBColorSpace;
          tex.minFilter = THREE.LinearMipmapLinearFilter;
          tex.magFilter = THREE.LinearFilter;
          tex.anisotropy = maxAniso;
        }
        tex.wrapS = THREE.ClampToEdgeWrapping;
        tex.wrapT = THREE.ClampToEdgeWrapping;
        tex.needsUpdate = true;
        resolve(tex);
      },
      undefined,
      (err) => reject(new Error(`Failed loading ${url}: ${err}`))
    );
  });
}

function drawRoundedRect(c, x, y, w, h, r) {
  c.beginPath();
  c.roundRect(x, y, w, h, r);
}

function drawSceneUI(t, activeLangs, sentCount, languages, phaseIdx) {
  ctx.fillStyle = "#000000";
  ctx.fillRect(0, 0, W, H);

  // 1. Top macOS 3D Viewport Frame
  ctx.save();
  drawRoundedRect(ctx, VP_X, VP_Y, VP_W, VP_H, 32);
  ctx.fillStyle = "#0a0a0f";
  ctx.fill();
  ctx.clip();

  // Header bar (y=34..114)
  ctx.fillStyle = "#100e18";
  ctx.fillRect(VP_X, VP_Y, VP_W, 80);
  const dotColors = ["#ff5f56", "#ffbd2e", "#27c93f"];
  dotColors.forEach((col, i) => {
    ctx.beginPath();
    ctx.arc(VP_X + 46 + i * 38, VP_Y + 40, 12, 0, Math.PI * 2);
    ctx.fillStyle = col;
    ctx.fill();
  });

  ctx.font = '600 26px Consolas, monospace';
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillStyle = "#d8d1e8";
  ctx.fillText("i_love_you_globe — Three.js + Python", W / 2, VP_Y + 41);

  ctx.textAlign = "right";
  ctx.fillStyle = "#8d83ab";
  ctx.font = '500 23px Consolas, monospace';
  ctx.fillText("@shubham_bramhane16", VP_X + VP_W - 34, VP_Y + 41);

  ctx.strokeStyle = "#221f30";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(VP_X, VP_Y + 80);
  ctx.lineTo(VP_X + VP_W, VP_Y + 80);
  ctx.stroke();

  // Blit WebGL 3D Globe + fast downsampled additive bloom
  ctx.drawImage(glCanvas, GL_X, GL_Y, GL_W, GL_H);
  bloomCtx.drawImage(glCanvas, 0, 0, bloomCanvas.width, bloomCanvas.height);
  ctx.save();
  ctx.filter = "blur(6px)";
  ctx.globalCompositeOperation = "lighter";
  ctx.globalAlpha = 0.34;
  ctx.drawImage(bloomCanvas, GL_X, GL_Y, GL_W, GL_H);
  ctx.restore();

  // Top-left HUD tabular counters over subtle dark glass backing for fly-in legibility
  ctx.save();
  drawRoundedRect(ctx, 56, 134, 388, 236, 22);
  ctx.fillStyle = "rgba(8, 6, 14, 0.62)";
  ctx.fill();
  ctx.lineWidth = 1.5;
  ctx.strokeStyle = "rgba(96, 72, 108, 0.35)";
  ctx.stroke();

  ctx.shadowColor = "rgba(0,0,0,0.88)";
  ctx.shadowBlur = 14;
  ctx.textAlign = "left";
  ctx.textBaseline = "top";

  ctx.font = '500 26px Consolas, monospace';
  ctx.fillStyle = "#a399bf";
  ctx.fillText("sentences", 76, 150);

  ctx.font = '700 60px Consolas, monospace';
  ctx.fillStyle = "#f7f3ff";
  const sStr = sentCount.toLocaleString("en-US");
  ctx.fillText(sStr, 76, 182);
  const sW = ctx.measureText(sStr).width;
  ctx.font = '400 26px Consolas, monospace';
  ctx.fillStyle = "#8a80a6";
  ctx.fillText(" / 23,733", 76 + sW + 6, 208);

  ctx.font = '500 26px Consolas, monospace';
  ctx.fillStyle = "#a399bf";
  ctx.fillText("languages", 76, 266);

  ctx.font = '700 60px Consolas, monospace';
  ctx.fillStyle = "#f6b4d2";
  const lStr = String(activeLangs);
  ctx.fillText(lStr, 76, 298);
  const lW = ctx.measureText(lStr).width;
  ctx.font = '400 26px Consolas, monospace';
  ctx.fillStyle = "#8a80a6";
  ctx.fillText(" / 189", 76 + lW + 6, 324);
  ctx.restore();

  // Climax Quote Overlay (19.6s -> 24.0s)
  if (t >= 19.6) {
    const qu = smoothstep((t - 19.6) / 1.0);
    ctx.save();
    ctx.globalAlpha = qu;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.shadowColor = "rgba(0,0,0,0.92)";
    ctx.shadowBlur = 22;
    ctx.font = 'italic 54px Georgia, "Times New Roman", serif';
    ctx.fillStyle = "#faf5ff";
    ctx.fillText("Every country says it differently.", W / 2, 1218);
    ctx.fillText("Every heart means the same.", W / 2, 1286);

    if (t >= 20.6) {
      const cu = smoothstep((t - 20.6) / 0.6);
      ctx.globalAlpha = cu;
      const pw = 560;
      const ph = 86;
      const px = W / 2 - pw / 2;
      const py = 1354;
      drawRoundedRect(ctx, px, py, pw, ph, ph / 2);
      ctx.fillStyle = "#2f1122";
      ctx.fill();
      ctx.lineWidth = 4;
      ctx.strokeStyle = "#ff4b72";
      ctx.stroke();

      ctx.font = '700 34px "Segoe UI", system-ui, sans-serif';
      ctx.fillStyle = "#ffe5f0";
      ctx.fillText('Comment "CODE"  ♥', W / 2, py + ph / 2 + 1);
    }
    ctx.restore();
  }

  // Bottom viewport status bar (y=1498..1578)
  const sbY = VP_Y + VP_H - 80;
  ctx.fillStyle = "#0e0c16";
  ctx.fillRect(VP_X, sbY, VP_W, 80);
  ctx.strokeStyle = "#221f30";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(VP_X, sbY);
  ctx.lineTo(VP_X + VP_W, sbY);
  ctx.stroke();

  const phases = ["land", "words", "fly-in", "quote"];
  let pxCur = VP_X + 46;
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  phases.forEach((pName, idx) => {
    const active = idx === phaseIdx;
    ctx.beginPath();
    ctx.arc(pxCur, sbY + 40, 10, 0, Math.PI * 2);
    ctx.fillStyle = active ? "#ff4b72" : "#4b4362";
    ctx.fill();
    ctx.font = active ? '700 27px Consolas, monospace' : '500 27px Consolas, monospace';
    ctx.fillStyle = active ? "#f6f0ff" : "#786e94";
    ctx.fillText(pName, pxCur + 22, sbY + 41);
    pxCur += ctx.measureText(pName).width + 78;
  });

  ctx.textAlign = "right";
  ctx.font = '500 27px Consolas, monospace';
  ctx.fillStyle = "#9c92b8";
  const secStr = String(Math.floor(t)).padStart(2, "0");
  ctx.fillText(`00:${secStr} / 00:24`, VP_X + VP_W - 34, sbY + 41);
  ctx.restore();

  // Viewport rounded border
  drawRoundedRect(ctx, VP_X, VP_Y, VP_W, VP_H, 32);
  ctx.strokeStyle = "#242133";
  ctx.lineWidth = 3;
  ctx.stroke();

  // 2. Middle Viral Hook Text (y=1610..1756)
  ctx.save();
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.font = '700 50px "Segoe UI", system-ui, sans-serif';
  ctx.fillStyle = "#f7f5fc";
  ctx.fillText('pov: i wrote "i love you" 23,733 times...', W / 2, 1650);
  ctx.fillStyle = "#f6b4d2";
  ctx.fillText("and it became the world", W / 2, 1716);
  ctx.restore();

  // 3. Bottom VS Code Live Streaming Editor (y=1784..2524)
  const edX = 36;
  const edY = 1784;
  const edW = 1368;
  const edH = 740;
  ctx.save();
  drawRoundedRect(ctx, edX, edY, edW, edH, 32);
  ctx.fillStyle = "#0b0a11";
  ctx.fill();
  ctx.clip();

  // Editor Tab bar
  ctx.fillStyle = "#12101c";
  ctx.fillRect(edX, edY, edW, 74);
  const tabs = [
    ["languages.json", true],
    ["countries.geo.json", false],
    ["globe.js", false],
  ];
  let tx = edX + 36;
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  tabs.forEach(([tName, isAct]) => {
    ctx.font = isAct ? '700 27px Consolas, monospace' : '500 27px Consolas, monospace';
    ctx.fillStyle = isAct ? "#f4eefc" : "#766e92";
    ctx.fillText(tName, tx, edY + 37);
    const tw = ctx.measureText(tName).width;
    if (isAct) {
      ctx.fillStyle = "#ff4b72";
      ctx.fillRect(tx, edY + 69, tw, 5);
    }
    tx += tw + 64;
  });

  // Live streaming lines from languages.json synced with globe reveal
  const maxRows = 9;
  const endIdx = Math.max(1, Math.min(languages.length, activeLangs));
  const startIdx = Math.max(0, endIdx - maxRows + 1);
  let rowY = edY + 114;
  let lastCol = 48;

  for (let i = 0; i < maxRows; i++) {
    const idx = startIdx + i;
    if (idx < languages.length && idx < activeLangs) {
      const it = languages[idx];
      ctx.font = '500 25px Consolas, monospace';
      ctx.fillStyle = "#52496d";
      ctx.fillText(String(idx + 2).padStart(3, " "), edX + 26, rowY);

      let cx = edX + 104;
      const segs = [
        ['{ "lang": ', "#b6aecc", '500 26px Consolas, monospace'],
        [`"${it.lang}"`, "#f6d28b", '500 26px Consolas, monospace'],
        [', "n": ', "#b6aecc", '500 26px Consolas, monospace'],
        [String(it.n), "#9ae6c8", '500 26px Consolas, monospace'],
        [', "txt": ', "#b6aecc", '500 26px Consolas, monospace'],
        [`"${it.text}"`, "#f6b4d2", '500 26px "Segoe UI", "Nirmala UI", "Myanmar Text", "Microsoft YaHei", Consolas, sans-serif'],
        [" },", "#b6aecc", '500 26px Consolas, monospace'],
      ];
      for (const [str, col, fnt] of segs) {
        ctx.font = fnt;
        ctx.fillStyle = col;
        const maxAvail = edX + edW - 44 - cx;
        if (maxAvail <= 20) break;
        ctx.fillText(str, cx, rowY);
        cx += ctx.measureText(str).width;
      }
      lastCol = Math.max(18, Math.round((cx - (edX + 104)) / 14));

      if (idx === activeLangs - 1 && Math.floor(t * 6) % 2 === 0 && cx + 22 < edX + edW - 20) {
        ctx.fillStyle = "#ff4b72";
        ctx.fillRect(cx + 8, rowY - 16, 15, 32);
      }
    } else if (idx === 189 && activeLangs >= 189) {
      ctx.font = '500 25px Consolas, monospace';
      ctx.fillStyle = "#52496d";
      ctx.fillText("192", edX + 26, rowY);
      ctx.font = '500 26px Consolas, monospace';
      ctx.fillStyle = "#7c7294";
      ctx.fillText("// 189 languages -> 23,733 sentences -> one world", edX + 104, rowY);
      lastCol = 48;
    }
    rowY += 60;
  }

  // Editor bottom status bar
  const esbY = edY + edH - 64;
  ctx.fillStyle = "#0e0c16";
  ctx.fillRect(edX, esbY, edW, 64);
  ctx.strokeStyle = "#221f30";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(edX, esbY);
  ctx.lineTo(edX + edW, esbY);
  ctx.stroke();

  ctx.beginPath();
  ctx.arc(edX + 40, esbY + 32, 9, 0, Math.PI * 2);
  ctx.fillStyle = "#ff4b72";
  ctx.fill();
  ctx.font = '500 24px Consolas, monospace';
  ctx.fillStyle = "#aba1c7";
  ctx.fillText("live   JSON   UTF-8", edX + 64, esbY + 33);
  ctx.textAlign = "right";
  ctx.fillStyle = "#887eab";
  ctx.fillText(`Ln ${Math.min(192, activeLangs + 1)}, Col ${lastCol}`, edX + edW - 34, esbY + 33);
  ctx.restore();

  drawRoundedRect(ctx, edX, edY, edW, edH, 32);
  ctx.strokeStyle = "#242133";
  ctx.lineWidth = 3;
  ctx.stroke();
}

function canvasToPngBlob() {
  return new Promise((resolve) => outCanvas.toBlob(resolve, "image/png"));
}

async function main() {
  const params = new URLSearchParams(window.location.search);
  const mode = params.get("mode") || "check";
  await postLog(`Reel capture starting in mode=${mode}`);

  const renderer = new THREE.WebGLRenderer({
    canvas: glCanvas,
    antialias: true,
    preserveDrawingBuffer: true,
    powerPreference: "high-performance",
  });
  renderer.setPixelRatio(1);
  renderer.setSize(GL_W, GL_H, false);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x08060c);

  const camera = new THREE.PerspectiveCamera(40, GL_W / GL_H, 0.05, 50);

  const texLoader = new THREE.TextureLoader();
  const maxAniso = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  const [
    worldAtlas,
    indiaDetail,
    europeDetail,
    americasDetail,
    worldMask,
    worldLangId,
    indiaLangId,
    europeLangId,
    americasLangId,
    languages,
  ] = await Promise.all([
    loadTextureAsync(texLoader, "../cache/world_atlas_4096x2048.png", false, maxAniso),
    loadTextureAsync(texLoader, "../cache/india_detail_2048x2048.png", false, maxAniso),
    loadTextureAsync(texLoader, "../cache/europe_detail_2048x1024.png", false, maxAniso),
    loadTextureAsync(texLoader, "../cache/americas_detail_2048x1024.png", false, maxAniso),
    loadTextureAsync(texLoader, "../cache/world_land_mask.png", true, 1),
    loadTextureAsync(texLoader, "../cache/world_lang_id.png", true, 1),
    loadTextureAsync(texLoader, "../cache/india_detail_lang_id.png", true, 1),
    loadTextureAsync(texLoader, "../cache/europe_detail_lang_id.png", true, 1),
    loadTextureAsync(texLoader, "../cache/americas_detail_lang_id.png", true, 1),
    fetch("../languages.json").then((r) => r.json()),
  ]);

  const cumSentences = [];
  let acc = 0;
  for (const x of languages) {
    acc += x.n;
    cumSentences.push(acc);
  }

  const uniforms = {
    uWorld: { value: worldAtlas },
    uIndia: { value: indiaDetail },
    uEurope: { value: europeDetail },
    uAmericas: { value: americasDetail },
    uMask: { value: worldMask },
    uWorldLang: { value: worldLangId },
    uIndiaLang: { value: indiaLangId },
    uEuropeLang: { value: europeLangId },
    uAmericasLang: { value: americasLangId },
    uTime: { value: 0 },
    uActiveLangs: { value: 189 },
    uLandReveal: { value: 1 },
    uDetailBlend: { value: 0 },
    uLightDir: { value: new THREE.Vector3(0.38, 0.55, 0.74).normalize() },
  };

  const globeMat = new THREE.ShaderMaterial({
    uniforms,
    vertexShader: `
      varying vec3 vNormalW;
      varying vec3 vPosW;
      varying vec3 vLocalPos;
      void main() {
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
      uniform sampler2D uWorldLang;
      uniform sampler2D uIndiaLang;
      uniform sampler2D uEuropeLang;
      uniform sampler2D uAmericasLang;
      uniform float uTime;
      uniform float uActiveLangs;
      uniform float uLandReveal;
      uniform float uDetailBlend;
      uniform vec3 uLightDir;

      varying vec3 vNormalW;
      varying vec3 vPosW;
      varying vec3 vLocalPos;

      vec3 sampleReg(vec2 lonLat, float lon0, float lon1, float lat0, float lat1, sampler2D colTex, sampler2D lidTex, out float inside, out float lidVal) {
        float u = (lonLat.x - lon0) / (lon1 - lon0);
        float v = (lonLat.y - lat0) / (lat1 - lat0);
        inside = step(0.0, u) * step(u, 1.0) * step(0.0, v) * step(v, 1.0);
        vec2 ruv = clamp(vec2(u, v), 0.0005, 0.9995);
        lidVal = floor(texture2D(lidTex, ruv).r * 255.0 + 0.5);
        return texture2D(colTex, ruv).rgb;
      }

      void main() {
        vec3 p = normalize(vLocalPos);
        float latDeg = degrees(asin(clamp(p.y, -1.0, 1.0)));
        float lonDeg = degrees(atan(p.x, p.z));
        vec2 worldUv = vec2((lonDeg + 180.0) / 360.0, (latDeg + 90.0) / 180.0);

        vec3 wordRgb = texture2D(uWorld, worldUv).rgb;
        float isLand = texture2D(uMask, worldUv).r;
        float langId = floor(texture2D(uWorldLang, worldUv).r * 255.0 + 0.5);

        if (uDetailBlend > 0.01) {
          float inInd, lidInd;
          vec3 rgbInd = sampleReg(vec2(lonDeg, latDeg), 67.0, 97.0, 6.0, 36.0, uIndia, uIndiaLang, inInd, lidInd);
          wordRgb = mix(wordRgb, rgbInd, inInd * uDetailBlend);
          if (inInd > 0.5 && uDetailBlend > 0.45) langId = lidInd;

          float inEur, lidEur;
          vec3 rgbEur = sampleReg(vec2(lonDeg, latDeg), -12.0, 34.0, 35.0, 68.0, uEurope, uEuropeLang, inEur, lidEur);
          wordRgb = mix(wordRgb, rgbEur, inEur * uDetailBlend);
          if (inEur > 0.5 && uDetailBlend > 0.45) langId = lidEur;

          float inAm, lidAm;
          vec3 rgbAm = sampleReg(vec2(lonDeg, latDeg), -126.0, -64.0, 14.0, 52.0, uAmericas, uAmericasLang, inAm, lidAm);
          wordRgb = mix(wordRgb, rgbAm, inAm * uDetailBlend);
          if (inAm > 0.5 && uDetailBlend > 0.45) langId = lidAm;
        }

        vec3 V = normalize(cameraPosition - vPosW);
        vec3 N = normalize(vNormalW);
        float ndotv = clamp(dot(N, V), 0.0, 1.0);
        float fresnel = pow(1.0 - ndotv, 3.1);
        float shade = 0.56 + 0.52 * clamp(dot(N, uLightDir), 0.0, 1.0);

        // Midnight plum oceans with animated cyan/teal stipples
        vec3 ocean = vec3(0.036, 0.024, 0.075) * shade;
        float stippleGrid = sin(lonDeg * 2.8 + uTime * 1.1 * 0.4) * cos(latDeg * 4.2) * sin((lonDeg + latDeg) * 5.1 - uTime * 1.1 * 0.25);
        float dots = clamp((stippleGrid - 0.83) * 8.0, 0.0, 1.0);
        ocean += dots * vec3(0.20, 0.53, 0.61) * shade * (1.0 - isLand);

        // Subtle land silhouette tint before words appear
        vec3 landTint = ocean + isLand * vec3(0.048, 0.018, 0.044) * uLandReveal * shade;

        // Progressive language reveal
        float unlocked = step(0.5, langId) * step(langId, uActiveLangs + 0.5);
        float wordLuma = max(wordRgb.r, max(wordRgb.g, wordRgb.b));
        vec3 litWords = wordRgb * (1.28 * clamp(shade + 0.22, 0.72, 1.25));
        float mixAmt = max(unlocked * smoothstep(0.03, 0.14, wordLuma), isLand * 0.16 * uLandReveal * smoothstep(0.03, 0.14, wordLuma) * 0.18);
        vec3 col = mix(landTint, litWords, unlocked * smoothstep(0.03, 0.14, wordLuma));

        // Rose-magenta Fresnel atmospheric rim
        col += fresnel * vec3(1.0, 0.37, 0.63) * 0.90;
        gl_FragColor = vec4(col, 1.0);
      }
    `,
  });

  scene.add(new THREE.Mesh(new THREE.SphereGeometry(1.0, 128, 96), globeMat));

  // Outer additive halo shell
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
        gl_FragColor = vec4(1.0, 0.32, 0.58, pow(rim, 3.2) * 0.54);
      }
    `,
  });
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(1.09, 64, 48), atmoMat));

  // Deterministic deep-space starfield
  {
    let seed = 991337;
    const rnd = () => {
      seed = (seed * 1664525 + 1013904223) >>> 0;
      return seed / 4294967296;
    };
    const starGeo = new THREE.BufferGeometry();
    const count = 900;
    const pos = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      const r = 8 + rnd() * 14;
      const theta = rnd() * Math.PI * 2;
      const phi = Math.acos(2 * rnd() - 1);
      pos[i * 3] = r * Math.sin(phi) * Math.cos(theta);
      pos[i * 3 + 1] = r * Math.cos(phi);
      pos[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta);
    }
    starGeo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    scene.add(new THREE.Points(starGeo, new THREE.PointsMaterial({ color: 0xd8c4e8, size: 0.055, transparent: true, opacity: 0.65 })));
  }

  function renderAtTime(t) {
    const landReveal = smoothstep(t / 1.1);
    const wordU = clamp01((t - 0.5) / 7.2);
    const easedWord = 1.0 - Math.pow(1.0 - wordU, 1.75);
    let activeLangs = Math.max(1, Math.min(189, Math.round(1 + easedWord * 188)));
    if (t < 0.5) activeLangs = Math.max(1, Math.floor((t / 0.5) * 6));
    const sentCount = cumSentences[activeLangs - 1];
    const phaseIdx = t < 1.1 ? 0 : t < 7.6 ? 1 : t < 19.6 ? 2 : 3;

    const [camLat, camLon, camDist, lookLat, lookLon, lookRad] = evalCamera(t);
    camera.position.copy(latLonToVec3(camLat, camLon, camDist));
    camera.lookAt(latLonToVec3(lookLat, lookLon, lookRad));

    uniforms.uTime.value = t;
    uniforms.uActiveLangs.value = activeLangs;
    uniforms.uLandReveal.value = landReveal;
    uniforms.uDetailBlend.value = clamp01((2.25 - camDist) / 0.55);

    renderer.render(scene, camera);
    drawSceneUI(t, activeLangs, sentCount, languages, phaseIdx);
  }

  if (mode === "check") {
    const checks = [
      [3.5, "frame_2k_03.5s_words.png"],
      [9.4, "frame_2k_09.4s_americas.png"],
      [13.4, "frame_2k_13.4s_europe.png"],
      [17.5, "frame_2k_17.5s_india.png"],
      [22.5, "frame_2k_22.5s_quote.png"],
    ];
    for (const [tSec, fname] of checks) {
      renderAtTime(tSec);
      const blob = await canvasToPngBlob();
      const resp = await fetch(`/save_check?name=${encodeURIComponent(fname)}`, { method: "POST", body: blob });
      if (!resp.ok) throw new Error(`save_check failed for ${fname}: ${resp.status}`);
      await postLog(`Saved check frame ${fname}`);
    }
    await fetch("/done", { method: "POST" });
  } else {
    async function postFrame(idx, blob) {
      let lastErr = null;
      for (let attempt = 0; attempt < 3; attempt++) {
        try {
          const resp = await fetch(`/frame?i=${idx}`, { method: "POST", body: blob });
          if (resp.ok) return;
          lastErr = new Error(`HTTP ${resp.status} at frame ${idx}`);
        } catch (err) {
          lastErr = err;
        }
        await new Promise((r) => setTimeout(r, 80 * (attempt + 1)));
      }
      throw lastErr;
    }

    for (let i = 0; i < TOTAL_FRAMES; i++) {
      const tSec = i / FPS;
      renderAtTime(tSec);
      const blob = await canvasToPngBlob();
      await postFrame(i, blob);
    }
    await fetch("/done", { method: "POST" });
  }
}

main().catch((err) => postLog(`FATAL: ${err.stack || err}`));
