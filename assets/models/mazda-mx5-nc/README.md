# Mazda MX-5 NC — Sealed CFD Model & Studio Exterior

Watertight, exterior-preserving 5-part CFD assembly and matching PBR studio exterior prepared from `2009_mazda_miata_mx-5_roadster.glb` for external aerodynamics testing in EasyCFD.

> **License (CC BY 4.0 — not MIT):** This derived geometry is adapted from [2009 Mazda Miata MX-5 Roadster](https://sketchfab.com/3d-models/2009-mazda-miata-mx-5-roadster-96056443d55c4afaa90099e9e1d45d9b) by [Res1n](https://sketchfab.com/Res1n), licensed under [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/). It is **not** covered by EasyCFD's MIT application license. See [`ATTRIBUTION.md`](ATTRIBUTION.md) for the full attribution and modification log.

## Files

| File | Description | Triangles | Status |
|---|---|---:|---|
| `mazda_mx5_nc.blend` | Editable Blender 4.5 project with `CFD_Solids` and `Studio_Exterior` collections (`m`, nose `−Y`, up `+Z`, `z_min = 0`) | 94,862 CFD / 185,029 Studio | Closed CFD solids, 0 open / 0 non-manifold edges |
| [`web/public/mx5nc/body.stl`](../../../web/public/mx5nc/body.stl) | Sealed single-solid exterior body shell (`4.0117 m³`, nose `−X`, up `+Z`, `10 mm` clearance) | 77,582 | Watertight, 0 self-intersections, 1 component |
| [`web/public/mx5nc/wheel_front_left.stl`](../../../web/public/mx5nc/wheel_front_left.stl) | Closed front-left wheel envelope (R `0.3136 m`, clearance `6.62 mm`) | 4,320 | Watertight, 0 self-intersections, Euler `+2` |
| [`web/public/mx5nc/wheel_front_right.stl`](../../../web/public/mx5nc/wheel_front_right.stl) | Closed front-right wheel envelope (R `0.3136 m`, clearance `6.60 mm`) | 4,320 | Watertight, 0 self-intersections, Euler `+2` |
| [`web/public/mx5nc/wheel_rear_left.stl`](../../../web/public/mx5nc/wheel_rear_left.stl) | Closed rear-left wheel envelope (R `0.3136 m`, clearance `5.25 mm`) | 4,320 | Watertight, 0 self-intersections, Euler `+2` |
| [`web/public/mx5nc/wheel_rear_right.stl`](../../../web/public/mx5nc/wheel_rear_right.stl) | Closed rear-right wheel envelope (R `0.3136 m`, clearance `5.29 mm`) | 4,320 | Watertight, 0 self-intersections, Euler `+2` |
| [`web/public/mx5nc/exterior.glb`](../../../web/public/mx5nc/exterior.glb) & `wheel_*.glb` | Display-only PBR studio exterior (16 original glTF materials; excluded from OpenFOAM) | 185,029 | Exact PBR exterior registration (`0.31 mm` body) |
| `manifest.json` | Source SHA-256, wheel geometry, clearances, and per-zone surface fidelity report | — | Median surface deviation `0.023–0.220 mm` |
| `ATTRIBUTION.md` | Full CC BY 4.0 notice and list of geometry modifications | — | Preserved in all `.glb` and `.stl` headers |

## Using in EasyCFD

The model is selectable directly from EasyCFD's launch wind tunnel (**MX-5 NC** next to **718 GT4 RS** and **911 Turbo S**), served from [`web/public/mx5nc/`](../../../web/public/mx5nc/).

- **Assembled dimensions:** `3.996 × 1.896 × 1.215 m` (frontal area `1.62 m²`, `10 mm` road clearance).
- **Re-export from Blender:** Rotate the `−Y`-facing `CFD_Solids` collection `−90°` about Z and raise by `+10 mm` when exporting to `web/public/mx5nc/*.stl`; apply the same transform to `Studio_Exterior` for `web/public/mx5nc/*.glb` and keep it out of the STLs.
- **Reproducible build script:** [`scripts/models/build_mx5_nc.py`](../../../scripts/models/build_mx5_nc.py).

See [`docs/mazda-mx5-nc/README.md`](../../../docs/mazda-mx5-nc/README.md) for visual side-by-side comparisons, approximations, and Browser OpenFOAM **Fast** verification results.
