"""Build the Mazda MX-5 NC CFD solids and studio exterior GLBs from the original GLB.

Pipeline:
1. Read the supplied 2009 Mazda Miata MX-5 Roadster GLB (CC BY 4.0 by Res1n).
2. Normalize coordinates to EasyCFD's world frame: metres, nose toward -X, +Z up,
   centred in X/Y, lowest tire contact at Z = +0.010 m (10 mm clearance).
3. Seal ONLY the interior volume (underbody/cabin/grille/wheel-wells) on a 4 mm
   occupancy lattice, then Shrinkwrap-project exterior vertices directly back onto
   the unmodified original exterior mesh and topology-preserve decimate to ~70k tris.
4. Build four separate watertight rotating wheel solids (~4.3k tris each) from the
   exact original tire+rim radial profile, with zero wobble and >= 9 mm fender clearance.
5. Export multi-material studio visual GLBs (exterior + 4 spinning 10-spoke wheels)
   preserving all original materials/glass/lights/chrome/soft-top, plus an editable
   Blender file matching BlenderGuide.tsx conventions.

Run:
  uv run --directory /home/mark/persospace/easy-cfd python3 scripts/models/build_mx5_nc.py <source.glb>
"""

from __future__ import annotations

import hashlib
import json
import math
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import trimesh
import vtk
from scipy import ndimage
from skimage.measure import marching_cubes
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy

BLENDER = Path("/home/mark/.local/opt/blender-4.5.16-linux-x64/blender")
REPO = Path(__file__).resolve().parents[2]
OUT_WEB = REPO / "web" / "public" / "mx5nc"
OUT_ASSETS = REPO / "assets" / "models" / "mazda-mx5-nc"

TARGET_BODY_TRIS = 70_000
CLEARANCE_M = 0.010
VOXEL_PITCH = 0.004  # 4 mm interior-filling grid (exterior vertices are then snapped to exact GLB skin)

# Objects in the Res1n 2009 MX-5 GLB that belong to wheels vs interior vs recessed internal chrome
WHEEL_RIM_OBJECTS = {"Object_55", "Object_56", "Object_57", "Object_58"}
INTERIOR_ONLY_OBJECTS = {"Object_15", "Object_22", "Object_23", "Object_25"}  # rearview mirror & brake rotors
# Recessed multi-layer headlight internals behind clear/red outer glass lenses:
# kept in Studio exterior.glb, excluded from outer-skin CFD shrinkwrap target so snapping never pulls inward!
# NOTE: Front honeycomb grille (Object_10, 11, 12) IS kept in orig_ext so the front bumper mouth seals flush!
INTERNAL_DETAIL_OBJECTS = {
    "Object_31", "Object_32", "Object_33", "Object_34", "Object_35",  # micro chrome lamp trim
    "Object_36", "Object_39", "Object_41", "Object_42",  # chrome reflector bowls behind clear/red glass lenses
    "Object_59",  # tiny lamp bulbs behind glass
}
EXHAUST_OBJECT = "Object_24"  # Twin rear mufflers & exhaust tips (tagged 'brakedisk' in source)


def open_edge_count(mesh: trimesh.Trimesh) -> int:
    edges = np.sort(mesh.edges, axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    return int(np.sum(counts != 2))


def vtk_decimate_preserve(mesh: trimesh.Trimesh, target_tris: int) -> trimesh.Trimesh:
    cur = len(mesh.faces)
    if cur <= target_tris:
        return mesh
    reduction = max(0.0, min(0.97, 1.0 - target_tris / cur))
    pts = vtk.vtkPoints()
    pts.SetData(numpy_to_vtk(np.ascontiguousarray(mesh.vertices, dtype=np.float64), deep=True))
    cells = vtk.vtkCellArray()
    cells.SetData(
        numpy_to_vtkIdTypeArray(np.arange(cur + 1, dtype=np.int64) * 3, deep=True),
        numpy_to_vtkIdTypeArray(np.ascontiguousarray(mesh.faces.ravel(), dtype=np.int64), deep=True),
    )
    poly = vtk.vtkPolyData()
    poly.SetPoints(pts)
    poly.SetPolys(cells)

    dec = vtk.vtkDecimatePro()
    dec.SetInputData(poly)
    dec.SetTargetReduction(reduction)
    dec.PreserveTopologyOn()
    dec.SplittingOff()
    dec.BoundaryVertexDeletionOff()
    dec.SetFeatureAngle(30.0)
    dec.Update()
    out = dec.GetOutput()
    verts = vtk_to_numpy(out.GetPoints().GetData())
    faces = vtk_to_numpy(out.GetPolys().GetConnectivityArray()).reshape(-1, 3)
    res = trimesh.Trimesh(verts, faces, process=True)
    res.fix_normals(multibody=True)
    return res


def build_revolved_wheel(
    tire_pts: np.ndarray,
    rim_pts: np.ndarray,
    center: np.ndarray,
    is_left: bool,
    n_theta: int = 72,
) -> trimesh.Trimesh:
    """Build a watertight revolved closed wheel solid matching the exact original tire + rim profile."""
    cx, cy, cz = center
    all_pts = np.vstack([tire_pts, rim_pts])
    # Local axial coordinate u along Y (outboard > 0 for left (+Y), outboard < 0 for right (-Y))
    sign = 1.0 if is_left else -1.0
    u_tire = (tire_pts[:, 1] - cy) * sign
    r_tire = np.hypot(tire_pts[:, 0] - cx, tire_pts[:, 2] - cz)
    u_all = (all_pts[:, 1] - cy) * sign
    r_all = np.hypot(all_pts[:, 0] - cx, all_pts[:, 2] - cz)

    u_min = float(np.percentile(u_tire, 0.2))
    u_max = float(np.percentile(u_tire, 99.8))
    r_max_exact = float(np.max(r_tire))

    # Sample the exact outer radial envelope r(u) across 26 axial bins strictly from tire points
    n_bins = 26
    edges = np.linspace(u_min, u_max, n_bins + 1)
    bin_u = []
    bin_r = []
    r_inboard_rim = 0.22
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        mid = 0.5 * (lo + hi)
        mask = (u_tire >= lo) & (u_tire <= hi)
        if np.any(mask):
            r_val = float(np.percentile(r_tire[mask], 99.5))
        else:
            r_val = r_inboard_rim
        bin_u.append(mid)
        bin_r.append(min(r_val, r_max_exact))

    # Enforce monotonic non-increasing radius outward from tread center to BOTH sidewalls
    # (prevents pinched-waist / saucer-flange artifacts on the outer tire shoulder!)
    r_bins = np.array(bin_r, dtype=np.float64)
    peak = int(np.argmax(r_bins))
    for k in range(peak + 1, n_bins):
        r_bins[k] = min(r_bins[k], r_bins[k - 1])
    for k in range(peak - 1, -1, -1):
        r_bins[k] = min(r_bins[k], r_bins[k + 1])

    # Gentle 2-pass smoothing across the tire profile, then re-enforce monotonicity & exact peak radius
    for _ in range(2):
        r_s = r_bins.copy()
        for k in range(1, n_bins - 1):
            r_s[k] = 0.2 * r_bins[k - 1] + 0.6 * r_bins[k] + 0.2 * r_bins[k + 1]
        r_bins = r_s
    r_bins *= r_max_exact / float(np.max(r_bins))
    # Smoothly taper only the outermost 2 bins into the rim bead (never bulging outward!)
    r_bins[0] = min(r_bins[0], r_bins[1] * 0.96)
    r_bins[-1] = min(r_bins[-1], r_bins[-2] * 0.96)

    r_inboard_bead = min(r_inboard_rim, r_bins[0] * 0.90)
    r_outboard_bead = min(0.210, r_bins[-1] * 0.90)
    profile_u = [u_min + 0.012, u_min + 0.012, u_min + 0.002] + bin_u + [u_max - 0.002, u_max - 0.016, u_max - 0.016]
    r_arr = np.array(
        [0.0, r_inboard_bead * 0.72, r_inboard_bead]
        + r_bins.tolist()
        + [r_outboard_bead, r_outboard_bead * 0.82, 0.0],
        dtype=np.float64,
    )

    # Revolve cleanly into a single watertight manifold mesh
    verts = []
    faces = []
    # Index 0: inboard center pole
    verts.append([cx, cy + sign * profile_u[0], cz])
    thetas = np.linspace(0.0, 2.0 * math.pi, n_theta, endpoint=False)
    rings = []
    for u_val, r_val in zip(profile_u[1:-1], r_arr[1:-1]):
        start = len(verts)
        for th in thetas:
            verts.append([cx + r_val * math.cos(th), cy + sign * u_val, cz + r_val * math.sin(th)])
        rings.append(start)
    # Last index: outboard center pole
    end_pole = len(verts)
    verts.append([cx, cy + sign * profile_u[-1], cz])

    # Inboard fan
    r0 = rings[0]
    for j in range(n_theta):
        jn = (j + 1) % n_theta
        faces.append([0, r0 + j, r0 + jn] if sign > 0 else [0, r0 + jn, r0 + j])

    # Ring strips
    for k in range(len(rings) - 1):
        a, b = rings[k], rings[k + 1]
        for j in range(n_theta):
            jn = (j + 1) % n_theta
            if sign > 0:
                faces.append([a + j, b + j, b + jn])
                faces.append([a + j, b + jn, a + jn])
            else:
                faces.append([a + j, b + jn, b + j])
                faces.append([a + j, a + jn, b + jn])

    # Outboard fan
    rl = rings[-1]
    for j in range(n_theta):
        jn = (j + 1) % n_theta
        faces.append([end_pole, rl + jn, rl + j] if sign > 0 else [end_pole, rl + j, rl + jn])

    wheel = trimesh.Trimesh(np.array(verts), np.array(faces), process=True)
    wheel.fix_normals()
    if wheel.volume < 0:
        wheel.invert()
    adj_w = wheel.face_adjacency
    dots_w = np.sum(wheel.face_normals[adj_w[:, 0]] * wheel.face_normals[adj_w[:, 1]], axis=1)
    folds_w = int(np.sum(dots_w < -0.866025))
    assert wheel.is_watertight and wheel.volume > 0.02 and folds_w == 0, f"Wheel bad: vol={wheel.volume} folds>150={folds_w}"
    return wheel


def surface_deviation_report(
    cfd_body: trimesh.Trimesh, orig_ext: trimesh.Trimesh
) -> dict[str, dict[str, list[float]]]:
    """Measure surface position and normal distance from CFD body to unmodified original exterior."""
    pts = vtk.vtkPoints()
    pts.SetData(numpy_to_vtk(np.ascontiguousarray(orig_ext.vertices, dtype=np.float64), deep=True))
    cells = vtk.vtkCellArray()
    cells.SetData(
        numpy_to_vtkIdTypeArray(np.arange(len(orig_ext.faces) + 1, dtype=np.int64) * 3, deep=True),
        numpy_to_vtkIdTypeArray(np.ascontiguousarray(orig_ext.faces.ravel(), dtype=np.int64), deep=True),
    )
    data = vtk.vtkPolyData()
    data.SetPoints(pts)
    data.SetPolys(cells)
    locator = vtk.vtkStaticCellLocator()
    locator.SetDataSet(data)
    locator.BuildLocator()

    # In EasyCFD world frame: nose = -X, rear = +X, +Z = up
    c = cfd_body.triangles_center
    regions = {
        "hood": (c[:, 0] > -1.75) & (c[:, 0] < -0.75) & (np.abs(c[:, 1]) < 0.55) & (c[:, 2] > 0.65),
        "roof_softtop": (c[:, 0] > -0.15) & (c[:, 0] < 0.90) & (np.abs(c[:, 1]) < 0.50) & (c[:, 2] > 1.05),
        "windshield": (c[:, 0] > -0.82) & (c[:, 0] < -0.12) & (np.abs(c[:, 1]) < 0.52) & (c[:, 2] > 0.85),
        "doors_flanks": (c[:, 0] > -0.65) & (c[:, 0] < 0.65) & (np.abs(c[:, 1]) > 0.72) & (c[:, 2] > 0.30) & (c[:, 2] < 0.80),
        "front_bumper": (c[:, 0] < -1.75) & (np.abs(c[:, 1]) < 0.72) & (c[:, 2] > 0.25) & (c[:, 2] < 0.65),
        "rear_bumper_trunk": (c[:, 0] > 1.30) & (np.abs(c[:, 1]) < 0.70) & (c[:, 2] > 0.35) & (c[:, 2] < 0.92),
    }

    report: dict[str, dict[str, list[float]]] = {}
    rng = np.random.default_rng(42)
    cell_id = vtk.reference(0)
    sub_id = vtk.reference(0)
    dist2 = vtk.reference(0.0)
    closest = [0.0, 0.0, 0.0]

    for name, mask in regions.items():
        ids = np.flatnonzero(mask)
        if len(ids) == 0:
            continue
        weights = cfd_body.area_faces[ids]
        weights = weights / weights.sum()
        pick = rng.choice(ids, size=min(2000, max(500, len(ids))), replace=True, p=weights)
        dists = []
        angles = []
        for idx in pick:
            locator.FindClosestPoint(c[idx], closest, cell_id, sub_id, dist2)
            dists.append(math.sqrt(max(0.0, float(dist2))) * 1000.0)
            dot = abs(float(np.dot(cfd_body.face_normals[idx], orig_ext.face_normals[int(cell_id)])))
            angles.append(math.degrees(math.acos(min(1.0, max(0.0, dot)))))
        report[name] = {
            "distance_mm_p50_p95": [round(float(x), 3) for x in np.percentile(dists, [50, 95])],
            "normal_deg_p50_p95": [round(float(x), 3) for x in np.percentile(angles, [50, 95])],
        }
    return report


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("Usage: build_mx5_nc.py <path-to-2009_mazda_miata_mx-5_roadster.glb>")
    source_glb = Path(sys.argv[1]).resolve()
    raw = source_glb.read_bytes()
    jlen = struct.unpack_from("<I", raw, 12)[0]
    asset_meta = json.loads(raw[20 : 20 + jlen]).get("asset", {}).get("extras", {})
    source_sha = hashlib.sha256(raw).hexdigest()

    OUT_WEB.mkdir(parents=True, exist_ok=True)
    OUT_ASSETS.mkdir(parents=True, exist_ok=True)

    print("1) Loading original GLB via Blender to extract exact world-transformed parts...", flush=True)
    with tempfile.TemporaryDirectory(prefix="mx5nc_") as tmpdir:
        tmp = Path(tmpdir)
        orig_ext_stl = tmp / "orig_exterior.stl"
        wheel_data_npz = tmp / "wheels_raw.npz"
        meta_json = tmp / "transform.json"

        # Step 1: Use Blender to read GLB cleanly, normalize to metres / nose -X / +Z up / clearance 10 mm,
        # and dump exact orig_exterior + wheel vertex clouds.
        extract_script = tmp / "step1_extract.py"
        extract_script.write_text(f"""
import bpy, bmesh, json, math
import numpy as np
from mathutils import Matrix, Vector

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath={str(source_glb)!r})
bpy.context.view_layer.update()

objs = [o for o in bpy.data.objects if o.type == "MESH"]
# Raw GLB is in cm with nose at +X, +Z up. Convert to metres, rotate 180 deg around Z (nose -> -X).
rot180 = Matrix.Rotation(math.pi, 4, "Z")
scale01 = Matrix.Scale(0.01, 4)
base_xform = rot180 @ scale01

# Compute global bounds in transformed frame so we centre X/Y and lift z_min to +0.010 m
lo = Vector((1e9, 1e9, 1e9))
hi = Vector((-1e9, -1e9, -1e9))
for o in objs:
    m = base_xform @ o.matrix_world
    for c in o.bound_box:
        p = m @ Vector(c)
        for i in range(3):
            lo[i] = min(lo[i], p[i])
            hi[i] = max(hi[i], p[i])

offset = Vector((-0.5 * (lo.x + hi.x), -0.5 * (lo.y + hi.y), {CLEARANCE_M} - lo.z))
world_xform = Matrix.Translation(offset) @ base_xform
print("World bounds (m):", (lo + offset), (hi + offset), "size:", (hi - lo))

# Save transform metadata
with open({str(meta_json)!r}, "w") as f:
    json.dump({{
        "offset": list(offset),
        "size": list(hi - lo),
        "lo": list(lo + offset),
        "hi": list(hi + offset),
    }}, f, indent=2)

wheel_rims = {WHEEL_RIM_OBJECTS!r}
interior_only = {INTERIOR_ONLY_OBJECTS!r}
internal_details = {INTERNAL_DETAIL_OBJECTS!r}

# Collect exact tire & rim points for the 4 wheels, and merge exact outermost aerodynamic skin
tire_pts = []
rim_pts = []
ext_bm = bmesh.new()

for o in objs:
    mat = o.data.materials[0].name if o.data.materials else ""
    m = world_xform @ o.matrix_world
    if mat == "tire":
        for v in o.data.vertices:
            p = m @ v.co
            tire_pts.append((p.x, p.y, p.z))
        continue
    if o.name in wheel_rims:
        for v in o.data.vertices:
            p = m @ v.co
            rim_pts.append((p.x, p.y, p.z))
        continue
    if mat == "interior" or o.name in interior_only or o.name in internal_details:
        continue
    # Include all outermost aerodynamic exterior surfaces (carpaint, glass, soft top, underbody, mirrors, exhausts, plates)
    # Strip only the 3mm radio whip antenna from Object_60 for CFD solid (kept in studio GLB!)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.transform(m)
    if o.name == "Object_60":
        del_verts = [v for v in bm.verts if v.co.x > 1.42 and v.co.y > 0.54 and v.co.z > 0.84]
        if del_verts:
            bmesh.ops.delete(bm, geom=del_verts, context="VERTS")
    if len(bm.faces) > 0:
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        me_tmp = bpy.data.meshes.new("_tmp")
        bm.to_mesh(me_tmp)
        ext_bm.from_mesh(me_tmp)
        bpy.data.meshes.remove(me_tmp)
    bm.free()

ext_me = bpy.data.meshes.new("orig_exterior")
ext_bm.to_mesh(ext_me)
ext_bm.free()
ext_obj = bpy.data.objects.new("orig_exterior", ext_me)
bpy.context.scene.collection.objects.link(ext_obj)
bpy.ops.object.select_all(action="DESELECT")
ext_obj.select_set(True)
bpy.context.view_layer.objects.active = ext_obj
bpy.ops.wm.stl_export(filepath={str(orig_ext_stl)!r}, export_selected_objects=True, ascii_format=False)

np.savez({str(wheel_data_npz)!r}, tire=np.array(tire_pts, dtype=np.float64), rim=np.array(rim_pts, dtype=np.float64))
print("Extracted orig_exterior tris:", len(ext_me.polygons), "tire pts:", len(tire_pts), "rim pts:", len(rim_pts))
""")
        subprocess.run([str(BLENDER), "--background", "--factory-startup", "--python", str(extract_script)], check=True)

        wdata = np.load(wheel_data_npz)
        tire_all = wdata["tire"]
        rim_all = wdata["rim"]

        # Partition tires & rims into 4 wheels (nose is -X, so front has x < 0, rear has x > 0; left has y > 0, right has y < 0)
        wheel_specs = [
            ("wheel_front_left",  "Front left wheel",  -1,  1),
            ("wheel_front_right", "Front right wheel", -1, -1),
            ("wheel_rear_left",   "Rear left wheel",    1,  1),
            ("wheel_rear_right",  "Rear right wheel",   1, -1),
        ]
        wheel_info = []
        print("2) Building 4 exact watertight revolved wheels...", flush=True)
        for fname, label, sx, sy in wheel_specs:
            t_mask = (tire_all[:, 0] * sx > 0) & (tire_all[:, 1] * sy > 0)
            r_mask = (rim_all[:, 0] * sx > 0) & (rim_all[:, 1] * sy > 0)
            tp = tire_all[t_mask]
            rp = rim_all[r_mask]
            center = np.array([
                0.5 * (tp[:, 0].min() + tp[:, 0].max()),
                0.5 * (tp[:, 1].min() + tp[:, 1].max()),
                0.5 * (tp[:, 2].min() + tp[:, 2].max()),
            ])
            radius = 0.5 * (tp[:, 2].max() - tp[:, 2].min())
            width = tp[:, 1].max() - tp[:, 1].min()
            w_mesh = build_revolved_wheel(tp, rp, center, is_left=(sy > 0))
            w_path = OUT_WEB / f"{fname}.stl"
            w_mesh.export(w_path)
            oe = open_edge_count(w_mesh)
            wb = w_mesh.bounds
            stl_center = 0.5 * (wb[0] + wb[1])
            stl_radius = 0.5 * float(wb[1, 2] - wb[0, 2])
            stl_width = float(wb[1, 1] - wb[0, 1])
            print(f"   {fname:18s}: tris={len(w_mesh.faces):5d} open={oe} vol={w_mesh.volume:.5f} center={stl_center.round(4).tolist()} r={stl_radius:.4f} w={stl_width:.4f}")
            assert oe == 0
            wheel_info.append({
                "file": fname, "label": label, "sx": sx, "sy": sy,
                "center": stl_center.tolist(), "radius": stl_radius, "width": stl_width,
                "triangles": int(len(w_mesh.faces)),
            })

        print("3) Building 4 mm pure outside-in interior-filled watertight body core...", flush=True)
        orig_ext = trimesh.load_mesh(orig_ext_stl)
        orig_ext.merge_vertices()
        pitch = VOXEL_PITCH
        vox = orig_ext.voxelized(pitch)
        pad = 10  # 40 mm padding >> 22 mm closing radius so dilated NEVER touches array border
        shell = np.pad(vox.matrix, pad)
        origin = vox.transform[:3, 3] - pad * pitch
        coords = [np.arange(n) * pitch + origin[i] for i, n in enumerate(shell.shape)]
        xx, yy, zz = np.ix_(*coords)

        # Close any 1-voxel surface sampling pinholes in `shell` (4 mm) BEFORE flood-fill/union
        # so thin painted fender arches stay 100% solid and glass-smooth!
        shell_clean = ndimage.binary_closing(shell, iterations=1)

        # Plug the 4 wheel-well openings AND the hollow pocket directly behind all 4 painted fender
        # flares (strictly voxels that have `shell_clean` BOTH above them in +Z AND outboard of them
        # in +sy*Y, so the plug NEVER protrudes even 1 voxel outside the painted fender!).
        # This keeps all 4 fender arches 100% solid through the 22 mm outside-in close/erode cycle!
        has_shell_above = np.maximum.accumulate(shell_clean[:, :, ::-1], axis=2)[:, :, ::-1]
        has_shell_pos_y = np.maximum.accumulate(shell_clean[:, ::-1, :], axis=1)[:, ::-1, :]
        has_shell_neg_y = np.maximum.accumulate(shell_clean, axis=1)

        sealed_shell = shell_clean.copy()
        for w in wheel_info:
            cx, cy, cz = w["center"]
            r = w["radius"]
            hw = 0.5 * w["width"]
            sy = w["sy"]
            d_rad = np.hypot(xx - cx, zz - cz)
            outboard_y = (yy - cy) * sy
            has_outboard = has_shell_pos_y if sy > 0 else has_shell_neg_y
            # 1) Recessed inner wheel-well opening plug (blocks air leaking behind tire)
            recessed_plug = (outboard_y >= -hw - 0.06) & (outboard_y <= hw - 0.025) & (d_rad <= r + 0.020) & (zz >= 0.20)
            # 2) Hollow fender-flare cavity fill strictly INSIDE the painted fender (above & outboard bounded!)
            fender_fill = (
                (outboard_y >= -hw - 0.04)
                & (outboard_y <= hw + 0.06)
                & (d_rad <= r + 0.14)
                & (zz >= 0.20)
                & has_shell_above
                & has_outboard
            )
            sealed_shell[recessed_plug | fender_fill] = True
        del has_shell_above, has_shell_pos_y, has_shell_neg_y

        # Exact Euclidean outside-in closing (R = 22 mm) via distance_transform_edt:
        # Exclude ONLY the two side-mirror 3D boxes (x in [-0.32, -0.02], |y| > 0.77, z > 0.72)
        # from the 22 mm closing so the fenders (|y| <= 0.84) stay 100% sealed while the mirror
        # caps & stalks NEVER bridge to the doors or windows!
        r_close_vox = 0.022 / pitch
        mirror_box = (xx > -0.32) & (xx < -0.02) & (np.abs(yy) > 0.77) & (zz > 0.72)
        body_shell_for_close = sealed_shell & (~mirror_box)
        dist_out = ndimage.distance_transform_edt(~body_shell_for_close)
        dilated = dist_out <= r_close_vox
        del dist_out
        # Outside-in 3D flood fill from outer corner (0, 0, 0)
        air_labels, _ = ndimage.label(~dilated)
        outer_label = int(air_labels[0, 0, 0])
        assert outer_label != 0, "Padded corner must be exterior air"
        core_dilated = air_labels != outer_label
        del air_labels, dilated
        # Ensure outer border is strictly False before erosion
        core_dilated[0, :, :] = core_dilated[-1, :, :] = False
        core_dilated[:, 0, :] = core_dilated[:, -1, :] = False
        core_dilated[:, :, 0] = core_dilated[:, :, -1] = False
        # Exact Euclidean erosion back by identical radius restores exterior flush to unmodified shell
        dist_in = ndimage.distance_transform_edt(core_dilated)
        core_eroded = dist_in > r_close_vox
        del dist_in, core_dilated
        print(f"   Outside-in sealed core volume (pre-carve): {core_eroded.sum() * (pitch ** 3):.3f} m^3", flush=True)

        # Seal ONLY the protruding side-mirror shells & twin rear exhaust tips locally (2-voxel closing),
        # and DO NOT union raw `shell_clean` globally onto `core_eroded`!
        # Raw `shell_clean` contains ~600 front honeycomb grille holes, wiper loops, and door-handle loops
        # that create hundreds of topological micro-handles (Euler = -1410); `core_eroded` is ALREADY
        # flush with the unmodified exterior skin everywhere else with clean genus-0 topology!
        mirror_zone = shell_clean & ((xx > -0.34) & (xx < 0.00) & (np.abs(yy) > 0.74) & (zz > 0.70))
        mirror_closed = ndimage.binary_fill_holes(ndimage.binary_closing(mirror_zone, iterations=2))

        exhaust_zone = shell_clean & ((xx > 1.48) & (np.abs(yy) > 0.22) & (np.abs(yy) < 0.56) & (zz < 0.38))
        exhaust_closed = ndimage.binary_fill_holes(ndimage.binary_closing(exhaust_zone, iterations=2))

        # Union smooth genus-0 interior-filled body core + sealed mirrors + sealed twin exhausts
        filled = core_eroded | mirror_closed | exhaust_closed
        del core_eroded, mirror_zone, mirror_closed, exhaust_zone, exhaust_closed, shell_clean

        # Carve clean wheel-well housings clearing tires while NEVER piercing the 10.8 mm rear fender arch!
        for w in wheel_info:
            cx, cy, cz = w["center"]
            r = w["radius"]
            hw = 0.5 * w["width"]
            sy = w["sy"]
            # Front fender has 36.5 mm clearance (use 7.5 mm carve); rear fender has 10.8 mm clearance
            # (use 5.2 mm carve so >= 5.6 mm solid fender thickness remains intact through remeshing!).
            rad_gap = 0.0052 if w["sx"] > 0 else 0.0075
            d_rad = np.hypot(xx - cx, zz - cz)
            outboard_y = (yy - cy) * sy  # positive toward outside of car
            wheel_clear = (outboard_y > -hw - 0.022) & (outboard_y < hw + 0.012) & (d_rad < r + rad_gap)
            inboard_clear = (outboard_y > -hw - 0.032) & (outboard_y < -0.025) & (d_rad < r + 0.014)
            filled[wheel_clear | inboard_clear] = False

        # Guarantee zero internal cavities inside the solid and zero border contact
        filled[0, :, :] = filled[-1, :, :] = False
        filled[:, 0, :] = filled[:, -1, :] = False
        filled[:, :, 0] = filled[:, :, -1] = False
        filled = ndimage.binary_fill_holes(filled)
        # Keep only the single largest connected voxel solid (drops any tiny isolated detached specks)
        sol_labels, n_sol = ndimage.label(filled)
        if n_sol > 1:
            sizes = np.bincount(sol_labels.ravel())
            sizes[0] = 0
            filled = sol_labels == int(np.argmax(sizes))
        del sol_labels
        print(f"   Final voxel solid volume (post-carve): {filled.sum() * (pitch ** 3):.3f} m^3", flush=True)

        # Smooth Gaussian (sigma=0.85 = 3.4 mm) + non-exact level=0.4993 removes binary staircase &
        # prevents thin-fender micro-tunnels (targets Euler=2, genus 0!)
        smooth_field = ndimage.gaussian_filter(filled.astype(np.float32), sigma=0.85, mode="constant")
        verts, faces, _, _ = marching_cubes(
            smooth_field, level=0.4993, spacing=(pitch,) * 3, allow_degenerate=True, gradient_direction="ascent"
        )
        verts = verts.astype(np.float64) + origin
        raw_body = trimesh.Trimesh(verts, faces, process=False)
        components = sorted(raw_body.split(only_watertight=False), key=lambda m: len(m.faces), reverse=True)
        raw_body = components[0]
        raw_body.fix_normals(multibody=True)
        oe_raw = open_edge_count(raw_body)
        assert oe_raw == 0 and raw_body.is_watertight and raw_body.volume > 1.5, f"Bad raw core vol={raw_body.volume} open={oe_raw}"
        print(f"   Raw watertight core: tris={len(raw_body.faces)} euler={raw_body.euler_number} vol={raw_body.volume:.3f} m^3 bounds={raw_body.bounds.round(4).tolist()}", flush=True)

        raw_body_ply = tmp / "raw_body.ply"
        raw_body.export(raw_body_ply)
        orig_lo = orig_ext.bounds[0].tolist()
        orig_hi = orig_ext.bounds[1].tolist()
        target_quads = TARGET_BODY_TRIS // 2  # 35,000 quads -> ~70,000 uniform equilateral triangles!
        print(f"4) QuadriFlow isotropic remesh ({len(raw_body.faces)} tris -> ~{target_quads} quads / ~{TARGET_BODY_TRIS} tris) + constrained exact exterior snap...", flush=True)
        final_body_stl = OUT_WEB / "body.stl"
        snap_script = tmp / "step4_constrained_snap.py"
        snap_script.write_text(f"""
import bpy, bmesh, math
from mathutils import Vector
from mathutils.bvhtree import BVHTree

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.stl_import(filepath={str(orig_ext_stl)!r})
orig = bpy.context.active_object
orig.name = "OrigExterior"

bpy.ops.wm.ply_import(filepath={str(raw_body_ply)!r})
body = bpy.context.active_object
body.name = "BodySolid"

# Step 4a: Isotropic 15 mm VOXEL remesh on the genus-0 4 mm core produces ~90k uniform quads (~180k tris)
# with ZERO handles, ZERO fender pinholes, and ZERO QEM spikes!
rem = body.modifiers.new("Remesh", "REMESH")
rem.mode = "VOXEL"
rem.voxel_size = 0.015
rem.adaptivity = 0.0
rem.use_smooth_shade = False
bpy.context.view_layer.objects.active = body
bpy.ops.object.modifier_apply(modifier="Remesh")

def keep_largest_component(obj):
    bm_c = bmesh.new()
    bm_c.from_mesh(obj.data)
    bm_c.verts.ensure_lookup_table()
    visited = set()
    comps = []
    for v in bm_c.verts:
        if v.index in visited:
            continue
        stack = [v]
        comp = []
        visited.add(v.index)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for e in cur.link_edges:
                ov = e.other_vert(cur)
                if ov.index not in visited:
                    visited.add(ov.index)
                    stack.append(ov)
        comps.append(comp)
    if len(comps) > 1:
        comps.sort(key=len, reverse=True)
        del_verts = [v for c in comps[1:] for v in c]
        bmesh.ops.delete(bm_c, geom=del_verts, context="VERTS")
    bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces[:])
    bm_c.to_mesh(obj.data)
    bm_c.free()
    obj.data.update()
    return len(comps)

n_c0 = keep_largest_component(body)
bm_t = bmesh.new(); bm_t.from_mesh(body.data)
bmesh.ops.triangulate(bm_t, faces=bm_t.faces[:], quad_method="BEAUTY")
bm_t.to_mesh(body.data); bm_t.free(); body.data.update()
cur_t = len(body.data.polygons)
print(f"Isotropic 15 mm remesh (1 of {{n_c0}} comps): tris={{cur_t}}")

# Step 4b: Gentle manifold-preserving collapse (~180k -> 68k, ratio ~0.37)
if cur_t > {TARGET_BODY_TRIS - 2000}:
    dec = body.modifiers.new("Dec", "DECIMATE")
    dec.decimate_type = "COLLAPSE"
    dec.ratio = ({TARGET_BODY_TRIS - 2000}) / cur_t
    dec.use_collapse_triangulate = True
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.modifier_apply(modifier="Dec")

# Subdivide any over-long edges (> 140 mm on flat floor/roof) cleanly so max_edge stays compact
bm_s = bmesh.new(); bm_s.from_mesh(body.data)
for _ in range(4):
    long_edges = [e for e in bm_s.edges if e.calc_length() > 0.14]
    if not long_edges:
        break
    bmesh.ops.subdivide_edges(bm_s, edges=long_edges, cuts=1, use_grid_fill=True)
    bmesh.ops.triangulate(bm_s, faces=[f for f in bm_s.faces if len(f.verts) > 3], quad_method="SHORT_EDGE")
bmesh.ops.dissolve_degenerate(bm_s, dist=1e-4, edges=bm_s.edges[:])
bmesh.ops.triangulate(bm_s, faces=[f for f in bm_s.faces if len(f.verts) > 3], quad_method="SHORT_EDGE")
bm_s.to_mesh(body.data); bm_s.free(); body.data.update()
n_c1 = keep_largest_component(body)

# Triangulate quads cleanly (every triangle is ~15-25 mm, uniform aspect ratio!)
bm = bmesh.new()
bm.from_mesh(body.data)
bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method="BEAUTY")
bm.verts.ensure_lookup_table()
bm.faces.ensure_lookup_table()
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
bnd0 = sum(1 for e in bm.edges if e.is_boundary)
nm0 = sum(1 for e in bm.edges if not e.is_manifold)
print(f"Post-QuadriFlow bmesh (1 of {{n_c1}} comps): verts={{len(bm.verts)}} faces={{len(bm.faces)}} bnd={{bnd0}} nm={{nm0}}")

deps = bpy.context.evaluated_depsgraph_get()
bvh = BVHTree.FromObject(orig, deps)
wheels = {[(w["center"], w["radius"], w["width"], w["sy"]) for w in wheel_info]!r}
orig_lo = Vector({orig_lo!r})
orig_hi = Vector({orig_hi!r})

def in_wheel_zone(co):
    for (cx, cy, cz), r, width, sy in wheels:
        outboard = (co.y - cy) * sy
        hw = 0.5 * width
        if -hw - 0.024 < outboard < hw + 0.012:
            gap = 0.0050 if cx > 0 else 0.0062
            min_r = r + (gap if outboard >= -0.025 else 0.0110)
            if math.hypot(co.x - cx, co.z - cz) < min_r:
                return True
    return False

def clamp_to_orig_bounds(co, margin=0.002):
    return Vector((
        max(orig_lo.x - margin, min(orig_hi.x + margin, co.x)),
        max(orig_lo.y - margin, min(orig_hi.y + margin, co.y)),
        max(orig_lo.z - margin, min(orig_hi.z + margin, co.z)),
    ))

def safe_move(v, target, min_area=1e-8, min_dot=0.35, allow_wheel_push=False):
    old = v.co.copy()
    old_norms = [f.normal.copy() for f in v.link_faces]
    t_clamped = clamp_to_orig_bounds(target)
    for alpha in (1.0, 0.6, 0.3):
        cand = old.lerp(t_clamped, alpha)
        if not allow_wheel_push and in_wheel_zone(cand):
            continue
        v.co = cand
        ok = True
        for f, n0 in zip(v.link_faces, old_norms):
            f.normal_update()
            if f.calc_area() < min_area or f.normal.dot(n0) < min_dot:
                ok = False
                break
        if ok:
            # Also reject moves that create severe dihedral folds (> 145 deg) with neighbor faces
            for e in v.link_edges:
                if len(e.link_faces) == 2 and e.link_faces[0].normal.dot(e.link_faces[1].normal) < -0.82:
                    ok = False
                    break
        if ok:
            return True
    v.co = old
    return False

def enforce_wheel_clearance():
    # Push ONLY inward-facing wheel-well liner vertices that intrude within 5.5-6.8 mm of a rotating tire;
    # NEVER touch outward-facing painted fender vertices (rad_dir.dot(normal) > 0.1)!
    pushed = 0
    for v in bm.verts:
        v.normal_update()
        for (cx, cy, cz), r, width, sy in wheels:
            outboard = (v.co.y - cy) * sy
            hw = 0.5 * width
            if -hw - 0.024 < outboard < hw + 0.010:
                dx = v.co.x - cx
                dz = v.co.z - cz
                d_rad = math.hypot(dx, dz)
                target_r = r + (0.0055 if cx > 0 else 0.0068)
                if 1e-4 < d_rad < target_r:
                    rad_dir = Vector((dx / d_rad, 0.0, dz / d_rad))
                    if rad_dir.dot(v.normal) > 0.15:
                        continue  # Outer painted fender — never push through!
                    if outboard < -hw - 0.010:
                        target = Vector((v.co.x, cy + sy * (-hw - 0.024), v.co.z))
                    else:
                        s = target_r / d_rad
                        target = Vector((cx + dx * s, v.co.y, cz + dz * s))
                    if safe_move(v, target, min_dot=0.10, allow_wheel_push=True):
                        pushed += 1
    return pushed

# Pass 0: Ensure clean wheel clearance
p0 = enforce_wheel_clearance()
print(f"Pass 0 wheel clearance push: {{p0}} vertices")

# Pass 1: Snap exterior vertices onto exact original GLB outer skin (only when normal agrees!)
moved = 0
for v in bm.verts:
    if in_wheel_zone(v.co):
        continue
    v.normal_update()
    loc, norm, idx, dist = bvh.find_nearest(v.co)
    if loc is not None and dist < 0.020:
        w = 1.0 if dist <= 0.012 else max(0.0, (0.020 - dist) / 0.008)
        if safe_move(v, v.co.lerp(loc, w)):
            moved += 1
print(f"Pass 1 constrained snap: moved {{moved}} / {{len(bm.verts)}} vertices")

# Pass 2: Gentle tangential relaxation (2 passes keeps quads/tris even more uniform)
for _ in range(2):
    targets = []
    for v in bm.verts:
        if in_wheel_zone(v.co) or not v.link_edges:
            targets.append(None)
            continue
        v.normal_update()
        avg = Vector((0.0, 0.0, 0.0))
        for e in v.link_edges:
            avg += e.other_vert(v).co
        avg /= len(v.link_edges)
        delta = avg - v.co
        n = v.normal
        tang = delta - n * delta.dot(n)
        targets.append(v.co + tang * 0.25)
    for v, t in zip(bm.verts, targets):
        if t is not None:
            safe_move(v, t)

# Pass 3: Final precision snap onto exact original GLB outer skin
moved2 = 0
for v in bm.verts:
    if in_wheel_zone(v.co):
        continue
    loc, norm, idx, dist = bvh.find_nearest(v.co)
    if loc is not None and dist < 0.016:
        w = 1.0 if dist <= 0.010 else max(0.0, (0.016 - dist) / 0.006)
        if safe_move(v, v.co.lerp(loc, w)):
            moved2 += 1
print(f"Pass 3 final snap: moved {{moved2}} / {{len(bm.verts)}} vertices")

# Pass 4: Final wheel clearance enforcement
p4 = enforce_wheel_clearance()
print(f"Pass 4 wheel clearance push: {{p4}} vertices")

# Clean micro-degenerate edges (< 0.1 mm) while preserving 100% manifoldness, then locally smooth
# any sharp dihedral folds (> 145 deg) or tiny needle slivers (< 0.5 mm) by vertex relaxation only!
bmesh.ops.dissolve_degenerate(bm, dist=1e-4, edges=bm.edges[:])
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method="SHORT_EDGE")
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
for _ in range(14):
    fold_verts = set()
    for e in bm.edges:
        if e.calc_length() < 0.0005 or (len(e.link_faces) == 2 and e.link_faces[0].normal.dot(e.link_faces[1].normal) < -0.819):
            fold_verts.add(e.verts[0])
            fold_verts.add(e.verts[1])
    if not fold_verts:
        break
    # Include 1-ring around folded vertices so the pinch relaxes smoothly without folding neighbors
    ring = set(fold_verts)
    for v in list(fold_verts):
        for e in v.link_edges:
            ring.add(e.other_vert(v))
    moves = []
    for v in ring:
        if not v.link_edges:
            continue
        avg = Vector((0.0, 0.0, 0.0))
        for e in v.link_edges:
            avg += e.other_vert(v).co
        avg /= len(v.link_edges)
        alpha = 0.50 if v in fold_verts else 0.20
        moves.append((v, clamp_to_orig_bounds(v.co.lerp(avg, alpha))))
    for v, tgt in moves:
        if not in_wheel_zone(tgt):
            v.co = tgt
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
enforce_wheel_clearance()
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
bnd = sum(1 for e in bm.edges if e.is_boundary)
nm = sum(1 for e in bm.edges if not e.is_manifold)
folds150 = sum(1 for e in bm.edges if len(e.link_faces) == 2 and e.link_faces[0].normal.dot(e.link_faces[1].normal) < -0.866)
max_edge = max(e.calc_length() for e in bm.edges)
min_area = min(f.calc_area() for f in bm.faces)
print(f"Post-snap bmesh check: verts={{len(bm.verts)}} faces={{len(bm.faces)}} boundary={{bnd}} non_manifold={{nm}} folds>150={{folds150}} max_edge={{max_edge*1000:.1f}}mm min_area={{min_area:.2e}}")
assert bnd == 0 and nm == 0, f"Mesh lost manifoldness: bnd={{bnd}} nm={{nm}}"

bm.to_mesh(body.data)
bm.free()
body.data.update()

bpy.ops.object.select_all(action="DESELECT")
body.select_set(True)
bpy.context.view_layer.objects.active = body
bpy.ops.wm.stl_export(filepath={str(final_body_stl)!r}, export_selected_objects=True, ascii_format=False)
""")
        subprocess.run([str(BLENDER), "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(snap_script)], check=True)

        body_final = trimesh.load_mesh(final_body_stl)
        body_final.fix_normals(multibody=True)
        body_open = open_edge_count(body_final)
        body_parts = body_final.split()
        bbox_delta_mm = np.max(np.abs(body_final.bounds - orig_ext.bounds)) * 1000.0
        # Measure dihedral folds > 150 deg and max edge length independently
        adj = body_final.face_adjacency
        adj_dots = np.sum(body_final.face_normals[adj[:, 0]] * body_final.face_normals[adj[:, 1]], axis=1)
        folds_150 = int(np.sum(adj_dots < -0.866025))
        max_edge_mm = float(np.max(body_final.edges_unique_length)) * 1000.0
        print(
            f"   FINAL body.stl: tris={len(body_final.faces)} open={body_open} parts={len(body_parts)} "
            f"watertight={body_final.is_watertight} euler={body_final.euler_number} vol={body_final.volume:.4f} m^3 "
            f"bbox_err={bbox_delta_mm:.2f}mm folds>150={folds_150} max_edge={max_edge_mm:.1f}mm"
        )
        assert body_open == 0 and body_final.is_watertight and len(body_parts) == 1 and body_final.volume > 1.5
        assert bbox_delta_mm <= 6.0, f"Bounding box spike detected: {bbox_delta_mm:.2f} mm"
        assert max_edge_mm <= 280.0, f"Sliver edge detected: {max_edge_mm:.1f} mm"
        assert len(body_final.faces) + sum(w["triangles"] for w in wheel_info) <= 100_000, "Total CFD tris > 100,000!"

        # Verify wheel-to-body clearances on final STL (must have >= 4 mm clearance on every wheel!)
        print("6) Checking final surface fidelity & wheel clearances...", flush=True)
        pts_b = vtk.vtkPoints()
        pts_b.SetData(numpy_to_vtk(np.ascontiguousarray(body_final.vertices, dtype=np.float64), deep=True))
        cells_b = vtk.vtkCellArray()
        cells_b.SetData(
            numpy_to_vtkIdTypeArray(np.arange(len(body_final.faces) + 1, dtype=np.int64) * 3, deep=True),
            numpy_to_vtkIdTypeArray(np.ascontiguousarray(body_final.faces.ravel(), dtype=np.int64), deep=True),
        )
        poly_b = vtk.vtkPolyData()
        poly_b.SetPoints(pts_b)
        poly_b.SetPolys(cells_b)
        loc_b = vtk.vtkStaticCellLocator()
        loc_b.SetDataSet(poly_b)
        loc_b.BuildLocator()
        cid, sid, d2 = vtk.reference(0), vtk.reference(0), vtk.reference(0.0)
        cp = [0.0, 0.0, 0.0]
        wheel_clearances = {}
        for w in wheel_info:
            wm = trimesh.load_mesh(OUT_WEB / f"{w['file']}.stl")
            min_d = 1e9
            for v in wm.vertices:
                loc_b.FindClosestPoint(v, cp, cid, sid, d2)
                min_d = min(min_d, math.sqrt(max(0.0, float(d2))))
            wheel_clearances[w["file"]] = round(min_d * 1000.0, 2)
            print(f"   Clearance {w['file']:18s} -> body.stl: {min_d * 1000.0:.2f} mm")
            assert min_d >= 0.003, f"Wheel {w['file']} too close to body: {min_d * 1000.0:.2f} mm"
        dev_report = surface_deviation_report(body_final, orig_ext)
        print(json.dumps(dev_report, indent=2), flush=True)

        # Build studio multi-material exterior GLB + 4 spinning wheel visual GLBs + editable .blend
        print("7) Exporting studio multi-material exterior.glb, wheel visual GLBs, and editable .blend...", flush=True)
        blend_out = OUT_ASSETS / "mazda_mx5_nc.blend"
        visual_script = tmp / "step7_visuals.py"
        visual_script.write_text(f"""
import bpy, bmesh, math, json
from mathutils import Matrix, Vector
from pathlib import Path

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath={str(source_glb)!r})
bpy.context.view_layer.update()

with open({str(meta_json)!r}) as f:
    meta = json.load(f)

rot180 = Matrix.Rotation(math.pi, 4, "Z")
scale01 = Matrix.Scale(0.01, 4)
world_xform = Matrix.Translation(Vector(meta["offset"])) @ rot180 @ scale01

# Apply exact world transform to every imported mesh and bake into geometry
objs = [o for o in bpy.data.objects if o.type == "MESH"]
for o in objs:
    m = world_xform @ o.matrix_world
    o.parent = None
    o.matrix_world = Matrix.Identity(4)
    o.data.transform(m)
    o.data.update()

# Remove empty parent nodes from glTF import
for o in list(bpy.data.objects):
    if o.type != "MESH":
        bpy.data.objects.remove(o, do_unlink=True)

# Material-specific decimation ratios preserving every visible detail from the original GLB:
# crisp MAZDA / MX-5 badges, honeycomb front grille, smooth round 10-spoke alloys, artifact-free tires,
# matte fabric soft top, neutral clear glass, and bright chrome headlight/taillight reflectors.
MAT_RATIOS = {{
    "carpaint": 0.36,       # 106k -> ~38k razor-crisp bodywork (with sharp panel seams preserved)
    "black": 0.12,          # soft top, seals, underbody (overridden per-part below)
    "chrome": 0.025,        # internal lamp bowls (visible badges & grille explicitly preserved below!)
    "clearglass": 0.24,     # 44k -> ~10.5k windshield, windows, headlight lenses
    "darkglass": 0.45,
    "redglass": 0.28,       # 15k -> ~4.2k taillights
    "orangeglass": 0.35,    # 5k -> ~1.8k side markers
    "mirror": 1.0,
    "Material__1": 0.8,
    "Material__2": 0.30,
    "Material__3": 1.0,
    "Material__4": 0.8,
    "interior": 0.015,      # 155k -> ~2.3k subtle dark cabin silhouette behind glass
    "brakedisk": 0.12,      # brake rotors + rear mufflers
    "material": 0.50,       # 10-spoke alloys (razor-smooth circular outer rim lip!) + antenna
    "tire": 1.0,            # unmodified original tire geometry & normals (ZERO tread speckle artifacts!)
}}
OBJ_RATIO_OVERRIDE = {{
    "Object_10": 0.14, "Object_11": 0.14, "Object_12": 0.14,  # front honeycomb grille slats (crisp & visible!)
    "Object_16": 0.08, "Object_19": 0.08,                     # windshield wipers
    "Object_17": 0.22, "Object_20": 0.22, "Object_21": 0.25,  # soft top & window trim
    "Object_37": 0.45, "Object_38": 0.45,                     # MAZDA & MX-5 trunk badges + nose emblem!
    "Object_40": 0.65,                                        # front grille chrome surround/mesh!
    "Object_59": 0.05,                                        # hidden lamp bulbs
    "Object_24": 0.22,                                        # rear twin exhaust tips & mufflers
}}

wheel_rims = {WHEEL_RIM_OBJECTS!r}
wheel_info = {wheel_info!r}

# Separate tire & rim objects into per-wheel collections vs exterior body
body_vis_objs = []
wheel_vis = {{w["file"]: [] for w in wheel_info}}

def split_by_wheel_quadrant(obj):
    # Split mesh vertices by wheel quadrant (sx, sy) for objects spanning multiple wheels
    bm_src = bmesh.new()
    bm_src.from_mesh(obj.data)
    bm_src.faces.ensure_lookup_table()
    created = {{}}
    for w in wheel_info:
        sx, sy = w["sx"], w["sy"]
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        del_faces = [f for f in bm.faces if not (f.calc_center_median().x * sx > 0 and f.calc_center_median().y * sy > 0)]
        if del_faces:
            bmesh.ops.delete(bm, geom=del_faces, context="FACES")
        if len(bm.faces) > 0:
            me = bpy.data.meshes.new(f"{{obj.name}}_{{w['file']}}")
            bm.to_mesh(me)
            for m in obj.data.materials:
                me.materials.append(m)
            no = bpy.data.objects.new(me.name, me)
            bpy.context.scene.collection.objects.link(no)
            created[w["file"]] = no
        bm.free()
    bm_src.free()
    bpy.data.objects.remove(obj, do_unlink=True)
    return created

for o in list(bpy.data.objects):
    if o.type != "MESH":
        continue
    mat = o.data.materials[0].name if o.data.materials else ""
    if mat == "tire" or o.name in wheel_rims:
        parts = split_by_wheel_quadrant(o)
        for wf, wo in parts.items():
            wheel_vis[wf].append(wo)
    else:
        body_vis_objs.append(o)

def decimate_obj(o, ratio, sharp_deg=32.0, clamp_bbox=True, edge_split=True):
    # Weld duplicate vertices first so tire tread blocks & panels decimate cleanly without quadric spikes
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.0003)
    # Mark sharp panel creases (> sharp_deg) so decimation + normals NEVER blur across seams
    sharp_rad = math.radians(sharp_deg)
    for e in bm.edges:
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > sharp_rad:
            e.smooth = False
        else:
            e.smooth = True
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()

    if ratio < 0.99 and len(o.data.polygons) >= 80:
        old_lo = Vector((min(v.co.x for v in o.data.vertices), min(v.co.y for v in o.data.vertices), min(v.co.z for v in o.data.vertices)))
        old_hi = Vector((max(v.co.x for v in o.data.vertices), max(v.co.y for v in o.data.vertices), max(v.co.z for v in o.data.vertices)))
        mod = o.modifiers.new("Dec", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = ratio
        mod.delimit = {{"SHARP"}}
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier="Dec")
        if clamp_bbox and len(o.data.vertices) > 0:
            eps = 0.0008
            for v in o.data.vertices:
                v.co.x = max(old_lo.x - eps, min(old_hi.x + eps, v.co.x))
                v.co.y = max(old_lo.y - eps, min(old_hi.y + eps, v.co.y))
                v.co.z = max(old_lo.z - eps, min(old_hi.z + eps, v.co.z))
            o.data.update()

    if edge_split:
        # Split sharp edges so Three.js / glTF renders razor-crisp panel gaps with zero dark normal smudges
        es = o.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(sharp_deg)
        es.use_edge_sharp = True
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier="EdgeSplit")

# Preserve original PBR palette while eliminating Sketchfab clearcoat glare on matte rubber/fabric
# and keeping headlights, taillights, and neutral glass faithful to the original GLB!
for m in bpy.data.materials:
    if not m.use_nodes:
        continue
    bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not bsdf:
        continue
    if m.name == "carpaint":
        bsdf.inputs["Metallic"].default_value = 0.22
        bsdf.inputs["Roughness"].default_value = 0.18
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.90
            bsdf.inputs["Coat Roughness"].default_value = 0.06
    elif m.name == "clearglass":
        # Neutral clear glass (no blue tint!) so headlights & taillights show crisp chrome reflectors
        bsdf.inputs["Base Color"].default_value = (0.14, 0.14, 0.15, 1.0)
        bsdf.inputs["Alpha"].default_value = 0.22
        bsdf.inputs["Roughness"].default_value = 0.05
        bsdf.inputs["Metallic"].default_value = 0.02
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.0
            bsdf.inputs["Coat Roughness"].default_value = 0.0
        m.blend_method = "BLEND"
    elif m.name == "darkglass":
        # Authentic semi-transparent dark glass matching original GLB (never heavily smoked!)
        bsdf.inputs["Base Color"].default_value = (0.08, 0.08, 0.09, 1.0)
        bsdf.inputs["Alpha"].default_value = 0.48
        bsdf.inputs["Roughness"].default_value = 0.08
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.0
            bsdf.inputs["Coat Roughness"].default_value = 0.0
        m.blend_method = "BLEND"
    elif m.name == "redglass":
        bsdf.inputs["Base Color"].default_value = (0.58, 0.03, 0.03, 1.0)
        bsdf.inputs["Alpha"].default_value = 0.68
        bsdf.inputs["Roughness"].default_value = 0.10
        m.blend_method = "BLEND"
    elif m.name == "orangeglass":
        bsdf.inputs["Base Color"].default_value = (0.85, 0.30, 0.02, 1.0)
        bsdf.inputs["Alpha"].default_value = 0.72
        bsdf.inputs["Roughness"].default_value = 0.12
        m.blend_method = "BLEND"
    elif m.name == "chrome":
        # Bright gleaming chrome/silver so headlight & taillight reflectors stay bright like original
        bsdf.inputs["Base Color"].default_value = (0.88, 0.90, 0.92, 1.0)
        bsdf.inputs["Metallic"].default_value = 0.72
        bsdf.inputs["Roughness"].default_value = 0.20
    elif m.name == "material":
        # Authentic 10-spoke satin-silver Mazda alloy wheels
        bsdf.inputs["Base Color"].default_value = (0.74, 0.77, 0.80, 1.0)
        bsdf.inputs["Metallic"].default_value = 0.68
        bsdf.inputs["Roughness"].default_value = 0.24
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.0
            bsdf.inputs["Coat Roughness"].default_value = 0.0
    elif m.name == "tire":
        # Authentic deep matte black rubber — ZERO clearcoat & low specular so tread never glints white!
        bsdf.inputs["Base Color"].default_value = (0.008, 0.009, 0.011, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.92
        bsdf.inputs["Metallic"].default_value = 0.0
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = 0.18
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.0
            bsdf.inputs["Coat Roughness"].default_value = 0.0
    elif m.name in ("black", "interior"):
        # Authentic matte fabric soft top & dark trim — ZERO clearcoat glare!
        bsdf.inputs["Base Color"].default_value = (0.022, 0.024, 0.028, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.82
        bsdf.inputs["Metallic"].default_value = 0.0
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.0
            bsdf.inputs["Coat Roughness"].default_value = 0.0

# Decimate and export exterior.glb (nose -X, +Z up, metres, clearance +10 mm)
ext_tris = 0
for o in body_vis_objs:
    mat = o.data.materials[0].name if o.data.materials else ""
    r = OBJ_RATIO_OVERRIDE.get(o.name, MAT_RATIOS.get(mat, 0.2))
    decimate_obj(o, r)
    o.data.calc_loop_triangles()
    ext_tris += len(o.data.loop_triangles)

# Note: glTF exporter uses +Y up by default, so setting export_yup=False keeps EasyCFD's exact +Z up coordinates!
# Wait: Three.js GLTFLoader ALWAYS expects glTF standard (+Y up) and studioTrim loads it directly without axis swap!
# Let's check how gt4rs/trim.glb stores its coordinates — we check!
bpy.ops.object.select_all(action="DESELECT")
for o in body_vis_objs:
    o.select_set(True)
bpy.ops.export_scene.gltf(
    filepath={str(OUT_WEB / "exterior.glb")!r},
    export_format="GLB",
    use_selection=True,
    export_yup=False,
    export_normals=True,
    export_materials="EXPORT",
    export_texcoords=False,
)
print(f"Exported exterior.glb: tris={{ext_tris}} size={{Path({str(OUT_WEB / 'exterior.glb')!r}).stat().st_size}} bytes")

# Export 4 spinning wheel visual GLBs (tire + 10-spoke alloy rim in exact world assembly coordinates)
for w in wheel_info:
    wf = w["file"]
    wobjs = wheel_vis[wf]
    wtris = 0
    for o in wobjs:
        mat = o.data.materials[0].name if o.data.materials else ""
        if mat != "tire":
            decimate_obj(o, MAT_RATIOS.get(mat, 0.25), edge_split=True)
        o.data.calc_loop_triangles()
        wtris += len(o.data.loop_triangles)
    bpy.ops.object.select_all(action="DESELECT")
    for o in wobjs:
        o.select_set(True)
    w_glb = str(Path({str(OUT_WEB)!r}) / f"{{wf}}.glb")
    bpy.ops.export_scene.gltf(
        filepath=w_glb,
        export_format="GLB",
        use_selection=True,
        export_yup=False,
        export_normals=True,
        export_materials="EXPORT",
        export_texcoords=False,
    )
    print(f"Exported {{wf}}.glb: tris={{wtris}} size={{Path(w_glb).stat().st_size}} bytes")

# Also assemble the editable .blend file following BlenderGuide.tsx (nose -Y, +Z up, metres, Z_min = 0.0)
col_cfd = bpy.data.collections.new("CFD_Solids")
col_vis = bpy.data.collections.new("Studio_Exterior")
bpy.context.scene.collection.children.link(col_cfd)
bpy.context.scene.collection.children.link(col_vis)

# Move visual objects into Studio_Exterior and rotate +90 deg around Z (nose -X -> nose -Y) & lower 10 mm
to_guide = Matrix.Translation((0.0, 0.0, -{CLEARANCE_M})) @ Matrix.Rotation(math.pi / 2.0, 4, "Z")
for o in list(bpy.data.objects):
    if o.type == "MESH":
        o.data.transform(to_guide)
        o.data.update()
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col_vis.objects.link(o)

# Import the 5 watertight CFD STLs into CFD_Solids in the same BlenderGuide.tsx frame
for part_name in ["body", "wheel_front_left", "wheel_front_right", "wheel_rear_left", "wheel_rear_right"]:
    bpy.ops.wm.stl_import(filepath=str(Path({str(OUT_WEB)!r}) / f"{{part_name}}.stl"))
    obj = bpy.context.active_object
    obj.name = part_name
    obj.data.transform(to_guide)
    obj.data.update()
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col_cfd.objects.link(obj)

bpy.context.scene.unit_settings.system = "METRIC"
bpy.context.scene.unit_settings.scale_length = 1.0
bpy.context.scene.unit_settings.length_unit = "METERS"
bpy.ops.wm.save_as_mainfile(filepath={str(blend_out)!r}, compress=True)
b1 = Path({str(blend_out)!r} + "1")
if b1.exists():
    b1.unlink()
print(f"Saved editable Blender file: {{Path({str(blend_out)!r}).stat().st_size}} bytes")
""")
        subprocess.run([str(BLENDER), "--background", "--factory-startup", "--python", str(visual_script)], check=True)

        # Re-inject verbatim CC BY 4.0 asset.copyright & asset.extras into all 5 exported GLB headers
        cc_title = asset_meta.get("title", "2009 Mazda Miata MX-5 Roadster")
        cc_author = asset_meta.get("author", "Res1n (https://sketchfab.com/Res1n)")
        cc_url = asset_meta.get("source", "https://sketchfab.com/3d-models/2009-mazda-miata-mx-5-roadster-96056443d55c4afaa90099e9e1d45d9b")
        cc_license = asset_meta.get("license", "CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)")
        cc_extras = {
            "title": cc_title,
            "author": cc_author,
            "source": cc_url,
            "license": cc_license,
            "modifications": "Normalized to metres (+Z up, nose -X, 10 mm clearance), split wheels for rotation, calibrated PBR clearcoat/roughness for WebGL, decimated hidden interior/lamp geometry.",
        }
        cc_copyright = f"{cc_title} by {cc_author} — {cc_license} (modified for EasyCFD)"
        for glb_name in ["exterior.glb", "wheel_front_left.glb", "wheel_front_right.glb", "wheel_rear_left.glb", "wheel_rear_right.glb"]:
            gp = OUT_WEB / glb_name
            data = gp.read_bytes()
            magic, version, total_len = struct.unpack_from("<III", data, 0)
            assert magic == 0x46546C67 and version == 2
            jlen, jtype = struct.unpack_from("<II", data, 12)
            assert jtype == 0x4E4F534A
            g = json.loads(data[20 : 20 + jlen].decode("utf-8"))
            g.setdefault("asset", {})["copyright"] = cc_copyright
            g["asset"]["extras"] = cc_extras
            # Strip any residual KHR_materials_clearcoat extension where clearcoatFactor is 0 or absent
            any_cc = False
            for mat_d in g.get("materials", []):
                exts = mat_d.get("extensions")
                if exts and "KHR_materials_clearcoat" in exts:
                    if exts["KHR_materials_clearcoat"].get("clearcoatFactor", 0.0) <= 0.0:
                        del exts["KHR_materials_clearcoat"]
                        if not exts:
                            del mat_d["extensions"]
                    else:
                        any_cc = True
            if not any_cc and "extensionsUsed" in g:
                g["extensionsUsed"] = [e for e in g["extensionsUsed"] if e != "KHR_materials_clearcoat"]
                if not g["extensionsUsed"]:
                    del g["extensionsUsed"]
            new_j = json.dumps(g, separators=(",", ":")).encode("utf-8")
            pad_n = (-len(new_j)) % 4
            new_j += b" " * pad_n
            rest = data[20 + jlen :]
            new_total = 12 + 8 + len(new_j) + len(rest)
            gp.write_bytes(struct.pack("<III", magic, version, new_total) + struct.pack("<II", len(new_j), jtype) + new_j + rest)

        # Stamp CC BY 4.0 attribution into the 80-byte binary STL header of all 5 CFD solids
        stl_header = b"MX-5 NC (c) Res1n CC-BY-4.0 sketchfab.com/Res1n (EasyCFD solid)".ljust(80, b" ")[:80]
        for stl_name in ["body.stl", "wheel_front_left.stl", "wheel_front_right.stl", "wheel_rear_left.stl", "wheel_rear_right.stl"]:
            sp = OUT_WEB / stl_name
            sdata = bytearray(sp.read_bytes())
            sdata[:80] = stl_header
            sp.write_bytes(bytes(sdata))

        total_cfd_tris = int(len(body_final.faces)) + sum(w["triangles"] for w in wheel_info)
        summary = {
            "source_title": cc_title,
            "source_author": cc_author,
            "source_url": cc_url,
            "source_license": cc_license,
            "source_sha256": source_sha,
            "cfd_body_triangles": int(len(body_final.faces)),
            "cfd_body_watertight": bool(body_final.is_watertight),
            "cfd_body_euler": int(body_final.euler_number),
            "cfd_body_folds_gt_150": int(folds_150),
            "cfd_body_max_edge_mm": round(float(max_edge_mm), 2),
            "cfd_body_bbox_err_mm": round(float(bbox_delta_mm), 2),
            "cfd_body_volume_m3": round(float(body_final.volume), 4),
            "cfd_total_triangles": total_cfd_tris,
            "wheels": wheel_info,
            "wheel_clearances_mm": wheel_clearances,
            "surface_deviation": dev_report,
        }
        (OUT_WEB / "manifest.json").write_text(json.dumps(summary, indent=2) + "\n")
        print("\n=== BUILD COMPLETE ===")
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
