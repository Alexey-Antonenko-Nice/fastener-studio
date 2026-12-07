/**
 * Three.js viewport for authoritative indexed-mesh-v1 previews with CAD-style
 * camera navigation. Camera operations are presentation-only.
 */

import * as THREE from "./vendor/three.module.js";
import {
  MIN_ZOOM,
  MAX_ZOOM,
  cameraStateIsValid,
  cameraView,
  createCameraState,
  fitCamera,
  orbitCamera,
  orientationAxes,
  panCamera,
  resetCamera,
  resizeCamera,
  zoomCamera,
} from "./camera-controller.js";

const CLEAR_COLOR = 0xf4f7f8;
const MATERIAL_COLOR = 0x8b989b;
const MODES = new Set(["rotate", "zoom", "pan"]);

export class PreviewViewer {
  constructor(container, { onError = null, onDispose = null } = {}) {
    this.container = container;
    this.onError = onError;
    this.onDispose = onDispose;
    this.canvas = null;
    this.renderer = null;
    this.scene = null;
    this.camera = null;
    this.mesh = null;
    this.meshData = null;
    this.material = null;
    this.observer = null;
    this.frame = null;
    this.disposed = false;
    this.available = false;
    this.mode = "rotate";
    this.cameraState = null;
    this.triad = null;
    this.pointers = new Map();
    this.gesture = null;
    this._contextLost = false;
    this._handlers = {
      pointerdown: (event) => this._pointerDown(event),
      pointermove: (event) => this._pointerMove(event),
      pointerup: (event) => this._pointerUp(event),
      pointercancel: (event) => this._pointerUp(event),
      wheel: (event) => this._wheel(event),
      keydown: (event) => this._keydown(event),
      contextlost: (event) => {
        event.preventDefault();
        this._contextLost = true;
        this.cancelGesture();
        this.onError?.("The browser lost the WebGL context.");
      },
      contextrestored: () => { this._contextLost = false; },
    };
  }

  isUsable() {
    return Boolean(
      !this.disposed && this.available &&
      this.renderer && this.scene && this.camera && this.canvas,
    );
  }

  initialize() {
    if (this.disposed) return false;
    if (this.available) return true;
    try {
      this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
      this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      this.renderer.setClearColor(CLEAR_COLOR, 1);
      this.renderer.outputColorSpace = THREE.SRGBColorSpace;
      this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
      this.renderer.toneMappingExposure = 1.0;
      this.canvas = this.renderer.domElement;
      this.canvas.setAttribute("aria-label", "CAD-derived fastener preview. Middle-drag rotates, Ctrl+middle-drag pans, wheel zooms, F fits, Reset restores the initial view.");
      this.canvas.setAttribute("role", "img");
      this.canvas.tabIndex = 0;
      this.canvas.addEventListener("webglcontextlost", this._handlers.contextlost, false);
      this.canvas.addEventListener("webglcontextrestored", this._handlers.contextrestored, false);
      this.canvas.addEventListener("pointerdown", this._handlers.pointerdown, false);
      this.canvas.addEventListener("pointermove", this._handlers.pointermove, false);
      this.canvas.addEventListener("pointerup", this._handlers.pointerup, false);
      this.canvas.addEventListener("pointercancel", this._handlers.pointercancel, false);
      this.canvas.addEventListener("wheel", this._handlers.wheel, { passive: false });
      this.canvas.addEventListener("keydown", this._handlers.keydown, false);
      this.container.append(this.canvas);
      this.scene = new THREE.Scene();
      this.scene.background = new THREE.Color(CLEAR_COLOR);
      this.camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.01, 1000);
      this.camera.up.set(0, 0, 1);
      const hemi = new THREE.HemisphereLight(0xffffff, 0x33434a, 1.25);
      const key = new THREE.DirectionalLight(0xffffff, 2.2);
      key.position.set(35, -45, 70);
      const fill = new THREE.DirectionalLight(0xffffff, 0.8);
      fill.position.set(-50, 20, 25);
      this.scene.add(hemi, key, fill);
      this.material = new THREE.MeshStandardMaterial({
        color: MATERIAL_COLOR,
        metalness: 0.28,
        roughness: 0.52,
        flatShading: false,
        side: THREE.FrontSide,
      });
      this.observer = new ResizeObserver(() => this.resize());
      this.observer.observe(this.container);
      this._createTriad();
      this.available = true;
      this.resize();
      return true;
    } catch (error) {
      this.available = false;
      this.dispose();
      throw error;
    }
  }

  _createTriad() {
    const namespace = "http://www.w3.org/2000/svg";
    this.triad = document.createElement("div");
    this.triad.className = "orientation-triad";
    this.triad.setAttribute("aria-hidden", "true");
    const svg = document.createElementNS(namespace, "svg");
    svg.setAttribute("viewBox", "-34 -34 68 68");
    for (const axis of ["x", "y", "z"]) {
      const line = document.createElementNS(namespace, "line");
      line.setAttribute("x1", "0");
      line.setAttribute("y1", "0");
      line.setAttribute("x2", "0");
      line.setAttribute("y2", "0");
      line.setAttribute("class", `orientation-line orientation-${axis}`);
      const label = document.createElementNS(namespace, "text");
      label.textContent = axis.toUpperCase();
      label.setAttribute("class", `orientation-label orientation-${axis}`);
      label.setAttribute("x", "0");
      label.setAttribute("y", "0");
      svg.append(line, label);
    }
    const center = document.createElementNS(namespace, "circle");
    center.setAttribute("cx", "0");
    center.setAttribute("cy", "0");
    center.setAttribute("r", "2");
    center.setAttribute("class", "orientation-center");
    svg.append(center);
    this.triad.append(svg);
    this.container.append(this.triad);
  }

  _updateTriad() {
    if (!this.triad || !this.cameraState) return;
    const axes = orientationAxes(this.cameraState);
    for (const axis of ["x", "y", "z"]) {
      const value = axes[axis];
      const line = this.triad.querySelector(`.orientation-line.orientation-${axis}`);
      const label = this.triad.querySelector(`.orientation-label.orientation-${axis}`);
      const x = value.x * 25;
      const y = value.y * 25;
      line?.setAttribute("x2", String(x));
      line?.setAttribute("y2", String(y));
      label?.setAttribute("x", String(x * 1.28));
      label?.setAttribute("y", String(y * 1.28 + 3));
      const opacity = clampDepth(value.z);
      if (line) line.style.opacity = String(0.45 + opacity * 0.55);
      if (label) label.style.opacity = String(0.55 + opacity * 0.45);
    }
    this.triad.hidden = false;
  }

  setMesh(meshData) {
    if (!this.isUsable() || !this.material) throw new Error("The 3D renderer is not available.");
    this.clearMesh();
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.BufferAttribute(meshData.positions, 3));
    geometry.setAttribute("normal", new THREE.BufferAttribute(meshData.normals, 3));
    geometry.setIndex(new THREE.BufferAttribute(meshData.indices, 1));
    geometry.computeBoundingBox();
    geometry.computeBoundingSphere();
    const mesh = new THREE.Mesh(geometry, this.material);
    mesh.frustumCulled = false;
    this.scene.add(mesh);
    this.mesh = mesh;
    this.meshData = meshData;
    this.cameraState = createCameraState(meshData.bbox, { aspect: this._aspect() });
    this.setMode("rotate");
    this._applyCamera();
    this._updateTriad();
    this.render();
  }

  _aspect() {
    return Math.max(1, this.container.clientWidth) / Math.max(1, this.container.clientHeight);
  }

  _applyCamera() {
    if (!this.cameraState || !this.camera) return;
    if (!cameraStateIsValid(this.cameraState)) return;
    const view = cameraView(this.cameraState);
    this.camera.left = view.left;
    this.camera.right = view.right;
    this.camera.top = view.top;
    this.camera.bottom = view.bottom;
    this.camera.near = view.near;
    this.camera.far = view.far;
    this.camera.position.set(...view.position);
    this.camera.up.set(...view.up);
    this.camera.lookAt(...view.target);
    this.camera.updateProjectionMatrix();
    this._updateTriad();
  }

  _commit(nextState) {
    if (!cameraStateIsValid(nextState)) return false;
    this.cameraState = nextState;
    this._applyCamera();
    this.render();
    return true;
  }

  clearMesh() {
    this.cancelGesture();
    if (this.mesh) {
      this.scene?.remove(this.mesh);
      this.mesh.geometry.dispose();
      this.mesh = null;
    }
    this.meshData = null;
    this.cameraState = null;
    if (this.triad) this.triad.hidden = true;
  }

  clear() {
    this.clearMesh();
    if (this.canvas) this.canvas.hidden = true;
    this.render();
  }

  setVisible(visible) {
    if (this.disposed) return;
    if (this.canvas) this.canvas.hidden = !visible;
    if (this.triad && !visible) this.triad.hidden = true;
    if (visible) {
      this._updateTriad();
      this.render();
    }
  }

  setMode(mode) {
    this.mode = MODES.has(mode) ? mode : "rotate";
    if (this.disposed) return this.mode;
    if (this.canvas) {
      this.canvas.dataset.mode = this.mode;
      this.canvas.classList.toggle("mode-rotate", this.mode === "rotate");
      this.canvas.classList.toggle("mode-zoom", this.mode === "zoom");
      this.canvas.classList.toggle("mode-pan", this.mode === "pan");
    }
    return this.mode;
  }

  getMode() {
    return this.mode;
  }

  fit() {
    if (!this.isUsable() || !this.cameraState) return null;
    const next = fitCamera(this.cameraState, { aspect: this._aspect() });
    this._commit(next);
    return this.cameraState;
  }

  reset() {
    if (!this.isUsable() || !this.cameraState) return null;
    const next = resetCamera(this.cameraState, { aspect: this._aspect() });
    this._commit(next);
    return this.cameraState;
  }

  resize() {
    if (!this.isUsable() || !this.material) return;
    const width = Math.max(1, this.container.clientWidth);
    const height = Math.max(1, this.container.clientHeight);
    this.renderer.setSize(width, height, false);
    if (this.cameraState) {
      this._commit(resizeCamera(this.cameraState, this._aspect()));
    }
  }

  _ndc(event) {
    const rect = this.canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return [0, 0];
    return [
      ((event.clientX - rect.left) / rect.width) * 2 - 1,
      -(((event.clientY - rect.top) / rect.height) * 2 - 1),
    ];
  }

  _pointerDown(event) {
    if (!this.available || !this.cameraState || this._contextLost) return;
    const isTouch = event.pointerType === "touch";
    const isMiddle = event.button === 1;
    const isLeft = event.button === 0;
    if (!isTouch && !isMiddle && !isLeft) return;
    if (!isTouch && isLeft && !MODES.has(this.mode)) return;
    event.preventDefault();
    this.canvas.focus({ preventScroll: true });
    try { this.canvas.setPointerCapture(event.pointerId); } catch { /* no capture support */ }
    this.pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (isTouch) {
      if (this.pointers.size >= 2) {
        const points = [...this.pointers.values()];
        this.gesture = {
          type: "touch-two",
          distance: Math.hypot(points[0].x - points[1].x, points[0].y - points[1].y),
          midX: (points[0].x + points[1].x) / 2,
          midY: (points[0].y + points[1].y) / 2,
        };
      } else {
        this.gesture = { type: "touch-rotate", x: event.clientX, y: event.clientY };
      }
      return;
    }
    if (isMiddle) {
      this.gesture = { type: event.ctrlKey ? "pan" : "rotate", x: event.clientX, y: event.clientY };
    } else if (this.mode === "rotate") {
      this.gesture = { type: "rotate", x: event.clientX, y: event.clientY };
    } else if (this.mode === "pan") {
      this.gesture = { type: "pan", x: event.clientX, y: event.clientY };
    } else {
      this.gesture = { type: "zoom", y: event.clientY };
    }
  }

  _pointerMove(event) {
    if (!this.gesture || !this.cameraState) return;
    if (this.pointers.has(event.pointerId)) {
      this.pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    }
    const previous = this.gesture;
    if (previous.type === "touch-two") {
      const points = [...this.pointers.values()];
      if (points.length < 2) return;
      const distance = Math.hypot(points[0].x - points[1].x, points[0].y - points[1].y);
      const midX = (points[0].x + points[1].x) / 2;
      const midY = (points[0].y + points[1].y) / 2;
      const [ndcX, ndcY] = this._ndc({ clientX: midX, clientY: midY });
      let next = zoomCamera(this.cameraState, distance / Math.max(1, previous.distance), ndcX, ndcY);
      next = panCamera(next, midX - previous.midX, midY - previous.midY,
        this.container.clientWidth, this.container.clientHeight);
      this._commit(next);
      this.gesture = { type: "touch-two", distance, midX, midY };
      return;
    }
    if (previous.type === "touch-rotate") {
      const next = orbitCamera(this.cameraState, event.clientX - previous.x, event.clientY - previous.y);
      this._commit(next);
      this.gesture = { ...previous, x: event.clientX, y: event.clientY };
      return;
    }
    if (previous.type === "rotate") {
      this._commit(orbitCamera(this.cameraState, event.clientX - previous.x, event.clientY - previous.y));
      this.gesture = { ...previous, x: event.clientX, y: event.clientY };
    } else if (previous.type === "pan") {
      this._commit(panCamera(this.cameraState, event.clientX - previous.x, event.clientY - previous.y,
        this.container.clientWidth, this.container.clientHeight));
      this.gesture = { ...previous, x: event.clientX, y: event.clientY };
    } else if (previous.type === "zoom") {
      const [ndcX, ndcY] = this._ndc(event);
      this._commit(zoomCamera(this.cameraState, Math.exp(-(event.clientY - previous.y) * 0.012), ndcX, ndcY));
      this.gesture = { ...previous, y: event.clientY };
    }
  }

  _pointerUp(event) {
    this.pointers.delete(event.pointerId);
    try { this.canvas?.releasePointerCapture(event.pointerId); } catch { /* ignore */ }
    if (this.pointers.size === 0) {
      this.gesture = null;
    } else if (this.gesture?.type === "touch-two" && this.pointers.size === 1) {
      const point = [...this.pointers.values()][0];
      this.gesture = { type: "touch-rotate", x: point.x, y: point.y };
    }
  }

  cancelGesture() {
    this.gesture = null;
    this.pointers.clear();
  }

  _wheel(event) {
    if (!this.available || !this.cameraState || this._contextLost) return;
    event.preventDefault();
    const [ndcX, ndcY] = this._ndc(event);
    const factor = Math.exp(-(event.deltaY || 0) * 0.0015);
    this._commit(zoomCamera(this.cameraState, factor, ndcX, ndcY));
  }

  _keydown(event) {
    if (!this.available || !this.cameraState) return;
    if (event.key !== "f" && event.key !== "F") return;
    const target = event.target;
    if (target instanceof HTMLElement && (
      target.isContentEditable ||
      ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)
    )) return;
    event.preventDefault();
    this.fit();
  }

  render() {
    if (!this.available || this.disposed || this._contextLost || !this.renderer || !this.scene || !this.camera) return;
    if (this.frame != null) return;
    this.frame = requestAnimationFrame(() => {
      this.frame = null;
      if (!this.disposed && !this._contextLost) this.renderer.render(this.scene, this.camera);
    });
  }

  getCameraState() {
    if (!this.cameraState) return null;
    return {
      target: [...this.cameraState.target],
      yaw: this.cameraState.yaw,
      pitch: this.cameraState.pitch,
      zoom: this.cameraState.zoom,
      aspect: this.cameraState.aspect,
      fitHeight: this.cameraState.fitHeight,
      position: [...this.camera.position.toArray()],
    };
  }

  getMeshInfo() {
    if (!this.meshData) return null;
    let positionSum = 0;
    let normalSum = 0;
    for (let index = 0; index < this.meshData.positions.length; index += 1) positionSum += this.meshData.positions[index];
    for (let index = 0; index < this.meshData.normals.length; index += 1) normalSum += this.meshData.normals[index];
    return {
      bbox: [...this.meshData.bbox],
      vertexCount: this.meshData.vertexCount,
      triangleCount: this.meshData.triangleCount,
      positionSum: Number(positionSum.toFixed(4)),
      normalSum: Number(normalSum.toFixed(4)),
      positionHash: hashBufferView(this.meshData.positions),
      normalHash: hashBufferView(this.meshData.normals),
      indexHash: hashBufferView(this.meshData.indices),
    };
  }

  getStats() {
    return {
      available: this.available,
      disposed: this.disposed,
      usable: this.isUsable(),
      vertexCount: this.meshData?.vertexCount ?? 0,
      triangleCount: this.meshData?.triangleCount ?? 0,
      geometries: this.renderer?.info?.memory?.geometries ?? 0,
      textures: this.renderer?.info?.memory?.textures ?? 0,
      calls: this.renderer?.info?.render?.calls ?? 0,
      mode: this.mode,
    };
  }

  dispose() {
    if (this.disposed) return;
    this.disposed = true;
    this.available = false;
    this.cancelGesture();
    if (this.frame != null) cancelAnimationFrame(this.frame);
    this.frame = null;
    this.clearMesh();
    this.observer?.disconnect();
    this.observer = null;
    if (this.canvas) {
      this.canvas.removeEventListener("webglcontextlost", this._handlers.contextlost);
      this.canvas.removeEventListener("webglcontextrestored", this._handlers.contextrestored);
      this.canvas.removeEventListener("pointerdown", this._handlers.pointerdown);
      this.canvas.removeEventListener("pointermove", this._handlers.pointermove);
      this.canvas.removeEventListener("pointerup", this._handlers.pointerup);
      this.canvas.removeEventListener("pointercancel", this._handlers.pointercancel);
      this.canvas.removeEventListener("wheel", this._handlers.wheel);
      this.canvas.removeEventListener("keydown", this._handlers.keydown);
    }
    this.material?.dispose();
    this.renderer?.dispose();
    this.canvas?.remove();
    this.triad?.remove();
    this.canvas = null;
    this.triad = null;
    this.renderer = null;
    this.scene = null;
    this.camera = null;
    this.material = null;
    this.onDispose?.(this);
  }
}

function clampDepth(value) {
  return Math.min(1, Math.max(0, (value + 1) / 2));
}


function hashBufferView(view) {
  const bytes = new Uint8Array(view.buffer, view.byteOffset, view.byteLength);
  let hash = 2166136261;
  for (let index = 0; index < bytes.length; index += 1) {
    hash ^= bytes[index];
    hash = Math.imul(hash, 16777619);
  }
  return (hash >>> 0).toString(16).padStart(8, "0");
}
