/**
 * Three.js viewport for authoritative indexed-mesh-v1 previews.
 *
 * Three renders the validated mesh; it never generates mechanical geometry or
 * recomputes normals. Camera fitting is presentation-only.
 */

import * as THREE from "./vendor/three.module.js";
import { fitOrthographicCamera } from "./camera-fit.js";

const CLEAR_COLOR = 0xf4f7f8;
const MATERIAL_COLOR = 0x8b989b;

export class PreviewViewer {
  constructor(container, { onError = null } = {}) {
    this.container = container;
    this.onError = onError;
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
    this._contextLost = false;
    this._onContextLost = (event) => {
      event.preventDefault();
      this._contextLost = true;
      this.onError?.("The browser lost the WebGL context.");
    };
    this._onContextRestored = () => {
      this._contextLost = false;
    };
  }

  initialize() {
    if (this.available) return true;
    if (this.disposed) return false;
    try {
      this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
      this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      this.renderer.setClearColor(CLEAR_COLOR, 1);
      this.renderer.outputColorSpace = THREE.SRGBColorSpace;
      this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
      this.renderer.toneMappingExposure = 1.0;
      this.renderer.domElement.setAttribute("aria-label", "CAD-derived fastener preview");
      this.renderer.domElement.setAttribute("role", "img");
      this.renderer.domElement.addEventListener("webglcontextlost", this._onContextLost, false);
      this.renderer.domElement.addEventListener("webglcontextrestored", this._onContextRestored, false);
      this.canvas = this.renderer.domElement;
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
      this.available = true;
      this.resize();
      return true;
    } catch (error) {
      this.available = false;
      this.dispose();
      throw error;
    }
  }

  setMesh(meshData) {
    if (!this.available) throw new Error("The 3D renderer is not available.");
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
    this.fit();
    this.render();
  }

  clearMesh() {
    if (this.mesh) {
      this.scene?.remove(this.mesh);
      this.mesh.geometry.dispose();
      this.mesh = null;
    }
    this.meshData = null;
  }

  clear() {
    this.clearMesh();
    if (this.canvas) this.canvas.hidden = true;
    this.render();
  }

  setVisible(visible) {
    if (this.canvas) this.canvas.hidden = !visible;
    if (visible) this.render();
  }

  fit() {
    if (!this.available || !this.camera || !this.meshData) return null;
    const width = Math.max(1, this.container.clientWidth);
    const height = Math.max(1, this.container.clientHeight);
    const aspect = width / height;
    const fit = fitOrthographicCamera(this.meshData.bbox, { aspect });
    this.camera.left = fit.left;
    this.camera.right = fit.right;
    this.camera.top = fit.top;
    this.camera.bottom = fit.bottom;
    this.camera.near = fit.near;
    this.camera.far = fit.far;
    this.camera.position.set(...fit.position);
    this.camera.up.set(...fit.up);
    this.camera.lookAt(...fit.target);
    this.camera.updateProjectionMatrix();
    this.render();
    return fit;
  }

  resize() {
    if (!this.available || !this.renderer || !this.camera) return;
    const width = Math.max(1, this.container.clientWidth);
    const height = Math.max(1, this.container.clientHeight);
    this.renderer.setSize(width, height, false);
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

  getStats() {
    return {
      available: this.available,
      vertexCount: this.meshData?.vertexCount ?? 0,
      triangleCount: this.meshData?.triangleCount ?? 0,
      geometries: this.renderer?.info?.memory?.geometries ?? 0,
      textures: this.renderer?.info?.memory?.textures ?? 0,
      calls: this.renderer?.info?.render?.calls ?? 0,
    };
  }

  dispose() {
    if (this.disposed) return;
    this.disposed = true;
    if (this.frame != null) cancelAnimationFrame(this.frame);
    this.frame = null;
    this.clearMesh();
    this.observer?.disconnect();
    this.observer = null;
    if (this.canvas) {
      this.canvas.removeEventListener("webglcontextlost", this._onContextLost);
      this.canvas.removeEventListener("webglcontextrestored", this._onContextRestored);
    }
    this.material?.dispose();
    this.renderer?.dispose();
    this.canvas?.remove();
    this.canvas = null;
    this.renderer = null;
    this.scene = null;
    this.camera = null;
    this.material = null;
  }
}
