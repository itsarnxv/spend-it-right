// Rubber Spheres — Originkit. Color-mode adaptation for the Spend It Right footer.
import * as THREE from "three";

const CAM_Z = 30;
const EXPOSURE = 1.15;
const SIZE_RANDOM = 0.25;
const DAMPING = 0.92;
const ATTRACTION = 0.005;
const MOUSE_RADIUS = 8;
const MOUSE_SCALE = 0.005;
const MAX_SPEED = 4;
const RELAX_ITERS = 3;
const PRESETTLE_STEPS = 150;
const FIXED_DT = 1 / 60;
const MAX_STEPS_PER_FRAME = 6;

const HALF_HEIGHT = 12;
const AWAY = -9999;
const PALETTE = ["#AE77FF", "#53E6FF", "#FF5ACD", "#FAFAFF", "#7650E9", "#4BF298", "#FF556F"];

function rubber(color: string) {
  const mat = new THREE.MeshPhysicalMaterial({
    color,
    roughness: 0.52,
    metalness: 0.04,
    clearcoat: 1,
    clearcoatRoughness: 0.22,
    sheen: 0.65,
    sheenColor: color,
    sheenRoughness: 0.45,
    ior: 1.48,
  });
  return mat;
}

export function mountSpheres(host: HTMLDivElement) {
  const section = host.parentElement!;
  const heading = section.querySelector("h2")!;
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("webgl2", {
    alpha: true,
    antialias: true,
    powerPreference: "low-power",
  });
  if (!context) return null;

  const renderer = new THREE.WebGLRenderer({ canvas, context, alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  renderer.setClearColor(0x000000, 0);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = EXPOSURE;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  host.appendChild(canvas);

  // Orthographic projection keeps the side clusters round even on ultrawide displays.
  const scene = new THREE.Scene();
  const camera = new THREE.OrthographicCamera(-1, 1, HALF_HEIGHT, -HALF_HEIGHT, 0.1, 100);
  camera.position.z = CAM_Z;
  const hemi = new THREE.HemisphereLight(0xffffff, 0xb4aedf, 1.2);
  const key = new THREE.DirectionalLight(0xfff9f5, 1.75);
  key.position.set(15, 20, 20);
  key.castShadow = true;
  key.shadow.mapSize.set(1024, 1024);
  key.shadow.bias = -0.0005;
  key.shadow.normalBias = 0.05;
  const fill = new THREE.DirectionalLight(0xf0f7ff, 0.45);
  fill.position.set(-15, -10, 15);
  const rim = new THREE.DirectionalLight(0xffffff, 0.8);
  rim.position.set(0, 20, -20);
  scene.add(hemi, key, fill, rim);

  const geometry = new THREE.SphereGeometry(1, 36, 28);
  const materials = PALETTE.map(rubber);
  const bodies = Array.from({ length: 38 }, (_, i) => {
    const mesh = new THREE.Mesh(geometry, materials[i % materials.length]);
    mesh.castShadow = mesh.receiveShadow = true;
    scene.add(mesh);
    return {
      mesh,
      pos: mesh.position,
      vel: new THREE.Vector3(),
      side: i % 2 === 0 ? -1 : 1,
      jitter: 1 + (Math.random() - 0.5) * SIZE_RANDOM,
      radius: 1,
    };
  });
  const mousePos = new THREE.Vector3(0, 0, AWAY);
  const clearPointer = () => mousePos.set(0, 0, AWAY);
  const anchor = new THREE.Vector3(),
    toCentre = new THREE.Vector3(),
    away = new THREE.Vector3();
  const delta = new THREE.Vector3(),
    relVel = new THREE.Vector3();
  const force = 10 * MOUSE_SCALE;
  const restitution = 0.86;
  let mobile = false,
    halfWidth = 0,
    reserve = 0,
    count = 0,
    time = 0;

  // Keep the pressable area and headline clear even during a fast pointer sweep.
  function constrain() {
    for (let i = 0; i < count; i++) {
      const b = bodies[i];
      if (mobile) {
        b.pos.y = Math.min(b.pos.y, HALF_HEIGHT - b.radius);
      } else if (b.pos.x * b.side < reserve + b.radius) {
        b.pos.x = b.side * (reserve + b.radius);
        b.vel.x = b.side * Math.abs(b.vel.x) * 0.6;
      }
    }
  }

  function step() {
    const n = count;
    for (let i = 0; i < n; i++) {
      const b = bodies[i];
      const drift = Math.sin(time * 1.3 + b.side) * 0.85;
      if (mobile) anchor.set(drift, -5, 0);
      else anchor.set(b.side * (halfWidth - 3.1), b.side * 1.4 + drift, 0);
      toCentre.copy(anchor).sub(b.pos);
      toCentre.x *= mobile ? 0.12 : 1.45;
      toCentre.y *= mobile ? 1.7 : 0.66;
      toCentre.z *= 1.3;
      b.vel.addScaledVector(toCentre, ATTRACTION);
      if (mousePos.z !== AWAY) {
        const d = b.pos.distanceTo(mousePos);
        if (d < MOUSE_RADIUS) {
          away.copy(b.pos).sub(mousePos);
          if (away.lengthSq() < 1e-8) away.set(0, 1, 0);
          away.normalize();
          b.vel.addScaledVector(away, (MOUSE_RADIUS - d) * force);
        }
      }

      if (b.vel.length() > MAX_SPEED) b.vel.setLength(MAX_SPEED);
      b.vel.multiplyScalar(DAMPING);
      b.pos.add(b.vel);
    }
    for (let iter = 0; iter < RELAX_ITERS; iter++) {
      for (let i = 0; i < n; i++) {
        const a = bodies[i];
        for (let j = i + 1; j < n; j++) {
          const c = bodies[j];
          const minDist = a.radius + c.radius;
          if (
            Math.abs(a.pos.x - c.pos.x) > minDist ||
            Math.abs(a.pos.y - c.pos.y) > minDist ||
            Math.abs(a.pos.z - c.pos.z) > minDist
          )
            continue;
          const dist = a.pos.distanceTo(c.pos);
          if (dist >= minDist) continue;
          delta.copy(a.pos).sub(c.pos);
          if (delta.lengthSq() < 1e-8) delta.set(1, 0, 0);
          delta.normalize();
          const push = (minDist - dist) * 0.5;
          a.pos.addScaledVector(delta, push);
          c.pos.addScaledVector(delta, -push);
          relVel.copy(a.vel).sub(c.vel);
          const approach = relVel.dot(delta);
          if (approach < 0) {
            a.vel.addScaledVector(delta, -approach * restitution);
            c.vel.addScaledVector(delta, approach * restitution);
          }
        }
      }
    }

    constrain();
  }

  let active = false,
    raf = 0,
    last = 0,
    acc = 0;
  let layout = "";
  function resize() {
    const width = host.clientWidth,
      height = host.clientHeight;
    if (!width || !height) return;
    const nextLayout = [width, height, heading.offsetWidth].join("/");
    if (layout === nextLayout) return;
    layout = nextLayout;
    const scale = (2 * HALF_HEIGHT) / height;
    mobile = width <= 760;
    halfWidth = (width * scale) / 2;
    reserve = (heading.offsetWidth / 2 + 14) * scale;
    camera.left = -halfWidth;
    camera.right = halfWidth;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
    const extent = halfWidth + 18;
    key.position.set(0.6 * extent, 0.8 * extent, extent);
    Object.assign(key.shadow.camera, {
      left: -extent,
      right: extent,
      top: extent,
      bottom: -extent,
      far: extent * 4,
    });
    key.shadow.camera.updateProjectionMatrix();
    count = mobile ? 26 : bodies.length;
    const size = mobile ? 3.6 : Math.min(2.85, halfWidth * 0.095);
    for (const [i, b] of bodies.entries()) {
      b.mesh.visible = i < count;
      b.radius = b.jitter * size;
      b.mesh.scale.setScalar(b.radius);
      b.pos.set(mobile ? 0 : b.side * (halfWidth - 3), mobile ? -7 : 0, 0);
      b.pos.x += (Math.random() - 0.5) * 18;
      b.pos.y += (Math.random() - 0.5) * 18;
      b.pos.z = (Math.random() - 0.5) * 10;
      b.vel.set(0, 0, 0);
    }
    clearPointer();
    for (let i = 0; i < PRESETTLE_STEPS; i++) step();
  }
  function move(event: PointerEvent) {
    if (!active) return;
    const rect = host.getBoundingClientRect();
    const x = (event.clientX - rect.left) / rect.width,
      y = (event.clientY - rect.top) / rect.height;
    if (x < 0 || x > 1 || y < 0 || y > 1) {
      clearPointer();
      return;
    }
    mousePos.set((x * 2 - 1) * halfWidth, (1 - y * 2) * HALF_HEIGHT, 0);
  }
  function tick(now: number) {
    if (!active || context?.isContextLost()) return;
    acc += Math.min(0.25, (now - last) / 1000);
    last = now;
    let steps = 0;
    while (acc >= FIXED_DT && steps < MAX_STEPS_PER_FRAME) {
      time += FIXED_DT;
      step();
      acc -= FIXED_DT;
      steps++;
    }
    if (acc >= FIXED_DT) acc = 0;
    renderer.render(scene, camera);
    if (!host.hasAttribute("data-ready")) host.setAttribute("data-ready", "");
    raf = requestAnimationFrame(tick);
  }
  const ro = new ResizeObserver(resize);
  const lost = () => {
    cancelAnimationFrame(raf);
    host.removeAttribute("data-ready");
  };
  const restored = () => {
    if (active) raf = requestAnimationFrame(tick);
  };
  canvas.addEventListener("webglcontextlost", lost);
  canvas.addEventListener("webglcontextrestored", restored);
  function setActive(next: boolean) {
    if (active === next) return;
    active = next;
    if (next) {
      resize();
      ro.observe(host);
      ro.observe(heading);
      section.addEventListener("pointermove", move, { passive: true });
      section.addEventListener("pointerleave", clearPointer);
      section.addEventListener("pointercancel", clearPointer);
      window.addEventListener("blur", clearPointer);
      last = performance.now();
      raf = requestAnimationFrame(tick);
    } else {
      cancelAnimationFrame(raf);
      clearPointer();
      ro.disconnect();
      section.removeEventListener("pointermove", move);
      section.removeEventListener("pointerleave", clearPointer);
      section.removeEventListener("pointercancel", clearPointer);
      window.removeEventListener("blur", clearPointer);
      host.removeAttribute("data-ready");
    }
  }
  return {
    setActive,
    dispose() {
      setActive(false);
      canvas.removeEventListener("webglcontextlost", lost);
      canvas.removeEventListener("webglcontextrestored", restored);
      scene.clear();
      geometry.dispose();
      materials.forEach((m) => m.dispose());
      key.shadow.dispose();
      renderer.dispose();
      canvas.remove();
    },
  };
}
