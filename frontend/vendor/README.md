# Vendored Three.js

- Package: `three`
- Version: **0.180.0** (exact, pinned in `../package.json` and `../package-lock.json`)
- License: **MIT** (`three-LICENSE.txt`)
- Source: npm package `three@0.180.0`, files `build/three.module.js` and
  `build/three.core.js`.

The browser imports these files locally from `/vendor/three.module.js`. No CDN,
remote asset or runtime network dependency is used. The files are vendored so
Flask serves the renderer in ordinary operation; `npm ci` remains the reproducible
dependency installation path for development/CI.

Three.js is used only to render the validated backend mesh. It does not construct
mechanical geometry, recompute crease-aware normals, weld vertices or alter source
coordinates.
