# Porsche 911 Turbo S (992) — Exterior-Preserving Sealing & EasyCFD Verification

Prepared from a user-supplied WIP Blender model (`porsche-911-turbo-s-992-wip.zip` → `source/porsche 911 turbo s.blend`) with the explicit goal of **sealing the hollow interior while preserving the exact exterior shape**, then validating it end-to-end in EasyCFD's Browser OpenFOAM engine.

The prepared Blender file and watertight STLs are stored under [`assets/models/porsche-911-turbo-s-992/`](../../assets/models/porsche-911-turbo-s-992/README.md). The preparation pipeline is reproduced by [`scripts/models/prepare_porsche_911_turbo_s_992.py`](../../scripts/models/prepare_porsche_911_turbo_s_992.py).

> **Licensing & scope:** This model is derived from a user-supplied WIP visualization file and is not covered by EasyCFD's MIT application license. Treat geometry and Browser OpenFOAM **Fast** forces as exploratory rather than validated factory CAD or wind-tunnel measurements.

---

## 1. Source inspection & scale calibration

The source `.blend` contained 78 scene objects (34 exterior body/glass/trim/underbody meshes with live `MIRROR`, `SUBSURF`, inward `SOLIDIFY` `offset=-1.0`, and `BEVEL` modifiers, plus mirrored front/rear multi-part wheels, brake discs/calipers, and small decals).

- **Hollow shell & leaks:** Internal emissive leak-glow and centerline cutaway inspections showed an enclosed underbody/wheelhouse pan (`Cube.009`) and outer SubD body shell with leaks through the rear decklid louver slots (`Cube.003`), front bumper side intake corners (`Cube.004`), wheel-arch lip gaps between `Cube.009` and the outer fenders, and small panel seams.
- **Exact 2:3 → 1:1 scale factor:** Original scene dimensions were `3.033 × 1.349 × 0.863 m` (wheelbase `1.627 m`, front tire Ø `0.458 m`, rear tire Ø `0.477 m`). Uniformly scaling by **`1.50×`** restores true 1:1 Porsche 911 Turbo S (992) dimensions:

| Dimension | Scaled model (1.50×) | Real 992 Turbo S reference |
|---|---:|---:|
| Length | **4.550 m** | 4.535 m |
| Width (with mirrors) | **2.026 m** | 2.024 m |
| Height | **1.294 m** | 1.303 m |
| Wheelbase | **2.440 m** | 2.450 m |
| Front tire diameter | **0.686 m** | 0.686 m (255/35 R20) |
| Rear tire diameter | **0.716 m** | 0.722 m (315/30 R21) |
| Projected frontal area | **2.08 m²** | 2.07 m² |

---

## 2. Exterior-preserving sealing pipeline

To seal the hollow interior without rounding sharp 992 bodywork lines, spoiler lips, intakes, or mirrors:

1. **High-resolution SubD reference export:** Evaluated all 34 exterior body, window, mirror, intake, diffuser, and underbody objects at `SUBSURF` level 2 (keeping inward-offset `SOLIDIFY` on for voxelization, and disabling `SOLIDIFY` separately to extract the pure outer skin target).
2. **Two-level strictly-interior core fill (`3.5 mm` pitch):**
   - *Level 1:* Dilate (`r=4`, 14 mm) → 3D flood-fill (`binary_fill_holes`, capturing `4.825 m³` interior volume) → erode (`r=7`, 24.5 mm), yielding a strictly-interior solid core (`5.232 m³`) inset at least `10.5 mm` inside the car everywhere—eliminating any possibility of protruding baffle corners.
   - *Level 2:* Union the original exterior shell with the strictly-interior core (`shell | core`) and seal only the remaining ≤10.5 mm skin-to-core seams with a small closing radius (`r=2`, 7 mm). Front bumper horizontal slats, rear decklid louver fins, quad exhausts, and Turbo side intakes remain crisp and recessed.
3. **Wheelhouse clearance:** Enforced ≥12 mm radial clearance inside the dark upper-inner front wheel wells (`11.60 mm` final L/R symmetric clearance after projection; rear clearance was naturally `23.08 / 23.05 mm`) without modifying the visible outer fender arches.
4. **SubD outer-surface projection & strict 2-manifold decimation:** Extracted the anti-aliased isosurface (`sigma=1.0`, `vtkFlyingEdges3D`), projected vertices back onto the original SubD outer skin with outward-normal and fold-over guards plus tangential-only relaxation, decimated from `5.27M` → `239,998` triangles using Blender's strict 2-manifold QEM Collapse modifier (`0` open edges, `0` non-manifold edges, `1` closed component), and applied a final gentle guarded snap pass.
5. **Closed wheel envelopes:** Built four symmetric, closed revolved tire envelopes matching the exact outer tread and sidewall profiles of the source tires with a recessed outer wheel dish (`2,816` triangles per wheel).

### Surface fidelity & mesh validation

Measured across 10,000 area-weighted face samples against the original SubD level-2 outer surface ([`surface_fidelity_report.json`](../../assets/models/porsche-911-turbo-s-992/surface_fidelity_report.json)):

| Diagnostic | Result |
|---|---:|
| Body triangles / total assembly triangles | `239,998` / `251,262` |
| Watertight / winding consistent / components | `True` / `True` / `1` per part (`0` open, `0` non-manifold) |
| Body volume | `5.486 m³` |
| Sealed → Original distance (median / P90 / P95) | **`0.021 mm`** / **`0.070 mm`** / **`0.696 mm`** |
| Sealed → Original face-normal difference (median / P90) | **`0.056°`** / **`1.72°`** |
| Wheel-to-body minimum clearance (FL / FR / RL / RR) | `11.60` / `11.60` / `23.08` / `23.05 mm` |

### Geometry approximations affecting interpretation

- Open-spoke wheel rims and brake rotors/calipers are replaced by closed axisymmetric tire envelopes with a recessed dish for EasyCFD's `rotatingWallVelocity` wheel boundary condition.
- Microscopic open decals (`logo_all_LOGO1_0.002`, `metal_parts_rim_chrome_0.001`), open windshield wipers (`reisin_all_reisin_0.002`/`.003`), and internal hidden cabin/headlight shells (`Cube.018`, `plastic_exterior_bl_pl_M_ext_0`) are omitted.
- Front bumper intakes and rear decklid louver slots are backed solidly ~10–15 mm behind the vanes rather than modelling internal radiator or engine-bay through-flow.

---

## 3. Visual verification (Original vs. Sealed, flat shading)

Each row shows **Original exterior** (left), **Sealed watertight v2** (center), and **4× amplified pixel difference** (right, black = identical):

![Front 3/4, Rear 3/4, and Side comparison](comparison-sheet-1.png)

![Front, Rear, and Top comparison](comparison-sheet-2.png)

![Underbody, Front Bumper, and Rear Louvers comparison](comparison-sheet-3.png)

![Rear Diffuser, Side Turbo Intake, and Front Wheel Arch comparison](comparison-sheet-4.png)

Centerline cutaway (`X = 0`) showing a single continuous closed shell with zero internal cavities or duplicate backfaces:

![Centerline cutaway](sealed-cutaway-x0.png)

---

## 4. EasyCFD Browser OpenFOAM verification (`Fast`)

Verified end-to-end by importing all five STLs (`m`, `−Y` nose, `+Z` up, `10 mm` road clearance) into EasyCFD's web UI and running **Browser OpenFOAM · Fast** (`100 km/h`, `0°` yaw, rolling road + rotating wheels, reference area `2.08 m²`, `300` iterations). Full metrics are saved in [`easycfd-fast-results.json`](easycfd-fast-results.json).

| Quantity | Result |
|---|---:|
| Geometry import check | **Closed geometry · 5 parts · 4 wheels** (`0` errors, `0` warnings) |
| Volume cells | `58,833` |
| `checkMesh -allTopology -meshQuality` | **`Mesh OK.`** (`1` region, `0` failed quality checks, max non-ortho `62.5°`, max skewness `3.51`) |
| Residual convergence & force settling | **Passed** (`p: 2.1e-5`, `Ux: 7.6e-6`, `k: 1.2e-5`, `omega: 1.3e-6`; `±0.001` last-50-iter band) |
| Total browser wall time (mesh + check + 300 iters + sample) | `64.2 s` (Apple M1) |
| Drag / Cd (exploratory Fast) | `386.5 N` / `Cd = 0.3930` (`CdA = 0.818 m²`; body `270.3 N`, wheels `116.2 N`) |
| Lift / Cl (exploratory Fast) | `+321.2 N` lift / `Cl = +0.3266` (front `+244.8 N`, rear `+76.4 N`) |
| Retained boundary-layer coverage | `0%` (expected for Browser Fast; refine before design comparisons) |

![EasyCFD geometry import](easycfd-import-3d.png)

![EasyCFD Aero Overview](easycfd-fast-overview.png)

![EasyCFD Surface Pressure](easycfd-fast-pressure.png)

![EasyCFD Centerline Velocity Slice](easycfd-fast-slice.png)

---

## 5. Built-in EasyCFD example model (`web/public/porsche911/`)

The Porsche 911 Turbo S (992) is also wired directly into EasyCFD's interactive launch wind tunnel as an official selectable example model alongside the Porsche 718 Cayman GT4 RS:

- **Solver STLs (`web/public/porsche911/*.stl`):** Exact `−90°` Z-rotated, `+10 mm` clearance web copy (`body.stl` strictly 2-manifold decimated to `110,000` triangles, `5.25 MiB`, `0.041 mm` median / `0.264 mm` P99 deviation vs. the 240k archive; plus the four `2,816`-triangle wheels = `121,264` total triangles; `0` open edges, `watertight = True`).
- **Display-only studio trim (`web/public/porsche911/trim.glb`, `292 KiB`) & poster (`preview.webp`):** Renders dark glass, headlights, glowing crimson rear lightbar, black front/side intakes, rear louvers, diffuser, and exhaust rings in preview/setup mode (automatically hidden in Mesh wireframe and surface Cp/friction views and excluded from OpenFOAM).

![EasyCFD launch wind tunnel with selectable official Porsche example models](easycfd-launch-selector.png)
