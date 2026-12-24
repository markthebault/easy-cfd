"""Prepare a sealed, exterior-preserving CFD assembly from the Porsche 911 Turbo S (992) .blend.

Pipeline:
1. Blender exports the evaluated SubD level-2 exterior body (with inward SOLIDIFY on for voxelization
   and off for the pure outer-skin projection target), scales 1.50x to true 1:1 metres (4.550 m long),
   and revolves four watertight tire envelopes matching the exact outer tire profiles.
2. Two-level strictly-interior voxel fill at 3.5 mm pitch seals the hollow interior without hand-placed
   baffles or blurring exterior intake vanes, louvers, or spoiler creases.
3. Guarded projection snaps the watertight isosurface back onto the original SubD outer skin, followed
   by Blender's strict 2-manifold QEM Collapse decimation to ~240k triangles and STL/.blend export.

Usage:
    uv run python scripts/models/prepare_porsche_911_turbo_s_992.py \
        --input "/path/to/porsche 911 turbo s.blend" \
        --output assets/models/porsche-911-turbo-s-992
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import textwrap
import time
from pathlib import Path

import numpy as np
import trimesh
import vtk
from scipy import ndimage
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy

DEFAULT_BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
SCALE = 1.50
PITCH_M = 0.0035
CLEARANCE_M = 0.012
TARGET_BODY_TRIS = 240_000

BLENDER_EXPORT_SCRIPT = textwrap.dedent(
    """
    import bpy, bmesh, json, math, os, struct, sys
    from mathutils import Vector
    import numpy as np

    args = sys.argv[sys.argv.index("--") + 1:]
    work_dir = Path = args[0]
    scale = float(args[1])

    EXCLUDE_FROM_BODY = {
        "wheel_rim_rim_black_0.001",
        "wheel_rim_rim_black_0.002",
        "discs_Discs_0.001",
        "discs_Discs_0.002",
        "Cube.018",
        "plastic_exterior_bl_pl_M_ext_0",
        "plastic_exterior_bl_pl_M_ext_0.001",
        "logo_all_LOGO1_0.002",
        "metal_parts_rim_chrome_0.001",
        "reisin_all_reisin_0.002",
        "reisin_all_reisin_0.003",
    }

    for obj in bpy.data.objects:
        if obj.type == "MESH":
            for mod in obj.modifiers:
                if mod.type == "SUBSURF":
                    mod.levels = max(mod.levels, mod.render_levels)

    deps = bpy.context.evaluated_depsgraph_get()
    all_min = Vector((1e9, 1e9, 1e9))
    all_max = Vector((-1e9, -1e9, -1e9))
    tire_z_min = 1e9
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        ev = obj.evaluated_get(deps)
        bm = bmesh.new()
        bm.from_object(ev, deps)
        bm.transform(obj.matrix_world)
        for v in bm.verts:
            p = v.co * scale
            for i in range(3):
                all_min[i] = min(all_min[i], p[i])
                all_max[i] = max(all_max[i], p[i])
            if "wheel_rim" in obj.name:
                tire_z_min = min(tire_z_min, p.z)
        bm.free()

    shift = Vector((-0.5 * (all_min.x + all_max.x), -0.5 * (all_min.y + all_max.y), -tire_z_min))

    def write_binary_stl(path, verts_np, faces_np):
        n = len(faces_np)
        v0, v1, v2 = verts_np[faces_np[:, 0]], verts_np[faces_np[:, 1]], verts_np[faces_np[:, 2]]
        normals = np.cross(v1 - v0, v2 - v0)
        norms = np.linalg.norm(normals, axis=1, keepdims=True)
        normals = np.divide(normals, norms, out=np.zeros_like(normals), where=norms > 1e-18)
        dtype = np.dtype(
            [("normal", "<f4", 3), ("v0", "<f4", 3), ("v1", "<f4", 3), ("v2", "<f4", 3), ("attr", "<u2")]
        )
        arr = np.zeros(n, dtype=dtype)
        arr["normal"] = normals.astype(np.float32)
        arr["v0"] = v0.astype(np.float32)
        arr["v1"] = v1.astype(np.float32)
        arr["v2"] = v2.astype(np.float32)
        with open(path, "wb") as fh:
            fh.write(b"Porsche 911 Turbo S 992" + b"\\x00" * (80 - 23))
            fh.write(struct.pack("<I", n))
            fh.write(arr.tobytes())

    def collect_meshes(obj_names, disable_solidify=False):
        all_v, all_f, v_off, saved = [], [], 0, []
        if disable_solidify:
            for name in obj_names:
                for mod in bpy.data.objects[name].modifiers:
                    if mod.type == "SOLIDIFY" and mod.show_viewport:
                        saved.append(mod)
                        mod.show_viewport = False
            bpy.context.view_layer.update()
        deps_cur = bpy.context.evaluated_depsgraph_get()
        for name in obj_names:
            obj = bpy.data.objects[name]
            ev = obj.evaluated_get(deps_cur)
            bm = bmesh.new()
            bm.from_object(ev, deps_cur)
            bm.transform(obj.matrix_world)
            for v in bm.verts:
                v.co = v.co * scale + shift
            bmesh.ops.triangulate(bm, faces=bm.faces[:])
            bm.verts.ensure_lookup_table()
            verts = np.array([(v.co.x, v.co.y, v.co.z) for v in bm.verts], dtype=np.float64)
            faces = np.array([[v.index + v_off for v in f.verts] for f in bm.faces], dtype=np.int64)
            all_v.append(verts)
            all_f.append(faces)
            v_off += len(verts)
            bm.free()
        if disable_solidify:
            for mod in saved:
                mod.show_viewport = True
            bpy.context.view_layer.update()
        return np.vstack(all_v), np.vstack(all_f)

    body_objs = [o.name for o in bpy.data.objects if o.type == "MESH" and o.name not in EXCLUDE_FROM_BODY]
    v_full, f_full = collect_meshes(body_objs, disable_solidify=False)
    write_binary_stl(os.path.join(work_dir, "body_full_soup.stl"), v_full, f_full)
    v_outer, f_outer = collect_meshes(body_objs, disable_solidify=True)
    write_binary_stl(os.path.join(work_dir, "body_outer_target.stl"), v_outer, f_outer)

    wheel_meta = {}
    deps = bpy.context.evaluated_depsgraph_get()
    for axle, wname in [("front", "wheel_rim_rim_black_0.001"), ("rear", "wheel_rim_rim_black_0.002")]:
        obj = bpy.data.objects[wname]
        ev = obj.evaluated_get(deps)
        bm = bmesh.new()
        bm.from_object(ev, deps)
        bm.transform(obj.matrix_world)
        tire_idx = [i for i, m in enumerate(obj.data.materials) if m and "tires" in m.name]
        t_pts = [
            (p.x, p.y, p.z)
            for f in bm.faces
            if f.material_index in tire_idx
            for v in f.verts
            if (p := v.co * scale + shift).x > 0
        ]
        bm.free()
        t_pts = np.array(t_pts)
        cy = 0.5 * (t_pts[:, 1].min() + t_pts[:, 1].max())
        cz = 0.5 * (t_pts[:, 2].min() + t_pts[:, 2].max())
        r_all = np.sqrt((t_pts[:, 1] - cy) ** 2 + (t_pts[:, 2] - cz) ** 2)
        x_min, x_max = float(t_pts[:, 0].min()), float(t_pts[:, 0].max())
        r_outer, r_bead = float(r_all.max()), float(r_all.min())
        edges = np.linspace(x_min, x_max, 33)
        prof_outer = []
        for i in range(32):
            mask = (t_pts[:, 0] >= edges[i] - 1e-5) & (t_pts[:, 0] <= edges[i + 1] + 1e-5)
            if mask.any():
                prof_outer.append((0.5 * (edges[i] + edges[i + 1]), float(np.percentile(r_all[mask], 99.5))))
        tread_pts = [(x, r) for x, r in prof_outer if r > r_bead + 0.005]
        x_in_face, x_dish, x_hub, r_hub = x_min + 0.018, x_max - 0.034, x_max - 0.016, r_bead * 0.24
        profile_xr = [
            (x_in_face, 0.0),
            (x_in_face, r_bead * 0.92),
            (x_min + 0.012, r_bead),
            (x_min + 0.003, r_bead + 0.35 * (r_outer - r_bead)),
            (x_min, r_bead + 0.65 * (r_outer - r_bead)),
            (x_min + 0.004, r_bead + 0.86 * (r_outer - r_bead)),
            *[(x, r) for x, r in tread_pts if x_min + 0.012 < x < x_max - 0.012],
            (x_max - 0.004, r_bead + 0.86 * (r_outer - r_bead)),
            (x_max, r_bead + 0.65 * (r_outer - r_bead)),
            (x_max - 0.003, r_bead + 0.35 * (r_outer - r_bead)),
            (x_max - 0.010, r_bead),
            (x_max - 0.014, r_bead * 0.96),
            (x_dish, r_bead * 0.85),
            (x_dish, r_hub * 1.25),
            (x_hub, r_hub),
            (x_hub, 0.0),
        ]

        def build_wheel(prof, sx, n_seg=64):
            pts_xr = [(-x, r) for x, r in reversed(prof)] if sx < 0 else list(prof)
            verts, faces, rings = [], [], []
            for x, r in pts_xr:
                if r < 1e-7:
                    rings.append(("pole", len(verts)))
                    verts.append((x, cy, cz))
                else:
                    rings.append(("ring", len(verts)))
                    for k in range(n_seg):
                        ang = 2.0 * math.pi * k / n_seg
                        verts.append((x, cy + r * math.cos(ang), cz + r * math.sin(ang)))
            for i in range(len(rings) - 1):
                t0, s0 = rings[i]
                t1, s1 = rings[i + 1]
                if t0 == "pole" and t1 == "ring":
                    for k in range(n_seg):
                        faces.append((s0, s1 + (k + 1) % n_seg, s1 + k))
                elif t0 == "ring" and t1 == "pole":
                    for k in range(n_seg):
                        faces.append((s0 + k, s0 + (k + 1) % n_seg, s1))
                else:
                    for k in range(n_seg):
                        kn = (k + 1) % n_seg
                        faces.append((s0 + k, s0 + kn, s1 + kn))
                        faces.append((s0 + k, s1 + kn, s1 + k))
            wv, wf = np.array(verts, dtype=np.float64), np.array(faces, dtype=np.int64)
            v0, v1, v2 = wv[wf[:, 0]], wv[wf[:, 1]], wv[wf[:, 2]]
            vol = float(np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))) / 6.0)
            if vol < 0:
                wf = wf[:, [0, 2, 1]]
                vol = -vol
            return wv, wf, vol

        for side_name, sx in [("left", +1), ("right", -1)]:
            wv, wf, vol = build_wheel(profile_xr, sx)
            w_out = os.path.join(work_dir, f"wheel_{axle}_{side_name}.stl")
            write_binary_stl(w_out, wv, wf)
            cx = float(0.5 * (wv[:, 0].min() + wv[:, 0].max()))
            wheel_meta[f"wheel_{axle}_{side_name}"] = dict(
                center=[cx, float(cy), float(cz)],
                radius=r_outer,
                x_bounds=[float(wv[:, 0].min()), float(wv[:, 0].max())],
                y_bounds=[float(wv[:, 1].min()), float(wv[:, 1].max())],
                z_bounds=[float(wv[:, 2].min()), float(wv[:, 2].max())],
                volume=vol,
                tris=len(wf),
            )

    with open(os.path.join(work_dir, "export_meta.json"), "w") as fh:
        json.dump(dict(scale=scale, shift=[float(shift.x), float(shift.y), float(shift.z)], wheels=wheel_meta), fh, indent=2)
    """
)

BLENDER_DECIMATE_SCRIPT = textwrap.dedent(
    """
    import bpy, bmesh, os, sys

    args = sys.argv[sys.argv.index("--") + 1:]
    in_path, out_path, target_tris = args[0], args[1], int(args[2])

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.stl_import(filepath=os.path.abspath(in_path))
    obj = bpy.context.active_object
    bpy.context.view_layer.objects.active = obj

    ratio = min(1.0, target_tris / max(len(obj.data.polygons), 1))
    mod = obj.modifiers.new("Decimate", type="DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = ratio
    mod.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=mod.name)

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-6)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges[:])
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(obj.data)
    bm.free()

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.ops.wm.stl_export(
        filepath=os.path.abspath(out_path),
        export_selected_objects=True,
        ascii_format=False,
        global_scale=1.0,
        use_scene_unit=False,
        forward_axis="Y",
        up_axis="Z",
        apply_modifiers=True,
    )
    """
)

BLENDER_PACKAGE_SCRIPT = textwrap.dedent(
    """
    import bpy, os, sys

    args = sys.argv[sys.argv.index("--") + 1:]
    work_dir, out_root = os.path.abspath(args[0]), os.path.abspath(args[1])
    stl_dir = os.path.join(out_root, "stl")
    os.makedirs(stl_dir, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.unit_settings.length_unit = "METERS"

    def make_mat(name, rgba, rough, metallic):
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metallic
        return mat

    mat_body = make_mat("Porsche_Body_Sealed", (0.14, 0.24, 0.16, 1.0), 0.28, 0.15)
    mat_wheel = make_mat("Porsche_Wheel_Sealed", (0.04, 0.04, 0.045, 1.0), 0.55, 0.05)

    cfd_col = bpy.data.collections.new("CFD Assembly (Metres, Nose -Y, Up +Z)")
    scene.collection.children.link(cfd_col)

    parts = [
        ("body", "body_sealed.stl", mat_body),
        ("wheel_front_left", "wheel_front_left.stl", mat_wheel),
        ("wheel_front_right", "wheel_front_right.stl", mat_wheel),
        ("wheel_rear_left", "wheel_rear_left.stl", mat_wheel),
        ("wheel_rear_right", "wheel_rear_right.stl", mat_wheel),
    ]
    for name, filename, mat in parts:
        bpy.ops.wm.stl_import(filepath=os.path.join(work_dir, filename))
        obj = bpy.context.active_object
        obj.name = name
        obj.data.name = name
        for col in list(obj.users_collection):
            col.objects.unlink(obj)
        cfd_col.objects.link(obj)
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        obj.data.materials.clear()
        obj.data.materials.append(mat)
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.ops.wm.stl_export(
            filepath=os.path.join(stl_dir, f"{name}.stl"),
            export_selected_objects=True,
            ascii_format=False,
            global_scale=1.0,
            use_scene_unit=True,
            forward_axis="Y",
            up_axis="Z",
            apply_modifiers=True,
        )

    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out_root, "porsche_911_turbo_s_992_sealed.blend"))
    """
)


def to_vtk_polydata(mesh: trimesh.Trimesh) -> vtk.vtkPolyData:
    poly = vtk.vtkPolyData()
    pts = vtk.vtkPoints()
    pts.SetData(numpy_to_vtk(np.asarray(mesh.vertices, dtype=np.float64), deep=True))
    poly.SetPoints(pts)
    cells = vtk.vtkCellArray()
    cells.SetData(
        numpy_to_vtkIdTypeArray(np.arange(len(mesh.faces) + 1, dtype=np.int64) * 3, deep=True),
        numpy_to_vtkIdTypeArray(np.asarray(mesh.faces, dtype=np.int64).ravel(), deep=True),
    )
    poly.SetPolys(cells)
    return poly


def rasterize_surface(mesh: trimesh.Trimesh, origin: np.ndarray, dims: np.ndarray, pitch: float) -> np.ndarray:
    shell = np.zeros(tuple(dims), dtype=bool)
    tris = mesh.triangles
    max_e = np.maximum(
        np.maximum(np.linalg.norm(tris[:, 1] - tris[:, 0], axis=1), np.linalg.norm(tris[:, 2] - tris[:, 1], axis=1)),
        np.linalg.norm(tris[:, 0] - tris[:, 2], axis=1),
    )
    n_steps = np.maximum(1, np.ceil(max_e / (pitch * 0.48)).astype(np.int32))

    def mark(pts: np.ndarray) -> None:
        idx = np.floor((pts - origin) / pitch + 0.5).astype(np.int32)
        valid = (
            (idx[:, 0] >= 0)
            & (idx[:, 0] < dims[0])
            & (idx[:, 1] >= 0)
            & (idx[:, 1] < dims[1])
            & (idx[:, 2] >= 0)
            & (idx[:, 2] < dims[2])
        )
        idx = idx[valid]
        shell[idx[:, 0], idx[:, 1], idx[:, 2]] = True

    mark(mesh.vertices)
    for k_val in np.unique(n_steps):
        sub_tris = tris[n_steps == k_val]
        k = int(k_val)
        if k <= 120:
            us, vs = [], []
            for i in range(k + 1):
                for j in range(k + 1 - i):
                    us.append(i / k)
                    vs.append(j / k)
            u = np.array(us, dtype=np.float64)[:, None]
            v = np.array(vs, dtype=np.float64)[:, None]
            w = 1.0 - u - v
            chunk = max(1, 200_000 // len(u))
            for s in range(0, len(sub_tris), chunk):
                t = sub_tris[s : s + chunk]
                pts = (w[None] * t[:, 0:1] + u[None] * t[:, 1:2] + v[None] * t[:, 2:3]).reshape(-1, 3)
                mark(pts)
        else:
            for t in sub_tris:
                n_sub = int(
                    np.ceil(
                        max(
                            np.linalg.norm(t[1] - t[0]),
                            np.linalg.norm(t[2] - t[0]),
                            np.linalg.norm(t[2] - t[1]),
                        )
                        / (pitch * 0.48)
                    )
                )
                for i in range(n_sub + 1):
                    j_arr = np.arange(n_sub + 1 - i, dtype=np.float64)
                    u_arr = np.full_like(j_arr, i / n_sub)
                    v_arr = j_arr / n_sub
                    w_arr = 1.0 - u_arr - v_arr
                    mark(w_arr[:, None] * t[0] + u_arr[:, None] * t[1] + v_arr[:, None] * t[2])
    return shell


def project_to_outer(
    mesh: trimesh.Trimesh,
    locator: vtk.vtkStaticCellLocator,
    target_fnormals: np.ndarray,
    wheel_cyls: list[tuple[float, float, float, float, float]],
    max_snap: float,
    alpha: float,
    tang_smooth: float,
    passes: int,
) -> trimesh.Trimesh:
    v = np.asarray(mesh.vertices, dtype=np.float64).copy()
    f = np.asarray(mesh.faces, dtype=np.int64)
    edges = np.vstack([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]], f[:, [1, 0]], f[:, [2, 1]], f[:, [0, 2]]])
    src, dst = edges[:, 0], edges[:, 1]
    deg = np.maximum(np.bincount(src, minlength=len(v)).astype(np.float64), 1.0)

    def in_wheel_keepout(pt: np.ndarray) -> bool:
        for cx0, cx1, cy, cz, radius in wheel_cyls:
            if cx0 <= pt[0] <= cx1 and (pt[1] - cy) ** 2 + (pt[2] - cz) ** 2 < radius**2:
                return True
        return False

    for _ in range(passes):
        v0, v1, v2 = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
        fn = np.cross(v1 - v0, v2 - v0)
        vn = np.zeros_like(v)
        np.add.at(vn, f[:, 0], fn)
        np.add.at(vn, f[:, 1], fn)
        np.add.at(vn, f[:, 2], fn)
        vlen = np.linalg.norm(vn, axis=1, keepdims=True)
        vn = np.divide(vn, vlen, out=np.zeros_like(vn), where=vlen > 1e-12)

        closest_pts = np.empty_like(v)
        dists = np.empty(len(v), dtype=np.float64)
        ndots = np.empty(len(v), dtype=np.float64)
        p_out = [0.0, 0.0, 0.0]
        cell_id, sub_id, dist2 = vtk.reference(0), vtk.reference(0), vtk.reference(0.0)
        for i in range(len(v)):
            locator.FindClosestPoint(v[i], p_out, cell_id, sub_id, dist2)
            closest_pts[i] = p_out
            dists[i] = np.sqrt(float(dist2))
            ndots[i] = abs(float(np.dot(vn[i], target_fnormals[int(cell_id)])))

        w_dist = np.clip((max_snap - dists) / (max_snap - 0.0045), 0.0, 1.0)
        w_norm = np.clip((ndots - 0.35) / 0.35, 0.0, 1.0)
        weight = alpha * w_dist * w_norm
        for i in range(len(v)):
            if weight[i] > 0 and in_wheel_keepout(closest_pts[i]):
                weight[i] = 0.0

        v_new = v + weight[:, None] * (closest_pts - v)
        fn_old_u = fn / np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-18)
        fn_new = np.cross(v_new[f[:, 1]] - v_new[f[:, 0]], v_new[f[:, 2]] - v_new[f[:, 0]])
        fn_new_len = np.linalg.norm(fn_new, axis=1)
        fn_new_u = fn_new / np.maximum(fn_new_len[:, None], 1e-18)
        bad = (np.einsum("ij,ij->i", fn_old_u, fn_new_u) < 0.30) | (fn_new_len < 1e-12)
        if np.any(bad):
            bad_verts = np.unique(f[bad].ravel())
            v_new[bad_verts] = v[bad_verts]

        if tang_smooth > 0:
            nbr_sum = np.zeros_like(v_new)
            np.add.at(nbr_sum, src, v_new[dst])
            lap = (nbr_sum / deg[:, None]) - v_new
            lap_tang = lap - np.einsum("ij,ij->i", lap, vn)[:, None] * vn
            v_cand = v_new + tang_smooth * lap_tang
            fn_t = np.cross(v_cand[f[:, 1]] - v_cand[f[:, 0]], v_cand[f[:, 2]] - v_cand[f[:, 0]])
            fn_t_len = np.linalg.norm(fn_t, axis=1)
            fn_t_u = fn_t / np.maximum(fn_t_len[:, None], 1e-18)
            bad_t = (np.einsum("ij,ij->i", fn_old_u, fn_t_u) < 0.30) | (fn_t_len < 1e-12)
            if np.any(bad_t):
                bad_t_verts = np.unique(f[bad_t].ravel())
                v_cand[bad_t_verts] = v_new[bad_t_verts]
            v = v_cand
        else:
            v = v_new

    return trimesh.Trimesh(v, f, process=False)


def web_open_edges(mesh: trimesh.Trimesh) -> int:
    tri = mesh.triangles.reshape(-1).astype(np.float32)
    q = max(float(np.max(np.abs(tri))), 1e-9) * 1e-6
    quant = np.round(tri.reshape(-1, 3) / q).astype(np.int64)
    _, inv = np.unique(quant, axis=0, return_inverse=True)
    tri_idx = inv.reshape(-1, 3)
    all_e = np.vstack(
        [np.sort(tri_idx[:, [0, 1]], axis=1), np.sort(tri_idx[:, [1, 2]], axis=1), np.sort(tri_idx[:, [2, 0]], axis=1)]
    )
    _, counts = np.unique(all_e, axis=0, return_counts=True)
    return int(np.sum(counts != 2))


def validate_output(out_root: Path) -> dict:
    stl_dir = out_root / "stl"
    names = ["body.stl", "wheel_front_left.stl", "wheel_front_right.stl", "wheel_rear_left.stl", "wheel_rear_right.stl"]
    parts = {}
    all_ok = True
    total_tris = 0
    for name in names:
        path = stl_dir / name
        mesh = trimesh.load_mesh(path, process=True)
        comps = trimesh.graph.connected_components(mesh.face_adjacency, nodes=np.arange(len(mesh.faces)), min_len=1)
        open_e = web_open_edges(mesh)
        min_area = float(mesh.area_faces.min())
        ok = bool(
            mesh.is_watertight
            and mesh.is_winding_consistent
            and mesh.volume > 0
            and len(comps) == 1
            and min_area > 1e-16
            and np.isfinite(mesh.vertices).all()
            and open_e == 0
        )
        all_ok = all_ok and ok
        total_tris += len(mesh.faces)
        parts[name] = dict(
            triangles=int(len(mesh.faces)),
            bytes=int(path.stat().st_size),
            watertight=bool(mesh.is_watertight),
            winding_consistent=bool(mesh.is_winding_consistent),
            volume_m3=round(float(mesh.volume), 5),
            components=int(len(comps)),
            web_open_edges=open_e,
            min_face_area=min_area,
            bounds=np.round(mesh.bounds, 5).tolist(),
            extents=np.round(mesh.extents, 5).tolist(),
            ok=ok,
        )
    report = dict(all_ok=all_ok, total_triangles=total_tris, parts=parts)
    (out_root / "mesh_validation.json").write_text(json.dumps(report, indent=2))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Seal the Porsche 911 Turbo S (992) .blend for EasyCFD.")
    parser.add_argument("--input", type=Path, required=True, help="Path to source 'porsche 911 turbo s.blend'")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("assets/models/porsche-911-turbo-s-992"),
        help="Destination model folder",
    )
    parser.add_argument("--blender", default=DEFAULT_BLENDER, help="Path to Blender executable")
    args = parser.parse_args()

    t0 = time.time()
    out_root = args.output.resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="porsche911_") as tmp:
        work = Path(tmp)
        export_py = work / "export.py"
        decimate_py = work / "decimate.py"
        package_py = work / "package.py"
        export_py.write_text(BLENDER_EXPORT_SCRIPT)
        decimate_py.write_text(BLENDER_DECIMATE_SCRIPT)
        package_py.write_text(BLENDER_PACKAGE_SCRIPT)

        print(f"[{time.time() - t0:5.1f}s] Exporting SubD exterior and wheels from Blender...", flush=True)
        subprocess.run(
            [args.blender, "--background", str(args.input.resolve()), "--python", str(export_py), "--", str(work), str(SCALE)],
            check=True,
        )

        meta = json.loads((work / "export_meta.json").read_text())
        body_full = trimesh.load_mesh(work / "body_full_soup.stl", process=True)
        body_outer = trimesh.load_mesh(work / "body_outer_target.stl", process=True)
        wheels = {
            name: trimesh.load_mesh(work / f"{name}.stl", process=True)
            for name in ["wheel_front_left", "wheel_front_right", "wheel_rear_left", "wheel_rear_right"]
        }

        pad = 8
        origin = body_full.bounds[0] - pad * PITCH_M
        dims = np.ceil((body_full.bounds[1] - body_full.bounds[0]) / PITCH_M).astype(np.int64) + 2 * pad + 1
        print(f"[{time.time() - t0:5.1f}s] Rasterizing {len(body_full.faces):,} tris at {PITCH_M * 1000:.1f} mm...", flush=True)
        shell = rasterize_surface(body_full, origin, dims, PITCH_M)

        struct18 = ndimage.generate_binary_structure(3, 2)
        dil4 = ndimage.binary_dilation(shell, structure=struct18, iterations=4)
        fill4 = ndimage.binary_fill_holes(dil4)
        del dil4
        core = ndimage.binary_erosion(fill4, structure=struct18, iterations=7)
        del fill4

        combined = shell | core
        del core
        dil2 = ndimage.binary_dilation(combined, structure=struct18, iterations=2)
        fill2 = ndimage.binary_fill_holes(dil2)
        del dil2
        solid = ndimage.binary_fill_holes(combined | ndimage.binary_erosion(fill2, structure=struct18, iterations=2))
        del fill2, combined

        wheel_cyls = []
        for wname in wheels:
            wi = meta["wheels"][wname]
            cy, cz, radius = wi["center"][1], wi["center"][2], wi["radius"]
            x0, x1 = wi["x_bounds"]
            is_left = wi["center"][0] > 0
            cx0 = x0 - (0.016 if is_left else 0.008)
            cx1 = x1 + (0.008 if is_left else 0.016)
            r_carve = radius + CLEARANCE_M
            wheel_cyls.append((cx0, cx1, cy, cz, r_carve))
            ix0, ix1 = max(0, int(np.floor((cx0 - origin[0]) / PITCH_M))), min(dims[0], int(np.ceil((cx1 - origin[0]) / PITCH_M)) + 1)
            iy0, iy1 = max(0, int(np.floor((cy - r_carve - origin[1]) / PITCH_M))), min(dims[1], int(np.ceil((cy + r_carve - origin[1]) / PITCH_M)) + 1)
            iz0, iz1 = max(0, int(np.floor((cz - r_carve - origin[2]) / PITCH_M))), min(dims[2], int(np.ceil((cz + r_carve - origin[2]) / PITCH_M)) + 1)
            xx, yy, zz = np.ix_(
                origin[0] + np.arange(ix0, ix1) * PITCH_M,
                origin[1] + np.arange(iy0, iy1) * PITCH_M,
                origin[2] + np.arange(iz0, iz1) * PITCH_M,
            )
            cyl = ((yy - cy) ** 2 + (zz - cz) ** 2 < r_carve**2) & (xx >= cx0) & (xx <= cx1)
            solid[ix0:ix1, iy0:iy1, iz0:iz1][cyl] = False

        solid = ndimage.binary_fill_holes(solid)
        field = ndimage.gaussian_filter(solid.astype(np.float32), sigma=1.0, mode="constant", cval=0.0)
        del solid

        image = vtk.vtkImageData()
        image.SetDimensions(*field.shape)
        image.SetSpacing(PITCH_M, PITCH_M, PITCH_M)
        image.SetOrigin(*origin)
        image.GetPointData().SetScalars(numpy_to_vtk(field.ravel(order="F"), deep=True))
        del field

        contour = vtk.vtkFlyingEdges3D()
        contour.SetInputData(image)
        contour.SetValue(0, 0.5)
        contour.ComputeNormalsOff()
        contour.Update()
        poly = contour.GetOutput()
        del image

        verts = vtk_to_numpy(poly.GetPoints().GetData()).copy().astype(np.float64)
        faces = vtk_to_numpy(poly.GetPolys().GetConnectivityArray()).reshape(-1, 3).copy().astype(np.int64)
        mesh = sorted(trimesh.Trimesh(verts, faces, process=True).split(only_watertight=False), key=lambda m: len(m.faces), reverse=True)[0]
        mesh.fix_normals(multibody=True)
        if mesh.volume < 0:
            mesh.invert()

        locator = vtk.vtkStaticCellLocator()
        locator.SetDataSet(to_vtk_polydata(body_outer))
        locator.BuildLocator()
        target_fnormals = np.asarray(body_outer.face_normals, dtype=np.float64)

        print(f"[{time.time() - t0:5.1f}s] Projecting {len(mesh.faces):,} tris onto SubD outer skin...", flush=True)
        dense_proj = project_to_outer(mesh, locator, target_fnormals, wheel_cyls, 0.009, 0.90, 0.22, passes=2)
        dense_proj.export(work / "body_dense_proj.stl")

        print(f"[{time.time() - t0:5.1f}s] Decimating to {TARGET_BODY_TRIS:,} tris in Blender...", flush=True)
        subprocess.run(
            [
                args.blender,
                "--background",
                "--python",
                str(decimate_py),
                "--",
                str(work / "body_dense_proj.stl"),
                str(work / "body_dec.stl"),
                str(TARGET_BODY_TRIS),
            ],
            check=True,
        )

        body_dec = trimesh.load_mesh(work / "body_dec.stl", process=True)
        body_final = project_to_outer(body_dec, locator, target_fnormals, wheel_cyls, 0.004, 0.75, 0.12, passes=1)
        body_final.export(work / "body_sealed.stl")

        print(f"[{time.time() - t0:5.1f}s] Packaging .blend and binary STLs...", flush=True)
        subprocess.run(
            [args.blender, "--background", "--python", str(package_py), "--", str(work), str(out_root)],
            check=True,
        )

        validation = validate_output(out_root)
        check_body = trimesh.load_mesh(out_root / "stl/body.stl", process=True)
        body_loc = vtk.vtkStaticCellLocator()
        body_loc.SetDataSet(to_vtk_polydata(check_body))
        body_loc.BuildLocator()
        p_tmp = [0.0, 0.0, 0.0]
        cid, sid, d2 = vtk.reference(0), vtk.reference(0), vtk.reference(0.0)
        wheel_clearances = {}
        for wname, wm in wheels.items():
            min_d = 1e9
            for pt in wm.vertices:
                body_loc.FindClosestPoint(pt, p_tmp, cid, sid, d2)
                min_d = min(min_d, np.sqrt(float(d2)))
            wheel_clearances[wname] = round(min_d * 1000, 2)

        rng = np.random.default_rng(42)
        s_ids = rng.choice(len(check_body.faces), size=10_000, replace=True, p=check_body.area_faces / check_body.area_faces.sum())
        d_s2o, ang_s2o = [], []
        for i in s_ids:
            locator.FindClosestPoint(check_body.triangles_center[i], p_tmp, cid, sid, d2)
            d_s2o.append(np.sqrt(float(d2)) * 1000.0)
            ang_s2o.append(
                float(np.degrees(np.arccos(np.clip(abs(np.dot(check_body.face_normals[i], target_fnormals[int(cid)])), 0.0, 1.0))))
            )
        o_ids = rng.choice(len(body_outer.faces), size=10_000, replace=True, p=body_outer.area_faces / body_outer.area_faces.sum())
        d_o2s = []
        for i in o_ids:
            body_loc.FindClosestPoint(body_outer.triangles_center[i], p_tmp, cid, sid, d2)
            d_o2s.append(np.sqrt(float(d2)) * 1000.0)

        fidelity = dict(
            version="v2_two_level_core_blender_qem",
            pitch_mm=PITCH_M * 1000,
            body_triangles=int(len(check_body.faces)),
            watertight=bool(check_body.is_watertight),
            winding_consistent=bool(check_body.is_winding_consistent),
            volume_m3=round(float(check_body.volume), 4),
            wheel_clearances_mm=wheel_clearances,
            sealed_to_original_dist_mm_p50_p90_p95_p99=[round(float(x), 3) for x in np.percentile(d_s2o, [50, 90, 95, 99])],
            sealed_to_original_normal_deg_p50_p90_p95=[round(float(x), 3) for x in np.percentile(ang_s2o, [50, 90, 95])],
            original_to_sealed_dist_mm_p50_p90_p95=[round(float(x), 3) for x in np.percentile(d_o2s, [50, 90, 95])],
        )
        (out_root / "surface_fidelity_report.json").write_text(json.dumps(fidelity, indent=2))
        print(f"[{time.time() - t0:5.1f}s] Done. all_ok={validation['all_ok']}, tris={validation['total_triangles']:,}")
        return 0 if validation["all_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
