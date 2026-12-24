# Mazda MX-5 NC 3D Model Attribution (CC BY 4.0)

The Mazda MX-5 NC geometry in this folder (`body.stl`, `wheel_*.stl`, `exterior.glb`, `wheel_*.glb`, and `assets/models/mazda-mx5-nc/mazda_mx5_nc.blend`) is adapted from a Creative Commons Attribution 4.0 International licensed 3D model and is **not** covered by EasyCFD's MIT license.

- **Title**: 2009 Mazda Miata MX-5 Roadster
- **Author**: [Res1n](https://sketchfab.com/Res1n)
- **Source**: https://sketchfab.com/3d-models/2009-mazda-miata-mx-5-roadster-96056443d55c4afaa90099e9e1d45d9b
- **License**: [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/)
- **Source SHA-256**: `ff211e4f9b95a748c91c29d8e6029cbd6bf863c21f628deefa7f93085b1d9c55`

## Summary of Modifications

1. Normalized coordinates from centimetres (+X nose) to metres (nose toward −X, +Z up, centred in X/Y, lowest tire point raised to Z = +0.010 m).
2. Sealed the interior volume strictly from inside (underbody openings, front grille mouth, wheel wells) to produce a watertight, single-component CFD body solid (`body.stl`, 77,582 triangles, 0 open edges, 0 self-intersections) while keeping the exterior contour aligned to the original GLB (`0.023–0.22 mm` median deviation on primary panels; thin whip radio antenna omitted from the CFD solid).
3. Generated four separate watertight revolved rotating wheel solids (`wheel_*.stl`, 4,320 triangles each, 94,862 total CFD triangles) with 5.25–6.62 mm clearance to the body.
4. Exported studio preview GLBs (`exterior.glb` and four spinning `wheel_*.glb` files) preserving all 16 original PBR materials, undecimated tires, crisp badges/grille/alloys, calibrated matte rubber/fabric clearcoat, and embedded CC BY 4.0 `asset.copyright` and `asset.extras` headers.
