import * as THREE from "three";
import { GLTFLoader } from "/static/vendor/loaders/GLTFLoader.js";

const container = document.getElementById("viewer3d");
const modelStatus = document.getElementById("model-status");
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0b111a);
scene.fog = new THREE.Fog(0x0b111a, 18, 34);

const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 100);
const initialCameraPosition = new THREE.Vector3(9, 6.5, 10);
const cameraTarget = new THREE.Vector3(0, 1.4, 0);
camera.position.copy(initialCameraPosition);
camera.lookAt(cameraTarget);

let renderer;
try {
  renderer = new THREE.WebGLRenderer({antialias: true, alpha: false});
} catch (error) {
  modelStatus.textContent = "WebGL no disponible";
  modelStatus.classList.add("model-error");
  throw error;
}
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.15;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
container.appendChild(renderer.domElement);

const skylight = new THREE.HemisphereLight(0xd3e8ff, 0x897660, 1.65);
scene.add(skylight);
const sun = new THREE.DirectionalLight(0xffe4bd, 2.8);
sun.position.set(-4, 9, 6);
sun.castShadow = true;
sun.shadow.mapSize.set(1024, 1024);
sun.shadow.camera.left = -10;
sun.shadow.camera.right = 10;
sun.shadow.camera.top = 10;
sun.shadow.camera.bottom = -10;
sun.shadow.bias = -0.0008;
scene.add(sun);

const fillLight = new THREE.DirectionalLight(0x6fa8d8, 1.1);
fillLight.position.set(-7, 5, -6);
scene.add(fillLight);

const nightSky = new THREE.Color(0x111c34), daylightSky = new THREE.Color(0x87bdde);
const moonlight = new THREE.Color(0x98baff), sunlight = new THREE.Color(0xffe4bd);
function setDaylight(minutes) {
  const angle = (minutes / 60 - 6) * Math.PI / 12;
  const altitude = Math.sin(angle);
  const light = THREE.MathUtils.smoothstep(altitude, -0.13, 0.18);
  scene.background.lerpColors(nightSky, daylightSky, light);
  scene.fog.color.copy(scene.background);
  skylight.intensity = 0.48 + light * 1.17;
  sun.color.lerpColors(moonlight, sunlight, light);
  sun.intensity = 0.38 + light * 2.42;
  sun.position.set(9 * Math.cos(angle), 3 + 8 * Math.max(0, altitude), 6);
  fillLight.intensity = 0.45 + 0.65 * light;
}
window.addEventListener('simulation-minute', event => setDaylight(event.detail));
const clockLabel = document.getElementById('sim-hour').textContent;
if (/^\d\d:\d\d$/.test(clockLabel)) {
  const [hours, minutes] = clockLabel.split(':').map(Number);
  setDaylight(hours * 60 + minutes);
}

const grid = new THREE.GridHelper(18, 18, 0x1d6d98, 0x172536);
grid.position.y = -0.26;
grid.material.opacity = 0.55;
grid.material.transparent = true;
scene.add(grid);
const displayRoot = new THREE.Group();
scene.add(displayRoot);

function makeTexture(kind, size = 256) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const context = canvas.getContext("2d");
  const palette = {
    stucco: ["#cfc3a9", "#bdb196"], grass: ["#315c2b", "#254b21"],
    paving: ["#777872", "#5f615e"], wood: ["#6f3d20", "#3e2114"], concrete: ["#777b7c", "#606465"]
  };
  if (kind === "roof") {
    context.fillStyle = "#6f3026";
    context.fillRect(0, 0, size, size);
    const tile = context.createLinearGradient(0, 0, 0, 32);
    tile.addColorStop(0, "#733e32");
    tile.addColorStop(0.78, "#af6850");
    tile.addColorStop(0.90, "#c68162");
    tile.addColorStop(1, "#63372d");
    for (let y = 0; y < size; y += 32) {
      context.save();
      context.translate(0, y);
      context.fillStyle = tile;
      const offset = (y / 32) % 2 ? 32 : 0;
      for (let x = -64; x < size; x += 64) context.fillRect(x + offset, 0, 63, 32);
      context.restore();
    }
  } else {
    const colors = palette[kind] || palette.concrete;
    context.fillStyle = colors[0];
    context.fillRect(0, 0, size, size);
    for (let index = 0; index < 2600; index += 1) {
      const alpha = 0.05 + Math.random() * 0.14;
      context.fillStyle = index % 2 ? `${colors[1]}${Math.round(alpha * 255).toString(16).padStart(2, "0")}` : `#ffffff${Math.round(alpha * 120).toString(16).padStart(2, "0")}`;
      const radius = kind === "grass" ? 2 : 1;
      context.fillRect(Math.random() * size, Math.random() * size, radius, radius);
    }
    if (kind === "paving") {
      context.strokeStyle = "#464948";
      context.lineWidth = 3;
      for (let value = 0; value <= size; value += 64) {
        context.beginPath(); context.moveTo(value, 0); context.lineTo(value, size); context.stroke();
        context.beginPath(); context.moveTo(0, value); context.lineTo(size, value); context.stroke();
      }
    }
    if (kind === "wood") {
      context.strokeStyle = "#9b6240";
      for (let y = 16; y < size; y += 22) {
        context.beginPath(); context.moveTo(0, y); context.bezierCurveTo(70, y - 8, 170, y + 8, size, y); context.stroke();
      }
    }
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
  texture.repeat.set(3, 3);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = renderer.capabilities.getMaxAnisotropy();
  return texture;
}

const textures = {
  Wall: makeTexture("stucco"), Roof: makeTexture("roof"), Grass: makeTexture("grass", 512),
  Wood: makeTexture("wood"), Foundation: makeTexture("concrete"), Paving: makeTexture("paving")
};

function materialFor(source) {
  const name = source.name;
  if (name === "Window") return new THREE.MeshStandardMaterial({name, color: 0x557e90, metalness: 0.18, roughness: 0.13});
  if (name === "TankShell") return new THREE.MeshStandardMaterial({name, color: 0xc3ddda, roughness: 0.3, transparent: true, opacity: 0.25, depthWrite: false});
  if (name === "Water") return new THREE.MeshStandardMaterial({name, color: 0x19778b, roughness: 0.22, metalness: 0.02});
  if (textures[name]) return new THREE.MeshStandardMaterial({name, map: textures[name], roughness: name === "Roof" ? 0.78 : 0.92, metalness: 0});
  return source.clone();
}

function createFlow(points, count, size, color = 0x5bdcff) {
  const curve = new THREE.CurvePath();
  for (let i = 1; i < points.length; i++) curve.add(new THREE.LineCurve3(points[i - 1], points[i]));
  const positions = new Float32Array(count * 3);
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  const material = new THREE.PointsMaterial({color, size, transparent: true, opacity: 0, depthWrite: false, depthTest: false});
  // Draw the flow as a schematic overlay so opaque pipes do not hide it.
  const particles = new THREE.Points(geometry, material);
  particles.renderOrder = 4;
  particles.frustumCulled = false;
  displayRoot.add(particles);
  return {curve, positions, geometry, particles, count, activity: 0, speed: 0.22};
}

const inletFlow = createFlow([
  new THREE.Vector3(-2.65, 4.19, -1.4), new THREE.Vector3(-0.48, 3.12, -1.4),
  new THREE.Vector3(-0.48, 3.12, 1.95), new THREE.Vector3(-0.48, 0.32, 1.95),
  new THREE.Vector3(1.76, 0.32, 1.95), new THREE.Vector3(1.76, 0.32, 1.48)
], 17, 0.095);
const outletFlow = createFlow([
  new THREE.Vector3(3.35, 0.5, 0.65), new THREE.Vector3(4.0, 0.5, 0.65),
  new THREE.Vector3(4.8, 0.5, 0.65), new THREE.Vector3(5.9, 0.5, 0.65)
], 6, 0.11);
outletFlow.speed = 0.34;
const mainsFlow = createFlow([
  new THREE.Vector3(-0.3, 0.27, -1.7), new THREE.Vector3(4.5, 0.27, -1.7),
  new THREE.Vector3(4.5, 0.27, 0.65), new THREE.Vector3(4.8, 0.5, 0.65)
], 12, 0.1, 0x7aa7ff);
mainsFlow.speed = 0.3;

const rainCount = 320;
let rainIntensity = 0;
const rainPositions = new Float32Array(rainCount * 6);
for (let index = 0; index < rainCount; index++) {
  const i = index * 6;
  const x = -4.9 + Math.random() * 4.4;
  rainPositions[i] = x;
  rainPositions[i + 3] = x - 0.035;
  rainPositions[i + 2] = rainPositions[i + 5] = -2.35 + Math.random() * 4.7;
}
const rainGeometry = new THREE.BufferGeometry();
rainGeometry.setAttribute("position", new THREE.BufferAttribute(rainPositions, 3));
const rainMaterial = new THREE.LineBasicMaterial({color: 0xb4e8ff, transparent: true, opacity: 0.65, depthWrite: false});
const rain = new THREE.LineSegments(rainGeometry, rainMaterial);
rain.frustumCulled = false;
rain.visible = false;
displayRoot.add(rain);

// Periodic wave slopes: one small, seamless normal map, scrolled rather than rebuilt.
const waveSize = 64;
const slopes = new Uint8Array(waveSize * waveSize * 4);
for (let y = 0; y < waveSize; y++) {
  for (let x = 0; x < waveSize; x++) {
    const u = 2 * Math.PI * x / waveSize, v = 2 * Math.PI * y / waveSize;
    const dx = 0.42 * Math.cos(3*u + v) + 0.2 * Math.cos(u - 4*v);
    const dy = 0.14 * Math.cos(3*u + v) - 0.8 * Math.cos(u - 4*v);
    const n = Math.hypot(dx, dy, 1);
    slopes.set([127.5 * (1 + dx/n), 127.5 * (1 + dy/n), 127.5 * (1 + 1/n), 255], 4 * (y * waveSize + x));
  }
}
const waveMap = new THREE.DataTexture(slopes, waveSize, waveSize);
waveMap.wrapS = waveMap.wrapT = THREE.RepeatWrapping;
waveMap.magFilter = THREE.LinearFilter;
waveMap.minFilter = THREE.LinearMipmapLinearFilter;
waveMap.generateMipmaps = waveMap.needsUpdate = true;
const waterSurface = new THREE.Mesh(
  new THREE.CircleGeometry(1.13, 32),
  new THREE.MeshStandardMaterial({color: 0x4396a0, roughness: 0.18, normalMap: waveMap})
);
waterSurface.rotation.x = -Math.PI / 2;
waterSurface.position.set(2.25, 1.45, 0.65);
displayRoot.add(waterSurface);
const rippleRings = Array.from({length: 3}, (_, index) => {
  const ring = new THREE.Mesh(
    new THREE.RingGeometry(0.08, 0.105, 40),
    new THREE.MeshBasicMaterial({color: 0xbaf4ff, transparent: true, opacity: 0, side: THREE.DoubleSide, depthWrite: false})
  );
  ring.rotation.x = -Math.PI / 2;
  ring.userData.phase = index / 3;
  displayRoot.add(ring);
  return ring;
});

let modelRoot;
let water;
let pump;
const loader = new GLTFLoader();
loader.load(
  "/static/models/gemelo_recogida_agua.gltf",
  (gltf) => {
    modelRoot = gltf.scene;
    const materials = new Map();
    modelRoot.traverse((object) => {
      if (object.isMesh) {
        const source = object.material;
        if (!materials.has(source)) materials.set(source, materialFor(source));
        object.material = materials.get(source);
        object.castShadow = !["TankShell", "Water"].includes(source.name);
        if (source.name === "TankShell") object.renderOrder = 2;
        object.receiveShadow = true;
      }
    });
    water = modelRoot.getObjectByName("WATER-001_Level");
    pump = modelRoot.getObjectByName("PU-001_Pump");
    if (pump?.material) pump.material = pump.material.clone();
    displayRoot.add(modelRoot);
    modelStatus.textContent = "Modelo conectado";
    modelStatus.classList.add("model-online");
    updateFromTelemetry();
  },
  undefined,
  () => {
    modelStatus.textContent = "Error al cargar glTF";
    modelStatus.classList.add("model-error");
  }
);

function applyStatus(status) {
  const ratio = Math.min(1, Math.max(0, status.level_l / status.capacity_l));
  if (water) {
    water.visible = waterSurface.visible = ratio > 0;
    const halfHeight = Math.max(0.0001, 1.28 * ratio);
    water.scale.y = halfHeight;
    water.position.y = 0.05 + halfHeight;
    const surfaceY = 0.055 + halfHeight * 2;
    waterSurface.position.y = surfaceY;
    rippleRings.forEach((ring) => ring.position.set(2.0, surfaceY + 0.008, 0.9));
  }
  if (pump?.material) {
    pump.material.color.set(status.pump_active ? 0x22b87a : 0xe57732);
    pump.material.emissive.set(status.pump_active ? 0x075c3b : 0x160500);
    pump.material.emissiveIntensity = status.pump_active ? 0.7 : 0.08;
  }
  inletFlow.activity = Math.min(1, Math.max(0, status.inflow_l_min / 25));
  outletFlow.activity = Math.min(1, Math.max(status.outflow_l_min / 18, status.pump_active ? 0.7 : 0));
  mainsFlow.activity = Math.min(1, Math.max(0, status.mains_water_l_min / 18));
  rain.visible = status.rainfall_mm > 0;
  rainIntensity = THREE.MathUtils.clamp(status.rainfall_mm / 2.2, 0, 1);
  rainMaterial.opacity = 0.38 + 0.52 * rainIntensity;
  rainGeometry.setDrawRange(0, rain.visible ? 2 * Math.ceil(16 + rainIntensity * (rainCount - 16)) : 0);
}

async function updateFromTelemetry() {
  if (!modelRoot) return;
  try {
    const response = await fetch("/api/status");
    if (response.ok) applyStatus(await response.json());
  } catch (error) {
    modelStatus.textContent = "Sin telemetría";
    modelStatus.classList.remove("model-online");
  }
}
setInterval(updateFromTelemetry, 500);

let dragging = false;
let previousX = 0;
let previousY = 0;
container.addEventListener("pointerdown", (event) => {
  dragging = true;
  previousX = event.clientX;
  previousY = event.clientY;
  container.setPointerCapture(event.pointerId);
});
container.addEventListener("pointermove", (event) => {
  if (!dragging || !modelRoot) return;
  displayRoot.rotation.y += (event.clientX - previousX) * 0.008;
  displayRoot.rotation.x = THREE.MathUtils.clamp(
    displayRoot.rotation.x + (event.clientY - previousY) * 0.003,
    -0.18,
    0.18
  );
  previousX = event.clientX;
  previousY = event.clientY;
});
container.addEventListener("pointerup", () => { dragging = false; });
container.addEventListener("wheel", (event) => {
  event.preventDefault();
  camera.position.multiplyScalar(event.deltaY > 0 ? 1.08 : 0.93);
  const distance = camera.position.length();
  if (distance < 7) camera.position.setLength(7);
  if (distance > 22) camera.position.setLength(22);
  camera.lookAt(cameraTarget);
}, {passive: false});

let autoSpin = false;
const spinButton = document.getElementById("toggle-spin");
document.getElementById("reset-view").addEventListener("click", () => {
  camera.position.copy(initialCameraPosition);
  camera.lookAt(cameraTarget);
  displayRoot.rotation.set(0, 0, 0);
});
spinButton.addEventListener("click", () => {
  autoSpin = !autoSpin;
  spinButton.classList.toggle("active", autoSpin);
  spinButton.textContent = autoSpin ? "Detener giro" : "Giro automático";
});

const labels = [
  {element: document.querySelector(".label-building"), position: new THREE.Vector3(-2.7, 3.0, 0)},
  {element: document.querySelector(".label-tank"), position: new THREE.Vector3(2.25, 2.2, 0.65)},
  {element: document.querySelector(".label-pump"), position: new THREE.Vector3(3.85, 1.1, 0.65)},
  {element: document.querySelector(".label-mains"), position: new THREE.Vector3(2.1, 0.4, -1.7)}
];
function updateLabels() {
  displayRoot.updateMatrixWorld();
  labels.forEach(({element, position}) => {
    const projected = position.clone().applyMatrix4(displayRoot.matrixWorld).project(camera);
    element.style.left = `${(projected.x * 0.5 + 0.5) * container.clientWidth}px`;
    element.style.top = `${(-projected.y * 0.5 + 0.5) * container.clientHeight}px`;
    element.style.transform = "translate(-50%, -110%)";
    element.style.opacity = projected.z > 1 ? "0" : "1";
  });
}

function resize() {
  const width = Math.max(1, container.clientWidth);
  const height = Math.max(1, container.clientHeight);
  renderer.setSize(width, height, false);
  camera.aspect = width / height;
  camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(container);
resize();

const clock = new THREE.Clock();
const flowPoint = new THREE.Vector3();
function animateFlow(flow, elapsed) {
  const opacity = flow.activity > 0 ? 0.55 + 0.4 * flow.activity : 0;
  flow.particles.material.opacity = THREE.MathUtils.lerp(flow.particles.material.opacity, opacity, 0.08);
  flow.particles.visible = flow.particles.material.opacity > 0.002;
  if (!flow.particles.visible) return;
  const attribute = flow.geometry.attributes.position;
  for (let index = 0; index < flow.count; index += 1) {
    const progress = (index / flow.count + elapsed * flow.speed) % 1;
    const point = flow.curve.getPointAt(progress, flowPoint);
    attribute.setXYZ(index, point.x, point.y, point.z);
  }
  attribute.needsUpdate = true;
}

function animate() {
  const elapsed = clock.getElapsedTime();
  if (autoSpin && modelRoot && !dragging) displayRoot.rotation.y += 0.0025;
  animateFlow(inletFlow, elapsed);
  animateFlow(outletFlow, elapsed);
  animateFlow(mainsFlow, elapsed);

  if (rain.visible) {
    for (let index = 0; index < rainGeometry.drawRange.count / 2; index++) {
      const i = index * 6;
      const roofY = 4.17 - 0.46 * Math.abs(rainPositions[i] + 2.7);
      const phase = (index * 0.618034 + elapsed * (0.65 + rainIntensity * 1.8 + (index % 5) * 0.08)) % 1;
      rainPositions[i + 1] = roofY + (1 - phase) * 2.8;
      rainPositions[i + 4] = rainPositions[i + 1] + 0.12 + 0.25 * rainIntensity;
    }
    rainGeometry.attributes.position.needsUpdate = true;
  }

  waveMap.offset.set(elapsed * 0.026 % 1, elapsed * 0.013 % 1);
  waterSurface.material.normalScale.setScalar(0.12 + 0.34 * Math.max(inletFlow.activity, outletFlow.activity));
  rippleRings.forEach((ring) => {
    ring.visible = waterSurface.visible && inletFlow.activity > 0.002;
    if (!ring.visible) return;
    const progress = (elapsed * 0.45 + ring.userData.phase) % 1;
    ring.scale.setScalar(1 + progress * 7);
    ring.material.opacity = inletFlow.activity * (1 - progress) * 0.65;
  });

  updateLabels();
  renderer.render(scene, camera);
  requestAnimationFrame(animate);
}
animate();
