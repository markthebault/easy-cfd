# Porsche 911 Turbo S (992) — Sealed CFD Model

Watertight, exterior-preserving 5-part CFD assembly prepared from the user-supplied `porsche-911-turbo-s-992-wip.zip` (`source/porsche 911 turbo s.blend`) for external aerodynamics testing in EasyCFD.

> **Note:** This derived geometry is prepared from a user-supplied WIP model and is not covered by EasyCFD's MIT application license. Treat it as an exploratory visualization-derived CFD model rather than measured factory CAD.

## Files

| File | Description | Triangles | Volume | Status |
|---|---|---:|---:|---|
| `porsche_911_turbo_s_992_sealed.blend` | Editable Blender 5.2 assembly matching the exported STLs (`m`, nose `−Y`, up `+Z`, transforms applied) | 251,262 | 5.877 m³ | Closed, 0 open / 0 non-manifold edges |
| `stl/body.stl` | Sealed single-solid exterior body shell | 239,998 | 5.486 m³ | Watertight, consistent outward normals, 1 component |
| `stl/wheel_front_left.stl` | Closed front-left tire envelope (Ø 0.686 m) | 2,816 | 0.091 m³ | Watertight, consistent outward normals, 1 component |
| `stl/wheel_front_right.stl` | Closed front-right tire envelope (Ø 0.686 m) | 2,816 | 0.091 m³ | Watertight, consistent outward normals, 1 component |
| `stl/wheel_rear_left.stl` | Closed rear-left tire envelope (Ø 0.716 m) | 2,816 | 0.104 m³ | Watertight, consistent outward normals, 1 component |
| `stl/wheel_rear_right.stl` | Closed rear-right tire envelope (Ø 0.716 m) | 2,816 | 0.104 m³ | Watertight, consistent outward normals, 1 component |
| `mesh_validation.json` | Automated watertightness, winding, component, and EasyCFD open-edge checks | — | — | `all_ok: true` |
| `surface_fidelity_report.json` | 10,000-sample distance & normal deviation against original SubD outer skin | — | — | Median `0.021 mm` / `0.056°` |

## Using in EasyCFD

The model is selectable directly from EasyCFD's launch wind tunnel (**911 Turbo S** next to **718 GT4 RS**), served from the pre-oriented web STLs under [`web/public/porsche911/`](../../../web/public/porsche911/) (`110,000`-triangle watertight body + four `2,816`-triangle wheels rotated `−90°` about Z to nose `−X`, `+Z` up, `10 mm` clearance; median decimation error `0.041 mm` vs. the 240k archive) plus a display-only `trim.glb` that does not enter the solver.

To import the full 251k-triangle archive STLs under `stl/` manually instead, import all five files together:

- **File units:** `m`
- **Nose points to:** `−Y`
- **Up is:** `+Z`
- **Height above road / clearance:** `10 mm` (`0.01 m`, default)
- **Wheel roles:** All four `wheel_*.stl` parts auto-detect as **Wheel** (`343 mm` front radius, `358 mm` rear radius), producing **`Closed geometry · 5 parts · 4 wheels`** with assembled dimensions **`4.55 × 2.03 × 1.29 m`** and projected frontal area **`2.08 m²`**.

See [docs/porsche-911-turbo-s-992/README.md](../../../docs/porsche-911-turbo-s-992/README.md) for visual before/after comparisons, preparation methodology, approximations, and EasyCFD Browser OpenFOAM **Fast** verification results.
