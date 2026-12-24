# Porsche 718 Cayman GT4 RS (2022) — Sealed CFD Model

Watertight, exterior-preserving 6-part CFD assembly prepared from the user-supplied `2022_porsche_718_cayman_gt4_rs.glb` (Weissach Package) for external aerodynamics testing in EasyCFD.

> **Note:** This derived geometry is prepared from a user-supplied 3D model and is not covered by EasyCFD's MIT application license. Treat it as an exploratory visualization-derived CFD model rather than measured factory CAD.

## Files

| File | Description | Triangles | Volume | Status |
|---|---|---:|---:|---|
| `porsche_718_cayman_gt4_rs.blend` | Editable Blender 5.2 assembly matching the exported archive STLs (`m`, nose `−Y`, up `+Z`, transforms applied) | 223,216 | 5.388 m³ | Closed, 0 open / 0 non-manifold edges |
| `stl/body.stl` | Sealed single-solid exterior body shell preserving undertray, 4-strake rear diffuser, front splitter, NACA hood ducts, fender louvers, and side airbox intakes | 200,000 | 4.982 m³ | Watertight, consistent outward normals, 1 component |
| `stl/rear_wing.stl` | Separately sealed swan-neck rear wing assembly (airfoil blade, top brackets, swan-neck pylons, endplates) with CFD-safe minimum thickness (`≥ 3.5 mm`) | 14,000 | 0.015 m³ | Watertight, consistent outward normals, 1 component |
| `stl/wheel_front_left.stl` | Closed front-left tire envelope (Ø 0.684 m, `17.7 mm` arch clearance) | 2,304 | 0.087 m³ | Watertight, consistent outward normals, 1 component |
| `stl/wheel_front_right.stl` | Closed front-right tire envelope (Ø 0.684 m, `19.2 mm` arch clearance) | 2,304 | 0.087 m³ | Watertight, consistent outward normals, 1 component |
| `stl/wheel_rear_left.stl` | Closed rear-left tire envelope (Ø 0.691 m, `21.0 mm` arch clearance) | 2,304 | 0.109 m³ | Watertight, consistent outward normals, 1 component |
| `stl/wheel_rear_right.stl` | Closed rear-right tire envelope (Ø 0.691 m, `20.9 mm` arch clearance) | 2,304 | 0.109 m³ | Watertight, consistent outward normals, 1 component |
| `validation_report.json` | Automated watertightness, winding, component, EasyCFD open-edge, and exterior fidelity checks | — | — | Body median `0.012 mm` / `0.026°` (archive), `0.031 mm` / `0.107°` (web) |

## Using in EasyCFD

The model is EasyCFD's default official example model (**718 GT4 RS**), served from the pre-oriented web STLs under [`web/public/gt4rs/`](../../../web/public/gt4rs/):

- `body.stl` (`100,000` triangles), `rear_wing.stl` (`9,000` triangles), and four `2,304`-triangle closed tire envelopes (`118,216` triangles with wing / `109,216` without wing), rotated `−90°` about Z to nose `−X`, `+Z` up, `10 mm` road clearance (`4.455 × 1.997 × 1.284 m`, projected frontal area `2.02 m²`).
- Separate display-only glTF 2.0 studio trims (`trim.glb` attached to `body` and `wing_trim.glb` attached to `rear_wing`) render Weissach carbon panels, cabin glass, smoked lenses, grilles, badges, and diffuser/splitter accents without entering the solver; toggling **Rear wing** off removes both `rear_wing.stl` and `wing_trim.glb`.

To import the full 223k-triangle archive STLs under `stl/` manually instead, import all six files together:

- **File units:** `m`
- **Nose points to:** `−Y`
- **Up is:** `+Z`
- **Height above road / clearance:** `10 mm` (`0.01 m`, default)
- **Wheel roles:** All four `wheel_*.stl` parts auto-detect as **Wheel** (`342 mm` front radius, `346 mm` rear radius), producing **`Closed geometry · 6 parts · 4 wheels`** with zero errors and zero warnings.
