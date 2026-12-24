# Mazda MX-5 NC — Sealed Exterior-Preserving CFD Model & Verification

Watertight 5-part CFD assembly (`94,862` triangles total) and matching PBR studio exterior built directly from `2009_mazda_miata_mx-5_roadster.glb` (`SHA-256: ff211e4f9b95a748c91c29d8e6029cbd6bf863c21f628deefa7f93085b1d9c55`).

> **License (CC BY 4.0 — not MIT):** Adapted from [2009 Mazda Miata MX-5 Roadster](https://sketchfab.com/3d-models/2009-mazda-miata-mx-5-roadster-96056443d55c4afaa90099e9e1d45d9b) by [Res1n](https://sketchfab.com/Res1n) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [`assets/models/mazda-mx5-nc/ATTRIBUTION.md`](../../assets/models/mazda-mx5-nc/ATTRIBUTION.md).

---

## 1. Visual Fidelity (Original GLB vs Studio Exterior vs Watertight CFD Solid)

![Original GLB vs EasyCFD Studio Exterior vs Watertight CFD Solid](comparison-sheet.png)

All 16 original glTF 2.0 PBR materials are preserved (`0` raster textures exist in the source GLB), including crisp `mazda` / `MX-5` trunk emblems, honeycomb front grille, clear glass revealing the cabin interior, matte charcoal soft top, vivid taillights, smooth 10-spoke silver alloys, and matte black rubber tires.

---

## 2. Geometry & Surface Fidelity Metrics

Prepared reproducibly with [`scripts/models/build_mx5_nc.py`](../../scripts/models/build_mx5_nc.py):

- **Watertight CFD body (`web/public/mx5nc/body.stl`):** `77,582` triangles, `4.0117 m³`, `0` open / non-manifold / degenerate edges, `0` 3D self-intersections, `0.33 mm` bounding-box match to original GLB.
- **Four separate CFD wheel envelopes (`web/public/mx5nc/wheel_*.stl`):** `4,320` triangles each (`0.3136 m` radius), `0` self-intersections, `5.25–6.62 mm` verified clearance to body wheel wells.
- **Per-zone median surface deviation vs original GLB outer skin:**
  - Doors / flanks: `0.023 mm` median (`0.453 mm` P95)
  - Windshield: `0.045 mm` median
  - Hood: `0.068 mm` median (`0.677 mm` P95)
  - Soft top roof: `0.079 mm` median (`0.590 mm` P95)
  - Rear bumper / trunk: `0.122 mm` median
  - Front bumper: `0.220 mm` median

### Known CFD approximations

- Interior cabin, honeycomb grille openings, door seams, and underbody are sealed internally to form a single closed fluid boundary.
- The thin rear whip radio antenna is retained in `exterior.glb` for visual accuracy and omitted from the CFD solid.
- The four solver wheels are closed revolved envelopes with recessed outboard hub dishes (while the visual `wheel_*.glb` meshes retain the open 10-spoke alloys and spin synchronously in preview/setup).

---

## 3. Built-in EasyCFD Launch Selector & Browser OpenFOAM Fast Verification

The Mazda MX-5 NC is selectable directly from EasyCFD's launch wind tunnel (**MX-5 NC** next to **718 GT4 RS** and **911 Turbo S**):

![EasyCFD launch wind tunnel with MX-5 NC selected](easycfd-launch-selector.png)

Verified in Chromium using EasyCFD's Browser OpenFOAM **Fast** preset (`100 km/h`, `0°` yaw, moving road, rotating wheels, `300` iterations; raw output saved in [`easycfd-fast-results.json`](easycfd-fast-results.json)):

| Check / Quantity | Result |
|---|---|
| EasyCFD geometry report | `Closed geometry · 5 parts · 4 wheels · 94,862 triangles · 0 errors · 0 warnings` |
| Assembled dimensions / frontal area | `3.996 × 1.896 × 1.215 m` / `1.62 m²` |
| `meshOk` | `true` |
| Iterations / Force samples | `300` / `300` |
| Force stability (`settled`) | `true` (`cdSpan = 1.04e-5`, `clSpan = 6.27e-6`) |
| Residual convergence (`residualConverged`) | `true` (`Ux 2.16e-6`, `Uy 3.49e-6`, `Uz 1.87e-6`, `p 2.29e-6`, `k 5.34e-7`, `omega 3.67e-7`) |
| Browser estimate (`Cd` / `Cl`) | `Cd = 0.2463`, `Cl = -0.0026`, Drag `256 N` (`7.1 kW`), Downforce `2.7 N` |

> **Caveat:** Browser **Fast** uses a light mesh (`layerCoverage = 0%`, prism layers `< 20%`). Treat these forces as exploratory browser estimates rather than validated vehicle aerodynamic loads; use a connected OpenFOAM backend for mesh-sensitivity and boundary-layer studies.

![EasyCFD Browser OpenFOAM Fast Aero Overview](easycfd-fast-overview.png)

![EasyCFD Browser OpenFOAM Fast Wake Scan](easycfd-fast-wake.png)
