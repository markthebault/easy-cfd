"""Build a high-fidelity, blueprint-calibrated, CFD-ready Porsche 718 Cayman GT4 RS (982) in Blender.

Architecture:
  - CFD solids (6 watertight, manifold, single-component closed meshes):
      body, rear_wing, wheel_front_left, wheel_front_right, wheel_rear_left, wheel_rear_right
  - Studio visual trim/glass/light overlays (surface-conformed smooth Blender objects used for
    studio renders & .blend visual fidelity; never break CFD watertightness):
      welded windshield, rear hatch glass, dark tinted side windows, flush 3D Porsche 982
      headlights with 4-point DRLs, flush curved 3D wraparound taillights + bridge strip +
      flush rear reflectors, matte-black front splitter & C-shaped intake surrounds, curved
      matte-black rear diffuser & strakes, thin-walled dual exhausts, flush quarter-window
      carbon scoops, swept side intake surrounds, flush fender louvers, brake rotors & calipers.

Dimensions (Porsche 718 Cayman GT4 RS 982):
  - Length: 4.456 m (Y in [-2.228, +2.228], nose -Y, tail +Y)
  - Width:  1.822 m body (1.994 m with mirrors)
  - Height: 1.267 m (tire bottoms at Z = 0.0)
  - Wheelbase: 2.482 m (front axle Y = -1.192, rear axle Y = +1.290)
"""

import argparse
import math
import os
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix

# ---------------------------------------------------------------------------
# Helpers: smooth spline interpolation & shaping functions
# ---------------------------------------------------------------------------

def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def smoothstep(edge0, edge1, x):
    t = clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def bell(x, center, half_width, power=2.0):
    u = abs(x - center) / max(half_width, 1e-6)
    if u >= 1.0:
        return 0.0
    t = 1.0 - u * u
    return t ** power


def catmull_rom_eval(pts, x):
    if x <= pts[0][0]:
        return pts[0][1]
    if x >= pts[-1][0]:
        return pts[-1][1]
    i = 0
    while i < len(pts) - 2 and pts[i + 1][0] < x:
        i += 1
    x0, y0 = pts[max(i - 1, 0)]
    x1, y1 = pts[i]
    x2, y2 = pts[i + 1]
    x3, y3 = pts[min(i + 2, len(pts) - 1)]

    dx = max(x2 - x1, 1e-9)
    t = (x - x1) / dx

    if i == 0:
        m1 = (y2 - y1) / dx
    else:
        m1 = 0.5 * ((y2 - y1) / dx + (y1 - y0) / max(x1 - x0, 1e-9))
    if i + 1 == len(pts) - 1:
        m2 = (y2 - y1) / dx
    else:
        m2 = 0.5 * ((y3 - y2) / max(x3 - x2, 1e-9) + (y2 - y1) / dx)

    sec = (y2 - y1) / dx
    if abs(sec) < 1e-6:
        m1 = 0.0
        m2 = 0.0
    else:
        if m1 * sec < 0:
            m1 = 0.0
        if m2 * sec < 0:
            m2 = 0.0

    t2 = t * t
    t3 = t2 * t
    h00 = 2 * t3 - 3 * t2 + 1
    h10 = t3 - 2 * t2 + t
    h01 = -2 * t3 + 3 * t2
    h11 = t3 - t2
    return h00 * y1 + h10 * dx * m1 + h01 * y2 + h11 * dx * m2


def rounded_polygon_2d(corners, radius=0.03, segs_per_corner=4):
    n = len(corners)
    out = []
    for i in range(n):
        p_prev = Vector(corners[(i - 1) % n])
        p_curr = Vector(corners[i])
        p_next = Vector(corners[(i + 1) % n])
        d1 = p_prev - p_curr
        d2 = p_next - p_curr
        l1, l2 = d1.length, d2.length
        r = min(radius, l1 * 0.38, l2 * 0.38)
        if r < 1e-5:
            out.append((p_curr.x, p_curr.y))
            continue
        u1 = d1.normalized()
        u2 = d2.normalized()
        a = p_curr + u1 * r
        b = p_curr + u2 * r
        for k in range(segs_per_corner + 1):
            t = k / segs_per_corner
            pt = ((1 - t) ** 2) * a + 2 * (1 - t) * t * p_curr + (t ** 2) * b
            out.append((pt.x, pt.y))
    return out


# ---------------------------------------------------------------------------
# Porsche 718 Cayman GT4 RS (982) Master Dimensions
# ---------------------------------------------------------------------------

LENGTH = 4.456
Y_NOSE = -LENGTH / 2.0      # -2.228
Y_TAIL = +LENGTH / 2.0      # +2.228
Y_FRONT_AXLE = -1.192       # front overhang = 1.036 m
Y_REAR_AXLE = +1.290        # wheelbase = 2.482 m, rear overhang = 0.938 m

# Exact dimensions from user's Porsche 718 Cayman GT4 RS blueprint:
# Length: 4,456 mm, Width: 1,822 mm, Height: 1,269 mm, Wheelbase: 2,482 mm
# Track Front: 1,545 mm (±0.7725 m), Track Rear: 1,532 mm (±0.7660 m)
R_FRONT = 0.350
W_FRONT = 0.250
X_FRONT_WHEEL = 0.7725

R_REAR = 0.353
W_REAR = 0.295
X_REAR_WHEEL = 0.7660

# ---------------------------------------------------------------------------
# User Blueprint-Calibrated Body Curves (1:1 Side, Front, Rear, Top Match)
# ---------------------------------------------------------------------------

TOP_CENTER = [
    (-2.228, 0.310),
    (-2.180, 0.435),
    (-2.069, 0.525),
    (-1.910, 0.595),
    (-1.751, 0.652),
    (-1.591, 0.702),
    (-1.432, 0.745),
    (-1.273, 0.778),
    (-1.080, 0.805),
    (-0.860, 0.828),  # windshield base / cowl (exact user blueprint!)
    (-0.600, 0.992),
    (-0.318, 1.148),
    (-0.100, 1.236),  # windshield header
    ( 0.160, 1.269),  # roof apex (official 1,269 mm!)
    ( 0.380, 1.266),
    ( 0.660, 1.234),  # sleek higher fastback arch matching user blueprint
    ( 0.955, 1.178),
    ( 1.273, 1.085),
    ( 1.591, 0.975),
    ( 1.880, 0.912),
    ( 2.040, 0.922),
    ( 2.135, 0.950),  # crisp integrated ducktail crest
    ( 2.185, 0.862),
    ( 2.228, 0.680),
]

BOTTOM_CENTER = [
    (-2.228, 0.095),
    (-2.120, 0.090),
    (-1.750, 0.094),
    (-1.200, 0.098),
    ( 0.000, 0.098),
    ( 1.200, 0.100),
    ( 1.520, 0.106),
    ( 1.780, 0.165),
    ( 2.020, 0.245),
    ( 2.160, 0.305),
    ( 2.228, 0.365),
]

SHOULDER_Z = [
    (-2.228, 0.310),
    (-2.120, 0.475),
    (-1.910, 0.625),
    (-1.700, 0.725),
    (-1.432, 0.808),
    (-1.192, 0.842),
    (-0.860, 0.845),
    (-0.350, 0.848),
    ( 0.150, 0.868),
    ( 0.650, 0.905),
    ( 1.180, 0.940),
    ( 1.580, 0.922),
    ( 1.920, 0.880),
    ( 2.120, 0.825),
    ( 2.228, 0.680),
]

# Stronger Porsche Coke-bottle waist (doors 0.828 m vs front 0.914 m & rear haunches 0.930 m!)
BODY_HALF_WIDTH = [
    (-2.228, 0.175),
    (-2.160, 0.460),
    (-2.063, 0.640),
    (-1.920, 0.810),
    (-1.740, 0.892),
    (-1.520, 0.912),
    (-1.192, 0.914),  # wide front fenders
    (-0.800, 0.875),
    (-0.380, 0.828),  # pronounced Coke-bottle door waist!
    ( 0.100, 0.832),
    ( 0.520, 0.885),
    ( 0.920, 0.928),  # muscular swell into wide Porsche hips!
    ( 1.290, 0.932),
    ( 1.640, 0.902),
    ( 1.880, 0.808),
    ( 2.070, 0.635),
    ( 2.180, 0.440),
    ( 2.228, 0.215),
]

SILL_HALF_WIDTH = [
    (-2.228, 0.175),
    (-2.140, 0.485),
    (-2.020, 0.690),
    (-1.850, 0.835),
    (-1.550, 0.870),
    (-1.192, 0.870),
    (-0.750, 0.815),
    ( 0.000, 0.808),
    ( 0.700, 0.840),
    ( 1.290, 0.880),
    ( 1.680, 0.862),
    ( 1.950, 0.785),  # wider planted rear bumper lower corners over tires!
    ( 2.120, 0.610),
    ( 2.228, 0.240),
]

CABIN_HALF_WIDTH = [
    (-0.840, 0.665),
    (-0.480, 0.595),
    (-0.080, 0.525),
    ( 0.160, 0.515),
    ( 0.460, 0.495),
    ( 0.880, 0.440),
    ( 1.350, 0.382),
    ( 1.800, 0.340),
    ( 2.120, 0.320),
]

BELT_HALF_WIDTH = [
    (-0.840, 0.740),
    (-0.420, 0.722),
    ( 0.050, 0.712),
    ( 0.550, 0.695),
    ( 1.050, 0.672),
    ( 1.550, 0.628),
    ( 1.960, 0.562),
    ( 2.160, 0.435),
]


def evaluate_body_point(y, s):
    """Evaluate a half-car (X >= 0) cross-section point at longitudinal y and s in [0, 1]."""
    z_bot = catmull_rom_eval(BOTTOM_CENTER, y)
    z_top = catmull_rom_eval(TOP_CENTER, y)
    z_sh = catmull_rom_eval(SHOULDER_Z, y)
    w_body = catmull_rom_eval(BODY_HALF_WIDTH, y)
    w_sill = catmull_rom_eval(SILL_HALF_WIDTH, y)
    w_cab = catmull_rom_eval(CABIN_HALF_WIDTH, y)
    w_belt = catmull_rom_eval(BELT_HALF_WIDTH, y)

    cabin_blend = smoothstep(-0.88, -0.68, y) * (1.0 - smoothstep(1.94, 2.13, y))
    end_round = smoothstep(Y_NOSE, Y_NOSE + 0.14, y) * (1.0 - smoothstep(Y_TAIL - 0.12, Y_TAIL, y))

    p0 = (0.0, z_bot)
    p1 = (w_sill * 0.84, z_bot + 0.005)
    z_rocker = z_bot + 0.115 * end_round + 0.020
    p2 = (w_sill, z_rocker)
    z_mid = z_bot + (z_sh - z_bot) * 0.58
    p3 = (w_body, z_mid)
    p4 = (w_body * 0.90, z_sh)

    fender_hump = smoothstep(-2.06, -1.52, y) * (1.0 - smoothstep(-1.05, -0.82, y))
    hood_fender_x = w_body * 0.72
    hood_fender_z = max(z_sh, z_top) + 0.042 * fender_hump
    hood_mid_x = w_body * 0.40
    hood_mid_z = z_top - 0.010 * fender_hump

    cab_belt_x = w_belt
    cab_belt_z = z_sh + 0.022
    cab_rail_x = w_cab
    # Smooth arched roof dome (smaller drop from p7 -> p6 kills centerline peak!)
    cab_rail_z = z_top - 0.040 * (1.0 - 0.40 * smoothstep(1.0, 1.90, y))

    p5 = (
        hood_fender_x * (1.0 - cabin_blend) + cab_belt_x * cabin_blend,
        hood_fender_z * (1.0 - cabin_blend) + cab_belt_z * cabin_blend,
    )
    p6 = (
        hood_mid_x * (1.0 - cabin_blend) + cab_rail_x * cabin_blend,
        hood_mid_z * (1.0 - cabin_blend) + cab_rail_z * cabin_blend,
    )
    p7 = (0.0, z_top)

    knots = [0.00, 0.14, 0.25, 0.43, 0.58, 0.72, 0.87, 1.00]
    pts = [p0, p1, p2, p3, p4, p5, p6, p7]

    x_val = catmull_rom_eval([(knots[i], pts[i][0]) for i in range(len(pts))], s)
    z_val = catmull_rom_eval([(knots[i], pts[i][1]) for i in range(len(pts))], s)

    if s <= 1e-6 or s >= 1.0 - 1e-6:
        x_val = 0.0
    else:
        x_val = max(0.0, x_val)

    # 1. Deeper concave Porsche door scallop flowing forward from the side air intake
    if -0.82 < y < 0.66 and 0.28 < z_val < 0.70 and x_val > 0.72:
        z_line = 0.47 + 0.07 * smoothstep(-0.65, 0.55, y)
        line_y = smoothstep(-0.78, -0.25, y) * (1.0 - smoothstep(0.52, 0.66, y))
        x_val -= 0.024 * line_y * bell(z_val, z_line, 0.12, 2.0)

    # 2. Sculpted rear bumper horizontal shoulder shelf below taillights
    if y > 2.06 and 0.58 < z_val < 0.72:
        shelf_y = smoothstep(2.06, 2.18, y)
        y = y + 0.016 * shelf_y * bell(z_val, 0.645, 0.055, 2.0)

    # 3. Crisp wheel arch lip flares around front & rear wheels
    for ay, ar in [(Y_FRONT_AXLE, R_FRONT), (Y_REAR_AXLE, R_REAR)]:
        dy = y - ay
        dz = z_val - ar
        r = math.hypot(dy, dz)
        arch_r = ar + 0.044
        if abs(r - arch_r) < 0.055 and z_val > 0.14 and x_val > 0.74:
            flare = bell(r, arch_r, 0.055, 2.0) * smoothstep(0.14, 0.24, z_val)
            x_val += 0.020 * flare

    return Vector((x_val, y, z_val))


def nose_curve_y(x):
    """Approximate front bumper outer surface Y coordinate as a function of X."""
    ax = abs(x)
    return Y_NOSE + 0.25 * (ax ** 2.0) + 0.60 * (max(0.0, ax - 0.44) ** 2.1)


def tail_curve_y(x):
    """Approximate rear bumper outer surface Y coordinate as a function of X."""
    ax = abs(x)
    return Y_TAIL - 0.18 * (ax ** 2.0) - 0.58 * (max(0.0, ax - 0.42) ** 2.0)


# ---------------------------------------------------------------------------
# Mesh Construction Helpers
# ---------------------------------------------------------------------------

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    scene.unit_settings.length_unit = 'METERS'


def add_boolean_part(target_obj, cutter_obj, operation='UNION'):
    mod = target_obj.modifiers.new(name=f"Bool_{cutter_obj.name}", type='BOOLEAN')
    mod.operation = operation
    mod.solver = 'EXACT'
    mod.object = cutter_obj
    bpy.context.view_layer.objects.active = target_obj
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(cutter_obj, do_unlink=True)


def make_extruded_polygon_x(bm, pts_yz, x0, x1):
    if x0 > x1:
        x0, x1 = x1, x0
    v0 = [bm.verts.new((x0, py, pz)) for py, pz in pts_yz]
    v1 = [bm.verts.new((x1, py, pz)) for py, pz in pts_yz]
    bm.faces.new(v0)
    bm.faces.new(list(reversed(v1)))
    n = len(pts_yz)
    for k in range(n):
        kn = (k + 1) % n
        bm.faces.new((v0[k], v1[k], v1[kn], v0[kn]))


def make_extruded_polygon_y(bm, pts_xz, y0, y1):
    if y0 > y1:
        y0, y1 = y1, y0
    v0 = [bm.verts.new((px, y0, pz)) for px, pz in pts_xz]
    v1 = [bm.verts.new((px, y1, pz)) for px, pz in pts_xz]
    bm.faces.new(list(reversed(v0)))
    bm.faces.new(v1)
    n = len(pts_xz)
    for k in range(n):
        kn = (k + 1) % n
        bm.faces.new((v0[k], v0[kn], v1[kn], v1[k]))


def make_box_prism(bm, x0, x1, y0, y1, z0, z1, bevel=0.0):
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret['verts']
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    sx, sy, sz = (x1 - x0), (y1 - y0), (z1 - z0)
    for v in verts:
        v.co = Vector((cx + v.co.x * sx, cy + v.co.y * sy, cz + v.co.z * sz))
    if bevel > 0.0:
        edges = list({e for v in verts for e in v.link_edges})
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=2, affect='EDGES', clamp_overlap=True)


def create_body_shell():
    """High-resolution body shell with dense stations around all 4 wheel arches for silky-smooth cutouts."""
    ys = []
    # Front nose
    for i in range(34):
        t = i / 33.0
        ys.append(Y_NOSE + (Y_FRONT_AXLE - 0.42 - Y_NOSE) * (0.5 - 0.5 * math.cos(math.pi * t)))
    # Dense front wheel arch (36 stations -> silky smooth arch!)
    for i in range(1, 36):
        ys.append((Y_FRONT_AXLE - 0.42) + 0.84 * (i / 35.0))
    # Doors & side intake
    for i in range(1, 38):
        ys.append((Y_FRONT_AXLE + 0.42) + ((Y_REAR_AXLE - 0.44) - (Y_FRONT_AXLE + 0.42)) * (i / 37.0))
    # Dense rear wheel arch (36 stations -> silky smooth arch!)
    for i in range(1, 36):
        ys.append((Y_REAR_AXLE - 0.44) + 0.88 * (i / 35.0))
    # Rear overhang & rounded tail
    for i in range(1, 28):
        t = i / 27.0
        ys.append((Y_REAR_AXLE + 0.44) + (Y_TAIL - (Y_REAR_AXLE + 0.44)) * math.sin(0.5 * math.pi * t))

    ns = 76
    ss = [i / (ns - 1) for i in range(ns)]

    bm = bmesh.new()
    n_ring = 2 * ns - 2
    rings = []

    for y in ys:
        ring = []
        half_pts = [evaluate_body_point(y, s) for s in ss]
        for j in range(ns):
            ring.append(bm.verts.new(half_pts[j]))
        for j in range(ns - 2, 0, -1):
            p = half_pts[j]
            ring.append(bm.verts.new(Vector((-p.x, p.y, p.z))))
        rings.append(ring)

    for i in range(len(rings) - 1):
        ra, rb = rings[i], rings[i + 1]
        for j in range(n_ring):
            jn = (j + 1) % n_ring
            bm.faces.new((ra[j], ra[jn], rb[jn], rb[j]))

    # Clean quad-strip nose cap
    r0 = rings[0]
    nose_mid = [r0[0]]
    for j in range(1, ns - 1):
        p = r0[j].co
        nose_mid.append(bm.verts.new((0.0, Y_NOSE - 0.015 * math.sin(math.pi * j / (ns - 1)), p.z)))
    nose_mid.append(r0[ns - 1])
    for j in range(ns - 1):
        jm = n_ring - j
        jmn = n_ring - (j + 1)
        if j == 0:
            bm.faces.new((r0[0], r0[1], nose_mid[1]))
            bm.faces.new((r0[0], nose_mid[1], r0[n_ring - 1]))
        elif j == ns - 2:
            bm.faces.new((r0[j], r0[ns - 1], nose_mid[j]))
            bm.faces.new((nose_mid[j], r0[ns - 1], r0[jm]))
        else:
            bm.faces.new((r0[j], r0[j + 1], nose_mid[j + 1], nose_mid[j]))
            bm.faces.new((nose_mid[j], nose_mid[j + 1], r0[jmn], r0[jm]))

    # Clean quad-strip tail cap
    rl = rings[-1]
    tail_mid = [rl[0]]
    for j in range(1, ns - 1):
        p = rl[j].co
        tail_mid.append(bm.verts.new((0.0, Y_TAIL + 0.012 * math.sin(math.pi * j / (ns - 1)), p.z)))
    tail_mid.append(rl[ns - 1])
    for j in range(ns - 1):
        jm = n_ring - j
        jmn = n_ring - (j + 1)
        if j == 0:
            bm.faces.new((rl[0], tail_mid[1], rl[1]))
            bm.faces.new((rl[0], rl[n_ring - 1], tail_mid[1]))
        elif j == ns - 2:
            bm.faces.new((rl[j], tail_mid[j], rl[ns - 1]))
            bm.faces.new((tail_mid[j], rl[jm], rl[ns - 1]))
        else:
            bm.faces.new((rl[j], tail_mid[j], tail_mid[j + 1], rl[j + 1]))
            bm.faces.new((tail_mid[j], rl[jm], rl[jmn], tail_mid[j + 1]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("body_mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("body", mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def create_front_splitter(name="splitter_tmp", offset_out=0.0):
    """Tightly contoured GT4 RS front lip splitter + upturned wheel-arch aero flics."""
    bm = bmesh.new()
    n_x = 56
    z_bot = 0.082 - offset_out
    z_top = 0.112 + offset_out

    top_front, top_back, bot_front, bot_back = [], [], [], []
    for i in range(n_x + 1):
        u = -1.0 + 2.0 * (i / n_x)
        x = u * (0.878 + offset_out)
        y_front = nose_curve_y(x) - 0.018 - offset_out
        y_back = y_front + 0.34
        top_front.append(bm.verts.new((x, y_front, z_top)))
        top_back.append(bm.verts.new((x, y_back, z_top + 0.015)))
        bot_front.append(bm.verts.new((x, y_front + 0.008, z_bot)))
        bot_back.append(bm.verts.new((x, y_back, z_bot)))

    for i in range(n_x):
        bm.faces.new((top_front[i], top_front[i + 1], top_back[i + 1], top_back[i]))
        bm.faces.new((bot_front[i + 1], bot_front[i], bot_back[i], bot_back[i + 1]))
        bm.faces.new((bot_front[i], bot_front[i + 1], top_front[i + 1], top_front[i]))
        bm.faces.new((top_back[i], top_back[i + 1], bot_back[i + 1], bot_back[i]))
    bm.faces.new((bot_front[0], top_front[0], top_back[0], bot_back[0]))
    bm.faces.new((top_front[-1], bot_front[-1], bot_back[-1], top_back[-1]))

    for side in (-1.0, 1.0):
        pts_yz = rounded_polygon_2d([
            (-1.74, 0.086),
            (-1.59, 0.086),
            (-1.58, 0.320),
            (-1.66, 0.285),
            (-1.73, 0.145),
        ], radius=0.020, segs_per_corner=3)
        make_extruded_polygon_x(bm, pts_yz, side * (0.832 - offset_out), side * (0.892 + offset_out))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(f"{name}_mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def create_front_intakes_and_vents_cutter():
    """Boolean DIFFERENCE cutters for GT4 RS front intakes, wide curved nose slot,
    flush recessed NACA hood ducts, and fender top louvers."""
    bm = bmesh.new()

    # 1. Center front radiator intake (wider, sharper trapezoid with slanted dividers)
    center_xz = rounded_polygon_2d([
        (-0.39, 0.122),
        ( 0.39, 0.122),
        ( 0.29, 0.302),
        (-0.29, 0.302),
    ], radius=0.022, segs_per_corner=4)
    make_extruded_polygon_y(bm, center_xz, -2.35, -2.02)

    # 2. Outer left & right front radiator intakes (chamfered pentagonal/hexagonal frames)
    for side in (-1.0, 1.0):
        outer_xz = rounded_polygon_2d([
            (side * 0.45, 0.120),
            (side * 0.77, 0.132),
            (side * 0.80, 0.335),
            (side * 0.40, 0.348),
        ], radius=0.024, segs_per_corner=4)
        if side < 0:
            outer_xz = list(reversed(outer_xz))
        make_extruded_polygon_y(bm, outer_xz, -2.35, -1.84)

    # 3. Crisp, straight horizontal nose cooling slit beneath hood shutline (NO smiley curve!)
    n_s = 24
    smile_rings = []
    for i in range(n_s + 1):
        u = -1.0 + 2.0 * (i / n_s)
        x = u * 0.40
        y_surf = -2.055 + 0.095 * (u * u)
        z_mid = 0.512 - 0.004 * (u * u)  # flat/subtly arched horizontal slit, NOT smiling upward!
        smile_rings.append([
            bm.verts.new((x, y_surf - 0.12, z_mid - 0.008)),
            bm.verts.new((x, y_surf + 0.04, z_mid - 0.008)),
            bm.verts.new((x, y_surf + 0.04, z_mid + 0.008)),
            bm.verts.new((x, y_surf - 0.12, z_mid + 0.008)),
        ])
    for i in range(n_s):
        ra, rb = smile_rings[i], smile_rings[i + 1]
        for j in range(4):
            jn = (j + 1) % 4
            bm.faces.new((ra[j], rb[j], rb[jn], ra[jn]))
    bm.faces.new(list(reversed(smile_rings[0])))
    bm.faces.new(smile_rings[-1])

    # 4. Twin symmetrical sunken NACA hood ducts (centered in each half of frunk lid, completely clear of headlights!)
    for side in (-1.0, 1.0):
        cx = side * 0.285
        naca_pts = [
            (-1.56, 0.014, 0.008),
            (-1.42, 0.038, 0.024),
            (-1.26, 0.064, 0.038),
            (-1.20, 0.064, 0.038),
        ]
        rings = []
        for py, hw, depth in naca_pts:
            z_hood = catmull_rom_eval(TOP_CENTER, py) + 0.002
            rings.append([
                bm.verts.new((cx - hw, py, z_hood - depth)),
                bm.verts.new((cx + hw, py, z_hood - depth)),
                bm.verts.new((cx + hw * 1.15, py, z_hood + 0.08)),
                bm.verts.new((cx - hw * 1.15, py, z_hood + 0.08)),
            ])
        for k in range(len(rings) - 1):
            ra, rb = rings[k], rings[k + 1]
            for j in range(4):
                jn = (j + 1) % 4
                bm.faces.new((ra[j], ra[jn], rb[jn], rb[j]))
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])

    # 5. Twin GT4 RS front fender top louver vents (5 crisp slats per fender)
    for side in (-1.0, 1.0):
        x0, x1 = side * 0.64, side * 0.78
        if x0 > x1:
            x0, x1 = x1, x0
        for k in range(5):
            y0 = -1.18 + k * 0.054
            y1 = y0 + 0.030
            z_f = catmull_rom_eval(SHOULDER_Z, 0.5 * (y0 + y1)) + 0.012
            make_box_prism(bm, x0, x1, y0, y1, z_f - 0.028, z_f + 0.06, bevel=0.003)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("front_cuts_mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("front_cuts_tmp", mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def create_side_and_rear_cuts():
    bm = bmesh.new()

    for side in (-1.0, 1.0):
        # 1. Forward-sweeping diagonal 718 Cayman GT4 RS side air intake scoop
        pts_side = rounded_polygon_2d([
            (0.68, 0.27),
            (0.80, 0.27),
            (0.84, 0.72),
            (0.47, 0.67),  # sweeps forward into door scallop!
        ], radius=0.052, segs_per_corner=5)
        make_extruded_polygon_x(bm, pts_side, side * 0.770, side * 1.05)

        # 2. Flush teardrop GT4 RS quarter-window air intake scoop (right behind slim B-pillar!)
        pts_q = rounded_polygon_2d([
            (0.51, 0.915),
            (0.94, 0.920),
            (0.88, 0.995),
            (0.55, 1.080),
        ], radius=0.028, segs_per_corner=4)
        make_extruded_polygon_x(bm, pts_q, side * 0.585, side * 0.85)

    # 3. Wide trapezoidal rear license plate recess
    lp_xz = rounded_polygon_2d([
        (-0.32, 0.435),
        ( 0.32, 0.435),
        ( 0.29, 0.575),
        (-0.29, 0.575),
    ], radius=0.020, segs_per_corner=3)
    make_extruded_polygon_y(bm, lp_xz, 2.135, 2.34)

    # 4. Recessed full-width dark Porsche accent strip between taillights
    tl_xz = rounded_polygon_2d([
        (-0.62, 0.745),
        ( 0.62, 0.745),
        ( 0.60, 0.805),
        (-0.60, 0.805),
    ], radius=0.015, segs_per_corner=3)
    make_extruded_polygon_y(bm, tl_xz, 2.155, 2.34)

    # 5. Bolder, wider arched GT4 RS rear diffuser tunnel
    diff_xz = rounded_polygon_2d([
        (-0.64, 0.05),
        ( 0.64, 0.05),
        ( 0.58, 0.305),
        ( 0.00, 0.350),
        (-0.58, 0.305),
    ], radius=0.048, segs_per_corner=5)
    make_extruded_polygon_y(bm, diff_xz, 1.90, 2.34)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("side_rear_cuts_mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("side_rear_cuts_tmp", mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def create_side_intake_blades_and_rear_details():
    def make_obj(name, bm):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        mesh = bpy.data.meshes.new(f"{name}_mesh")
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        return obj

    # Pass A: side intake vane, front intake bars, SportDesign mirror stalks, integrated side skirts, diffuser strakes
    bm_a = bmesh.new()
    for side in (-1.0, 1.0):
        pts_vane = [
            (0.60, 0.49), (0.81, 0.49), (0.81, 0.525), (0.60, 0.525),
        ]
        make_extruded_polygon_x(bm_a, pts_vane, side * 0.76, side * 0.865)

        x0, x1 = side * 0.39, side * 0.74
        if x0 > x1:
            x0, x1 = x1, x0
        make_box_prism(bm_a, x0, x1, -1.94, -1.83, 0.225, 0.248, bevel=0.002)

        # SportDesign mirror stalk
        p_start = Vector((side * 0.70, -0.34, 0.835))
        p_end = Vector((side * 0.895, -0.29, 0.915))
        n_s = 14
        r_start, r_end = [], []
        for j in range(n_s):
            ang = 2.0 * math.pi * j / n_s
            dy = 0.048 * math.cos(ang)
            dz = 0.018 * math.sin(ang)
            r_start.append(bm_a.verts.new(p_start + Vector((0, dy, dz))))
            r_end.append(bm_a.verts.new(p_end + Vector((0, dy * 0.72, dz * 0.72))))
        for j in range(n_s):
            jn = (j + 1) % n_s
            bm_a.faces.new((r_start[j], r_start[jn], r_end[jn], r_end[j]))
        bm_a.faces.new(list(reversed(r_start)))
        bm_a.faces.new(r_end)

        # Integrated lower side-skirt aero blade tucked cleanly into rocker sill
        x_in, x_out = side * 0.70, side * 0.822
        if x_in > x_out:
            x_in, x_out = x_out, x_in
        make_box_prism(bm_a, x_in, x_out, -0.78, 0.88, 0.095, 0.126, bevel=0.004)

    # Rear diffuser vertical strakes (tucked cleanly inside arched upward-sweeping diffuser)
    for x_pos in (-0.45, -0.14, 0.14, 0.45):
        pts_fin = [
            (1.78, 0.165), (2.11, 0.228), (2.13, 0.315), (1.78, 0.268),
        ]
        make_extruded_polygon_x(bm_a, pts_fin, x_pos - 0.008, x_pos + 0.008)

    # Pass B: SportDesign mirror housings & neatly recessed dual round exhaust tips
    bm_b = bmesh.new()
    for side in (-1.0, 1.0):
        ret = bmesh.ops.create_uvsphere(bm_b, u_segments=24, v_segments=14, radius=1.0)
        for v in ret['verts']:
            x = v.co.x * 0.108
            y = v.co.y * 0.122
            z = v.co.z * 0.062
            y += 0.036 * (side * x / 0.108)
            z += 0.012 * (side * x / 0.108)
            v.co = Vector((side * 0.892 + x, -0.29 + y, 0.930 + z))

        # Dual wide-spaced exhaust tips neatly recessed INSIDE diffuser (flush, zero protrusion in Side view!)
        ret_e = bmesh.ops.create_cone(
            bm_b, cap_ends=True, cap_tris=False, segments=24,
            radius1=0.056, radius2=0.056, depth=0.34
        )
        rot = Matrix.Rotation(math.radians(90.0), 4, 'X')
        for v in ret_e['verts']:
            p = rot @ v.co
            v.co = Vector((side * 0.295 + p.x, 1.925 + p.y, 0.238 + p.z))

    return [make_obj("details_a_tmp", bm_a), make_obj("details_b_tmp", bm_b)]


def create_wheel_well_cutters():
    bm = bmesh.new()
    specs = [
        (Y_FRONT_AXLE, X_FRONT_WHEEL, R_FRONT, W_FRONT),
        (Y_FRONT_AXLE, -X_FRONT_WHEEL, R_FRONT, W_FRONT),
        (Y_REAR_AXLE, X_REAR_WHEEL, R_REAR, W_REAR),
        (Y_REAR_AXLE, -X_REAR_WHEEL, R_REAR, W_REAR),
    ]
    for ay, ax, r, w in specs:
        side = 1.0 if ax > 0 else -1.0
        r_well = r + 0.034
        x_inner = abs(ax) - w / 2.0 - 0.045
        x_outer = abs(ax) + w / 2.0 + 0.25
        x0, x1 = side * x_inner, side * x_outer
        if x0 > x1:
            x0, x1 = x1, x0

        n_arc = 64  # silky smooth wheel arch curvature!
        pts_yz = []
        for i in range(n_arc + 1):
            ang = math.radians(-10.0 + 200.0 * (i / n_arc))
            pts_yz.append((ay + r_well * math.cos(ang), r + r_well * math.sin(ang)))
        pts_yz.append((ay - r_well * 1.03, -0.05))
        pts_yz.append((ay + r_well * 1.03, -0.05))
        make_extruded_polygon_x(bm, pts_yz, x0, x1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("wells_mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("wells_tmp", mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def create_wheel(name, cx, cy, radius, width):
    """Closed watertight CFD tire envelope with 20-inch GT4 RS 10-Y-spoke forged relief."""
    bm = bmesh.new()
    side = 1.0 if cx > 0 else -1.0
    hw = width / 2.0
    r_rim = radius * 0.76
    r_hub = radius * 0.16

    prof = [
        (-side * hw * 0.88, 0.0),
        (-side * hw * 0.88, r_rim * 0.90),
        (-side * hw * 0.98, r_rim * 1.02),
        (-side * hw * 1.01, radius * 0.88),
        (-side * hw * 0.95, radius * 0.975),
        (-side * hw * 0.78, radius * 0.998),
        (-side * hw * 0.35, radius),
        ( side * hw * 0.35, radius),
        ( side * hw * 0.78, radius * 0.998),
        ( side * hw * 0.95, radius * 0.975),
        ( side * hw * 1.01, radius * 0.88),
        ( side * hw * 0.99, r_rim * 1.01),
        ( side * hw * 0.94, r_rim * 0.98),
        ( side * hw * 0.92, r_rim * 0.90),
        ( side * hw * 0.56, r_rim * 0.86),
        ( side * hw * 0.50, r_rim * 0.62),
        ( side * hw * 0.46, r_rim * 0.36),
        ( side * hw * 0.48, r_hub * 1.35),
        ( side * hw * 0.74, r_hub * 1.00),
        ( side * hw * 0.80, r_hub * 0.65),
        ( side * hw * 0.80, 0.0),
    ]
    if side < 0:
        prof = list(reversed(prof))

    n_seg = 80
    cz = radius
    v_start = bm.verts.new((cx + prof[0][0], cy, cz))
    v_end = bm.verts.new((cx + prof[-1][0], cy, cz))

    rings = []
    for lx, r in prof[1:-1]:
        is_spoke_zone = (lx * side > hw * 0.42) and (lx * side < hw * 0.70) and (r_hub * 1.1 < r < r_rim * 0.89)
        ring = []
        for i in range(n_seg):
            ang = 2.0 * math.pi * i / n_seg
            spoke_bump = 0.0
            if is_spoke_zone:
                u_r = (r - r_hub * 1.1) / (r_rim * 0.89 - r_hub * 1.1)
                y_wave = max(
                    math.cos(5.0 * ang + 0.16 * u_r) ** 14,
                    math.cos(5.0 * ang - 0.16 * u_r) ** 14,
                )
                spoke_bump = side * 0.034 * y_wave
            ring.append(bm.verts.new((cx + lx + spoke_bump, cy + r * math.cos(ang), cz + r * math.sin(ang))))
        rings.append(ring)

    for i in range(n_seg):
        inext = (i + 1) % n_seg
        bm.faces.new((v_start, rings[0][inext], rings[0][i]))

    for k in range(len(rings) - 1):
        ra, rb = rings[k], rings[k + 1]
        for i in range(n_seg):
            inext = (i + 1) % n_seg
            bm.faces.new((ra[i], ra[inext], rb[inext], rb[i]))

    for i in range(n_seg):
        inext = (i + 1) % n_seg
        bm.faces.new((v_end, rings[-1][i], rings[-1][inext]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(f"{name}_mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def create_swan_neck_rear_wing():
    """True-scale GT4 RS swan-neck rear wing positioned squarely over the rear decklid
    (shifted forward to Y_LE = 1.72 m so it does not overhang the bumper!)."""

    def airfoil_section(n_pts=22):
        upper, lower = [], []
        for i in range(n_pts):
            u = 0.5 * (1.0 - math.cos(math.pi * i / (n_pts - 1)))
            yt = 0.62 * (0.2969 * math.sqrt(max(u, 0.0)) - 0.1260 * u - 0.3516 * u**2 + 0.2843 * u**3 - 0.095 * u**4)
            yt = max(yt, 0.015 * (1.0 - 0.5 * u))
            yc = -0.058 * 4.0 * u * (1.0 - u)
            upper.append((u, yc + yt))
            lower.append((u, yc - yt))
        return upper + list(reversed(lower[1:-1]))

    sec = airfoil_section(22)
    # Exact user-blueprint swan-neck wing height (Z = 1.045..1.148 m, sitting cleanly below roof!)
    span_half = 0.748
    n_span = 30

    bm_blade = bmesh.new()
    rings = []
    for i in range(n_span + 1):
        t = -1.0 + 2.0 * (i / n_span)
        x = t * span_half
        ax = abs(t)
        chord = 0.265 - 0.025 * (ax ** 2.0)
        y_le = 1.695 + 0.095 * (ax ** 1.75)  # graceful backward sweep matching user's Top View blueprint!
        z_le = 1.055 + 0.016 * (ax ** 1.6)
        aoa = math.radians(10.0 - 1.5 * ax)
        ca, sa = math.cos(aoa), math.sin(aoa)

        ring = []
        for u, zt in sec:
            lc = u * chord
            lz = zt * chord
            py = y_le + lc * ca - lz * sa
            pz = z_le + lc * sa + lz * ca
            ring.append(bm_blade.verts.new((x, py, pz)))
        rings.append(ring)

    n_sec = len(sec)
    for i in range(n_span):
        ra, rb = rings[i], rings[i + 1]
        for j in range(n_sec):
            jn = (j + 1) % n_sec
            bm_blade.faces.new((ra[j], rb[j], rb[jn], ra[jn]))
    bm_blade.faces.new(list(reversed(rings[0])))
    bm_blade.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm_blade, faces=bm_blade.faces)

    mesh_blade = bpy.data.meshes.new("rear_wing_mesh")
    bm_blade.to_mesh(mesh_blade)
    bm_blade.free()
    wing_obj = bpy.data.objects.new("rear_wing", mesh_blade)
    bpy.context.collection.objects.link(wing_obj)

    # Angular GT4 RS trapezoidal endplates matching user's Side & Rear blueprint
    bm_ep = bmesh.new()
    ep_thick = 0.015
    ep_pts = rounded_polygon_2d([
        (1.705, 1.095),
        (2.045, 1.150),
        (2.065, 1.078),
        (1.915, 0.992),
        (1.735, 1.032),
    ], radius=0.016, segs_per_corner=3)
    for side in (-1.0, 1.0):
        make_extruded_polygon_x(bm_ep, ep_pts, side * (span_half - 0.010), side * (span_half + ep_thick))
    bmesh.ops.recalc_face_normals(bm_ep, faces=bm_ep.faces)
    mesh_ep = bpy.data.meshes.new("ep_mesh")
    bm_ep.to_mesh(mesh_ep)
    bm_ep.free()
    ep_obj = bpy.data.objects.new("ep_tmp", mesh_ep)
    bpy.context.collection.objects.link(ep_obj)
    add_boolean_part(wing_obj, ep_obj, 'UNION')

    # Curved GT4 RS swan-neck pylons matching user's Side & Rear blueprint
    bm_py = bmesh.new()
    swan_profile_yz = [
        (1.625, 0.905),
        (1.675, 1.005),
        (1.705, 1.095),
        (1.760, 1.152),
        (1.900, 1.155),
        (1.945, 1.118),
        (1.935, 1.068),
        (1.815, 1.068),
        (1.795, 1.108),
        (1.755, 1.102),
        (1.740, 1.005),
        (1.760, 0.905),
    ]
    for side in (-1.0, 1.0):
        px = side * 0.360
        make_extruded_polygon_x(bm_py, swan_profile_yz, px - 0.013, px + 0.013)

    bmesh.ops.recalc_face_normals(bm_py, faces=bm_py.faces)
    mesh_py = bpy.data.meshes.new("pylon_mesh")
    bm_py.to_mesh(mesh_py)
    bm_py.free()
    py_obj = bpy.data.objects.new("pylon_tmp", mesh_py)
    bpy.context.collection.objects.link(py_obj)
    add_boolean_part(wing_obj, py_obj, 'UNION')

    return wing_obj


# ---------------------------------------------------------------------------
# Surface-Conformed Crisp 3D Studio Overlays (ZERO protrusions, ZERO seams!)
# ---------------------------------------------------------------------------

def create_studio_overlays(body):
    """Build surface-conformed, smooth-edged 3D glass, headlights, wraparound taillights,
    matte-black splitter/diffuser/intake surrounds, and brake rotors/calipers for studio renders."""
    overlays = []

    def make_mat(name, color, metallic=0.0, roughness=0.35, coat=0.0, emission=0.0, ior=1.45):
        mat = bpy.data.materials.new(name)
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if "IOR" in bsdf.inputs:
            bsdf.inputs["IOR"].default_value = ior
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = coat
        if emission > 0.0 and "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
            bsdf.inputs["Emission Strength"].default_value = emission
        return mat

    # Dark tinted automotive glass (controlled Fresnel so side windows never blow out to white!)
    mat_glass      = make_mat("OV_Glass", (0.012, 0.016, 0.022), metallic=0.05, roughness=0.06, coat=0.30, ior=1.36)
    mat_black      = make_mat("OV_SatinBlack", (0.024, 0.026, 0.029), metallic=0.06, roughness=0.40, coat=0.15)
    mat_hl_in      = make_mat("OV_HeadlightInner", (0.032, 0.036, 0.044), metallic=0.45, roughness=0.18, coat=0.55)
    mat_hl_drl     = make_mat("OV_HeadlightDRL", (0.95, 0.97, 1.00), metallic=0.05, roughness=0.05, emission=1.1)
    mat_tail_dark  = make_mat("OV_TaillightSmoked", (0.28, 0.012, 0.015), metallic=0.18, roughness=0.08, coat=0.85, emission=0.35)
    mat_refl       = make_mat("OV_Reflector", (0.55, 0.018, 0.018), metallic=0.05, roughness=0.18, coat=0.6)
    mat_exhaust_in = make_mat("OV_ExhaustDark", (0.01, 0.01, 0.012), metallic=0.1, roughness=0.85)
    mat_exhaust_rm = make_mat("OV_ExhaustMetal", (0.48, 0.49, 0.52), metallic=0.92, roughness=0.22)
    mat_rotor      = make_mat("OV_BrakeRotor", (0.36, 0.37, 0.39), metallic=0.82, roughness=0.32)
    mat_caliper    = make_mat("OV_PCCBCaliper", (0.85, 0.62, 0.02), metallic=0.25, roughness=0.25, coat=0.7)

    def link_bm(name, bm, mat, weld=True):
        if weld:
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        mesh = bpy.data.meshes.new(f"{name}_mesh")
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        obj.data.materials.append(mat)
        for p in obj.data.polygons:
            p.use_smooth = True
        overlays.append(obj)
        return obj

    def sample_skin_outward(y, s, side=1.0, offset=0.005):
        """Guaranteed outward-normal offset on the body skin (never flips sign!)."""
        p = evaluate_body_point(y, s)
        p_s = evaluate_body_point(y, min(1.0, s + 0.004))
        p_y = evaluate_body_point(min(Y_TAIL, y + 0.004), s)
        t_s = p_s - p
        t_y = p_y - p
        # Cross product pointing outward from car interior (center approx (0, y, 0.55))
        n = t_y.cross(t_s)
        if n.length > 1e-8:
            n.normalize()
            to_out = Vector((p.x, 0.0, p.z - 0.52))
            if n.dot(to_out) < 0:
                n = -n
        else:
            n = Vector((0, 0, 1))
        out = p + n * offset
        return Vector((side * out.x, out.y, out.z))

    def make_skin_patch(name, y0, y1, s0_fn, s1_fn, ny, ns, mat, side=1.0, offset=0.006, both_sides=False):
        bm = bmesh.new()
        sides = (-1.0, 1.0) if both_sides else (side,)
        for sd in sides:
            grid = []
            for iy in range(ny + 1):
                uy = iy / ny
                y = y0 + (y1 - y0) * uy
                s0 = s0_fn(uy)
                s1 = s1_fn(uy)
                row = []
                for is_ in range(ns + 1):
                    us = is_ / ns
                    s = s0 + (s1 - s0) * us
                    row.append(bm.verts.new(sample_skin_outward(y, s, sd, offset)))
                grid.append(row)
            for iy in range(ny):
                for is_ in range(ns):
                    a, b = grid[iy][is_], grid[iy][is_ + 1]
                    c, d = grid[iy + 1][is_ + 1], grid[iy + 1][is_]
                    if sd > 0:
                        bm.faces.new((a, b, c, d))
                    else:
                        bm.faces.new((d, c, b, a))
        return link_bm(name, bm, mat, weld=True)

    # 1. Curved U-shaped Windshield Glass (curved header & base matching Top View blueprint!)
    def make_curved_skin_patch(name, y0_fn, y1_fn, s0_fn, s1_fn, ny, ns, mat, offset=0.007, both_sides=True):
        bm = bmesh.new()
        sides = (-1.0, 1.0) if both_sides else (1.0,)
        for sd in sides:
            grid = []
            for iy in range(ny + 1):
                uy = iy / ny
                s0 = s0_fn(uy)
                s1 = s1_fn(uy)
                row = []
                for is_ in range(ns + 1):
                    us = is_ / ns
                    s = s0 + (s1 - s0) * us
                    y0 = y0_fn(us)
                    y1 = y1_fn(us)
                    y = y0 + (y1 - y0) * uy
                    row.append(bm.verts.new(sample_skin_outward(y, s, sd, offset)))
                grid.append(row)
            for iy in range(ny):
                for is_ in range(ns):
                    a, b = grid[iy][is_], grid[iy][is_ + 1]
                    c, d = grid[iy + 1][is_ + 1], grid[iy + 1][is_]
                    if sd > 0:
                        bm.faces.new((a, b, c, d))
                    else:
                        bm.faces.new((d, c, b, a))
        return link_bm(name, bm, mat, weld=True)

    make_curved_skin_patch(
        "OV_Windshield",
        lambda us: -0.78 - 0.08 * (us ** 1.5),   # bows forward at center (us=1) like blueprint!
        lambda us: -0.05 - 0.09 * (us ** 1.5),   # curved windshield header!
        lambda uy: 0.77 + 0.03 * math.sin(math.pi * uy),
        lambda uy: 1.00,
        20, 18, mat_glass, offset=0.006, both_sides=True
    )

    # 2. Curved Rounded-Teardrop Rear Hatch Glass (curved front & rear edges matching Top View!)
    make_curved_skin_patch(
        "OV_RearHatchGlass",
        lambda us: 0.68 - 0.06 * (us ** 1.4),
        lambda us: 1.66 + 0.08 * (us ** 1.4),
        lambda uy: 0.82 + 0.03 * ((2.0 * uy - 1.0) ** 4),
        lambda uy: 1.00,
        22, 16, mat_glass, offset=0.007, both_sides=True
    )

    # 3. Dark tinted Cayman Teardrop Side Door Windows (slim B-pillar: extends cleanly to Y = 0.49!)
    make_skin_patch(
        "OV_SideWindows", -0.58, 0.49,
        lambda u: 0.675 + 0.018 * (1.0 - math.sin(math.pi * u)),
        lambda u: 0.842 - 0.030 * ((2 * u - 1) ** 2),
        22, 12, mat_glass, offset=0.007, both_sides=True
    )

    # 4. Flush 3D Porsche 718 Oval/Teardrop Headlights (ZERO z-fighting: lift >= +0.010 everywhere!)
    bm_hl_in = bmesh.new()
    bm_hl_drl = bmesh.new()
    for side in (-1.0, 1.0):
        n_u, n_v = 32, 8
        rings = []
        for iv in range(n_v + 1):
            r_frac = iv / n_v
            ring = []
            for iu in range(n_u):
                ang = 2.0 * math.pi * iu / n_u
                dy = 0.215 * r_frac * math.cos(ang)
                y = -1.73 + dy
                # Cleanly bounded on smooth front fender (s in [0.54, 0.77], clear of hood dip!)
                s_c = 0.655 + 0.015 * math.cos(ang)
                s = s_c + 0.112 * r_frac * math.sin(ang)
                lift = 0.010 + 0.014 * (1.0 - r_frac * r_frac)
                ring.append(bm_hl_in.verts.new(sample_skin_outward(y, s, side, lift)))
            rings.append(ring)
        for iv in range(n_v):
            for iu in range(n_u):
                iun = (iu + 1) % n_u
                bm_hl_in.faces.new((rings[iv][iu], rings[iv][iun], rings[iv + 1][iun], rings[iv + 1][iu]))

        for dy_o, ds_o, rad in [
            (0.0, 0.0, 0.026),
            (-0.058, -0.028, 0.010), (-0.058, 0.028, 0.010),
            (0.048, -0.028, 0.010),  (0.048, 0.028, 0.010),
        ]:
            p_dot = sample_skin_outward(-1.73 + dy_o, 0.655 + ds_o, side, 0.026)
            ret = bmesh.ops.create_uvsphere(bm_hl_drl, u_segments=10, v_segments=6, radius=rad)
            for v in ret['verts']:
                v.co += p_dot
    link_bm("OV_Headlights", bm_hl_in, mat_hl_in, weld=True)
    link_bm("OV_HeadlightDRL", bm_hl_drl, mat_hl_drl, weld=False)

    # 5. Exact User-Blueprint Rear Fascia: Wide full-wrap 718 taillights + flush curved bridge bar!
    # 5a. Flush curved dark PORSCHE bridge bar (ZERO protruding grey nubs!)
    bm_bar = bmesh.new()
    n_b = 18
    b_rings = []
    for i in range(n_b + 1):
        x = -0.44 + 0.88 * (i / n_b)
        y_out = tail_curve_y(x) + 0.002
        y_in = y_out - 0.025
        b_rings.append([
            bm_bar.verts.new((x, y_in, 0.764)),
            bm_bar.verts.new((x, y_out, 0.764)),
            bm_bar.verts.new((x, y_out, 0.790)),
            bm_bar.verts.new((x, y_in, 0.790)),
        ])
    for i in range(n_b):
        ra, rb = b_rings[i], b_rings[i + 1]
        for j in range(4):
            jn = (j + 1) % 4
            bm_bar.faces.new((ra[j], rb[j], rb[jn], ra[jn]))
    bm_bar.faces.new(list(reversed(b_rings[0])))
    bm_bar.faces.new(b_rings[-1])
    link_bm("OV_RearAccentBar", bm_bar, mat_black, weld=True)

    # 5b. Wide wrap-around 718 taillights wrapping ALL THE WAY out to the outer rear fenders (Y=1.78..2.22)!
    bm_tl = bmesh.new()
    for side in (-1.0, 1.0):
        grid = []
        ny, nz = 22, 6
        for iy in range(ny + 1):
            uy = iy / ny
            y = 1.78 + (2.218 - 1.78) * uy
            w_cur = catmull_rom_eval(BODY_HALF_WIDTH, y)
            # Sleek horizontal 718 almond height profile wrapping from outer fender to center bridge
            h_half = 0.028 * (0.35 + 0.65 * math.sin(math.pi * (0.15 + 0.75 * uy)))
            z_c = 0.778
            row = []
            for iz in range(nz + 1):
                uz = iz / nz
                z = z_c - h_half + 2.0 * h_half * uz
                x_s = w_cur * (0.945 - 0.05 * abs(uz - 0.5))
                row.append(bm_tl.verts.new((side * (x_s + 0.005), y + 0.004 * uy, z)))
            grid.append(row)
        for iy in range(ny):
            for iz in range(nz):
                a, b = grid[iy][iz], grid[iy][iz + 1]
                c, d = grid[iy + 1][iz + 1], grid[iy + 1][iz]
                if side > 0:
                    bm_tl.faces.new((a, b, c, d))
                else:
                    bm_tl.faces.new((d, c, b, a))
    link_bm("OV_Taillights", bm_tl, mat_tail_dark, weld=True)

    # 5c. Straight horizontal flush red lower bumper reflectors
    bm_ref = bmesh.new()
    for side in (-1.0, 1.0):
        grid = []
        ny = 10
        for iy in range(ny + 1):
            uy = iy / ny
            y = 2.04 + (2.195 - 2.04) * uy
            w_cur = catmull_rom_eval(BODY_HALF_WIDTH, y) * 0.96
            row = [
                bm_ref.verts.new((side * (w_cur + 0.003), y + 0.003, 0.375)),
                bm_ref.verts.new((side * (w_cur + 0.003), y + 0.003, 0.392)),
            ]
            grid.append(row)
        for iy in range(ny):
            a, b = grid[iy][0], grid[iy][1]
            c, d = grid[iy + 1][1], grid[iy + 1][0]
            if side > 0:
                bm_ref.faces.new((a, b, c, d))
            else:
                bm_ref.faces.new((d, c, b, a))
    link_bm("OV_RearReflectors", bm_ref, mat_refl, weld=True)

    # 6. Matte-black Front Splitter + Flics (exact clone of splitter slightly expanded +1.5 mm)
    ov_splitter = create_front_splitter(name="OV_SplitterBlack", offset_out=0.0015)
    ov_splitter.data.materials.append(mat_black)
    for p in ov_splitter.data.polygons:
        p.use_smooth = True
    overlays.append(ov_splitter)

    # 7. Matte-black Front Intake Interiors, Sleek Tapered Rear Diffuser + Strakes, Side Skirts, Quarter Scoops
    bm_blk = bmesh.new()
    make_box_prism(bm_blk, -0.36, 0.36, -2.05, -1.98, 0.120, 0.302)
    for side in (-1.0, 1.0):
        x0, x1 = side * 0.42, side * 0.75
        if x0 > x1:
            x0, x1 = x1, x0
        make_box_prism(bm_blk, x0, x1, -1.89, -1.81, 0.122, 0.335)
        pts_sb = rounded_polygon_2d([
            (0.67, 0.275), (0.79, 0.275), (0.83, 0.715), (0.55, 0.695)
        ], radius=0.042, segs_per_corner=4)
        make_extruded_polygon_x(bm_blk, pts_sb, side * 0.760, side * 0.805)
        pts_q = rounded_polygon_2d([
            (0.56, 0.918), (0.91, 0.922), (0.86, 0.980), (0.60, 1.055)
        ], radius=0.025, segs_per_corner=4)
        make_extruded_polygon_x(bm_blk, pts_q, side * 0.575, side * 0.650)
        sx0, sx1 = side * 0.74, side * 0.824
        if sx0 > sx1:
            sx0, sx1 = sx1, sx0
        make_box_prism(bm_blk, sx0, sx1, -0.78, 0.88, 0.094, 0.126, bevel=0.004)

    # Sleek, upward-swept matte-black rear diffuser tucked cleanly inside the arched diffuser cavity
    # (follows BOTTOM_CENTER upward slope so ZERO boxy hanging block below the bumper!)
    diff_xz = rounded_polygon_2d([
        (-0.56, 0.178), (0.56, 0.178), (0.52, 0.295), (0.00, 0.332), (-0.52, 0.295)
    ], radius=0.042, segs_per_corner=5)
    make_extruded_polygon_y(bm_blk, diff_xz, 1.88, 1.97)
    for x_pos in (-0.45, -0.14, 0.14, 0.45):
        pts_fin = [
            (1.78, 0.165), (2.11, 0.228), (2.13, 0.315), (1.78, 0.268),
        ]
        make_extruded_polygon_x(bm_blk, pts_fin, x_pos - 0.0095, x_pos + 0.0095)
    link_bm("OV_BlackTrim", bm_blk, mat_black, weld=False)

    # 8. Larger, thicker-walled metallic dual exhaust tips cleanly recessed inside diffuser
    bm_ex_rm = bmesh.new()
    bm_ex_in = bmesh.new()
    rot_x = Matrix.Rotation(math.radians(90.0), 4, 'X')
    for side in (-1.0, 1.0):
        ret1 = bmesh.ops.create_cone(bm_ex_rm, cap_ends=True, segments=28, radius1=0.058, radius2=0.058, depth=0.12)
        for v in ret1['verts']:
            p = rot_x @ v.co
            v.co = Vector((side * 0.295 + p.x, 2.045 + p.y, 0.238 + p.z))
        ret2 = bmesh.ops.create_cone(bm_ex_in, cap_ends=True, segments=24, radius1=0.047, radius2=0.047, depth=0.05)
        for v in ret2['verts']:
            p = rot_x @ v.co
            v.co = Vector((side * 0.295 + p.x, 2.088 + p.y, 0.238 + p.z))
    link_bm("OV_ExhaustRings", bm_ex_rm, mat_exhaust_rm, weld=False)
    link_bm("OV_ExhaustBores", bm_ex_in, mat_exhaust_in, weld=False)

    # 9. Visible Porsche Brake Rotors & Yellow PCCB Calipers behind the forged wheel spokes!
    bm_rot = bmesh.new()
    bm_cal = bmesh.new()
    rot_y = Matrix.Rotation(math.radians(90.0), 4, 'Y')
    for ay, ax, r, w in [
        (Y_FRONT_AXLE,  X_FRONT_WHEEL, R_FRONT, W_FRONT),
        (Y_FRONT_AXLE, -X_FRONT_WHEEL, R_FRONT, W_FRONT),
        (Y_REAR_AXLE,   X_REAR_WHEEL,  R_REAR,  W_REAR),
        (Y_REAR_AXLE,  -X_REAR_WHEEL,  R_REAR,  W_REAR),
    ]:
        side = 1.0 if ax > 0 else -1.0
        hw = w / 2.0
        # Brake rotor disc sitting just inside the recessed wheel barrel
        ret_r = bmesh.ops.create_cone(bm_rot, cap_ends=True, segments=32, radius1=r * 0.56, radius2=r * 0.56, depth=0.016)
        for v in ret_r['verts']:
            p = rot_y @ v.co
            v.co = Vector((ax + side * hw * 0.54 + p.x, ay + p.y, r + p.z))
        # Yellow PCCB brake caliper tucked behind upper-rear/front of rotor
        cal_y = ay + (0.12 if ay < 0 else -0.12)
        make_box_prism(bm_cal, ax + side * hw * 0.50, ax + side * hw * 0.64, cal_y - 0.045, cal_y + 0.045, r - 0.075, r + 0.085, bevel=0.012)
    link_bm("OV_BrakeRotors", bm_rot, mat_rotor, weld=False)
    link_bm("OV_PCCBCalipers", bm_cal, mat_caliper, weld=False)

    return overlays


def verify_watertight(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    boundary = sum(1 for e in bm.edges if len(e.link_faces) == 1)
    non_manifold = sum(1 for e in bm.edges if len(e.link_faces) != 2)
    vol = bm.calc_volume(signed=True)
    tris = sum(max(1, len(f.verts) - 2) for f in bm.faces)
    bm.free()

    bb = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs, ys, zs = [p.x for p in bb], [p.y for p in bb], [p.z for p in bb]
    dims = (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
    print(f"  [{obj.name:18s}] tris={tris:6d}  vol={vol:8.4f} m3  boundary={boundary}  non_manifold={non_manifold}  "
          f"dims=({dims[0]:.3f}, {dims[1]:.3f}, {dims[2]:.3f})  z=[{min(zs):.3f}, {max(zs):.3f}]")
    return boundary == 0 and non_manifold == 0 and vol > 0.0


def setup_studio_materials(body, wheels, wing):
    def make_mat(name, color, metallic=0.0, roughness=0.35, coat=0.0):
        mat = bpy.data.materials.new(name)
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = coat
        return mat

    mat_paint = make_mat("GT4RS_GentianBlue", (0.020, 0.115, 0.360), metallic=0.35, roughness=0.18, coat=0.95)
    mat_wing  = make_mat("GT4RS_Carbon", (0.030, 0.032, 0.036), metallic=0.14, roughness=0.26, coat=0.45)
    mat_tire  = make_mat("GT4RS_Tire", (0.032, 0.032, 0.036), metallic=0.0, roughness=0.72)
    mat_rim   = make_mat("GT4RS_ForgedSilver", (0.52, 0.53, 0.56), metallic=0.88, roughness=0.22)
    mat_brake = make_mat("GT4RS_BrakeBacking", (0.05, 0.055, 0.06), metallic=0.35, roughness=0.55)

    body.data.materials.clear()
    body.data.materials.append(mat_paint)

    wing.data.materials.clear()
    wing.data.materials.append(mat_wing)

    for w in wheels:
        w.data.materials.clear()
        w.data.materials.append(mat_tire)
        w.data.materials.append(mat_rim)
        w.data.materials.append(mat_brake)
        is_front = "front" in w.name
        ay = Y_FRONT_AXLE if is_front else Y_REAR_AXLE
        ax = X_FRONT_WHEEL if is_front else X_REAR_WHEEL
        hw = (W_FRONT if is_front else W_REAR) / 2.0
        r = R_FRONT if is_front else R_REAR
        side = 1.0 if "left" in w.name else -1.0
        for p in w.data.polygons:
            dr = math.hypot(p.center.y - ay, p.center.z - r)
            lx = (p.center.x - side * ax) * side
            if dr < r * 0.74:
                if lx > hw * 0.62 or dr > r * 0.67 or dr < r * 0.18:
                    p.material_index = 1
                else:
                    p.material_index = 2

    overlays = create_studio_overlays(body)

    for obj in [body, wing] + wheels:
        for p in obj.data.polygons:
            p.use_smooth = True
        es = obj.modifiers.new(name="RenderSharpCreases", type='EDGE_SPLIT')
        es.split_angle = math.radians(36.0)
        es.use_edge_angle = True

    return overlays


def render_views(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 28
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 960
    scene.render.resolution_y = 600
    scene.render.image_settings.file_format = 'PNG'

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.82, 0.84, 0.88, 1.0)
    bg.inputs["Strength"].default_value = 0.60

    bpy.ops.mesh.primitive_plane_add(size=30.0, location=(0, 0, -0.001))
    floor = bpy.context.active_object
    floor.name = "StudioFloor"
    mat_floor = bpy.data.materials.new("StudioFloorMat")
    bsdf = mat_floor.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.78, 0.80, 0.83, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.48
    floor.data.materials.append(mat_floor)

    lights = [
        ("KeyLight",  (4.8, -5.2, 4.4), 880.0, 3.8),
        ("FillLight", (-5.2, -2.5, 3.0), 400.0, 4.8),
        ("RimLight",  (1.5,  5.5, 4.0), 650.0, 4.2),
    ]
    for lname, loc, energy, size in lights:
        ldata = bpy.data.lights.new(lname, type='AREA')
        ldata.energy = energy
        ldata.size = size
        lobj = bpy.data.objects.new(lname, ldata)
        bpy.context.collection.objects.link(lobj)
        lobj.location = Vector(loc)
        direction = Vector((0, 0, 0.6)) - lobj.location
        lobj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()

    cam_data = bpy.data.cameras.new("StudioCam")
    cam_obj = bpy.data.objects.new("StudioCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    views = [
        ("01_front_34.png", ( 3.95, -4.95, 1.45), (0.0, -0.05, 0.56), False, 52.0, 'Y'),
        ("02_rear_34.png",  ( 4.05,  5.05, 1.50), (0.0,  0.10, 0.60), False, 52.0, 'Y'),
        ("03_side.png",     ( 8.00,  0.00, 0.63), (0.0,  0.00, 0.63), True,  5.10, 'Y'),
        ("04_front.png",    ( 0.00, -7.50, 0.63), (0.0,  0.00, 0.63), True,  2.45, 'Y'),
        ("05_rear.png",     ( 0.00,  7.50, 0.63), (0.0,  0.00, 0.63), True,  2.45, 'Y'),
        ("06_top.png",      ( 0.00,  0.00, 8.50), (0.0,  0.00, 0.60), True,  5.10, 'X'),
    ]

    for fname, loc, target, ortho, val, up_axis in views:
        cam_obj.location = Vector(loc)
        direction = Vector(target) - cam_obj.location
        if fname == "06_top.png":
            cam_obj.rotation_euler = (0.0, 0.0, math.radians(-90.0))
        else:
            cam_obj.rotation_euler = direction.to_track_quat('-Z', up_axis).to_euler()
        if ortho:
            cam_data.type = 'ORTHO'
            cam_data.ortho_scale = val
        else:
            cam_data.type = 'PERSP'
            cam_data.lens = val
        scene.render.filepath = os.path.join(out_dir, fname)
        bpy.ops.render.render(write_still=True)
        print(f"Rendered {scene.render.filepath}")

    for obj in list(bpy.data.objects):
        if obj.name in ("StudioFloor", "StudioCam", "KeyLight", "FillLight", "RimLight"):
            bpy.data.objects.remove(obj, do_unlink=True)


def build_car():
    clear_scene()
    body = create_body_shell()

    front_cuts = create_front_intakes_and_vents_cutter()
    add_boolean_part(body, front_cuts, 'DIFFERENCE')

    side_rear_cuts = create_side_and_rear_cuts()
    add_boolean_part(body, side_rear_cuts, 'DIFFERENCE')

    splitter = create_front_splitter()
    add_boolean_part(body, splitter, 'UNION')

    for detail_obj in create_side_intake_blades_and_rear_details():
        add_boolean_part(body, detail_obj, 'UNION')

    wells = create_wheel_well_cutters()
    add_boolean_part(body, wells, 'DIFFERENCE')

    bm = bmesh.new()
    bm.from_mesh(body.data)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    # Remove any stray loose wire edges / tiny disconnected boolean slivers
    wire_edges = [e for e in bm.edges if len(e.link_faces) == 0]
    if wire_edges:
        bmesh.ops.delete(bm, geom=wire_edges, context='EDGES')
    loose_verts = [v for v in bm.verts if len(v.link_faces) == 0]
    if loose_verts:
        bmesh.ops.delete(bm, geom=loose_verts, context='VERTS')
    bmesh.ops.dissolve_degenerate(bm, dist=5e-5, edges=bm.edges)
    open_edges = [e for e in bm.edges if len(e.link_faces) == 1]
    if open_edges:
        bmesh.ops.holes_fill(bm, edges=open_edges, sides=0)
        bmesh.ops.triangulate(bm, faces=bm.faces)
    # Keep only the largest connected manifold component
    visited = set()
    components = []
    for f in bm.faces:
        if f in visited:
            continue
        comp = []
        stack = [f]
        visited.add(f)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for e in cur.edges:
                for nf in e.link_faces:
                    if nf not in visited:
                        visited.add(nf)
                        stack.append(nf)
        components.append(comp)
    if len(components) > 1:
        components.sort(key=len, reverse=True)
        drop = [f for c in components[1:] for f in c]
        bmesh.ops.delete(bm, geom=drop, context='FACES')
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(body.data)
    bm.free()

    wheels = [
        create_wheel("wheel_front_left",   X_FRONT_WHEEL, Y_FRONT_AXLE, R_FRONT, W_FRONT),
        create_wheel("wheel_front_right", -X_FRONT_WHEEL, Y_FRONT_AXLE, R_FRONT, W_FRONT),
        create_wheel("wheel_rear_left",    X_REAR_WHEEL,  Y_REAR_AXLE,  R_REAR,  W_REAR),
        create_wheel("wheel_rear_right",  -X_REAR_WHEEL,  Y_REAR_AXLE,  R_REAR,  W_REAR),
    ]

    wing = create_swan_neck_rear_wing()

    all_parts = [body, wing] + wheels
    bpy.ops.object.select_all(action='DESELECT')
    for obj in all_parts:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    print("=== Mesh Verification ===")
    all_ok = True
    for obj in all_parts:
        ok = verify_watertight(obj)
        all_ok = all_ok and ok
    print(f"All parts watertight & positive volume: {all_ok}")

    return body, wheels, wing


def export_stls(parts, stl_dir, forward_axis='Y', up_axis='Z', z_lift=0.0, swap_lr=False):
    os.makedirs(stl_dir, exist_ok=True)
    for obj in parts:
        orig_z = obj.location.z
        if z_lift != 0.0:
            obj.location.z = orig_z + z_lift
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        out_name = obj.name
        if swap_lr:
            if out_name.endswith("_left"):
                out_name = out_name[:-5] + "_right"
            elif out_name.endswith("_right"):
                out_name = out_name[:-6] + "_left"
        out_path = os.path.join(stl_dir, f"{out_name}.stl")
        bpy.ops.wm.stl_export(
            filepath=out_path,
            export_selected_objects=True,
            ascii_format=False,
            global_scale=1.0,
            use_scene_unit=True,
            forward_axis=forward_axis,
            up_axis=up_axis,
            apply_modifiers=False,
        )
        if z_lift != 0.0:
            obj.location.z = orig_z
        print(f"Exported STL: {out_path}")


def attach_blueprint_references(bp_dir):
    """Add the user's 4 calibrated orthographic blueprint images as Reference Empties in a
    'Blueprints' collection inside the .blend file (1:1 metric scale, hidden from render)."""
    if not bp_dir or not os.path.isdir(bp_dir):
        return
    col = bpy.data.collections.new("Blueprints")
    bpy.context.scene.collection.children.link(col)
    specs = [
        # (filename, name, location, rotation_deg, display_size)
        ("bp_side.png",  "BP_Side",  (-2.2, 0.0, 0.635), (90, 0, -90), 4.456),
        ("bp_top.png",   "BP_Top",   ( 0.0, 0.0, -0.02), ( 0, 0,  90), 4.456),
        ("bp_front.png", "BP_Front", ( 0.0, 2.8, 0.635), (90, 0,   0), 1.994),
        ("bp_rear.png",  "BP_Rear",  ( 0.0,-2.8, 0.635), (90, 0, 180), 1.994),
    ]
    for fname, name, loc, rot, size in specs:
        fpath = os.path.abspath(os.path.join(bp_dir, fname))
        if not os.path.exists(fpath):
            continue
        empty = bpy.data.objects.new(name, None)
        empty.empty_display_type = 'IMAGE'
        empty.empty_display_size = size
        empty.data = bpy.data.images.load(fpath, check_existing=True)
        empty.location = Vector(loc)
        empty.rotation_euler = tuple(math.radians(a) for a in rot)
        empty.use_empty_image_alpha = True
        empty.color[3] = 0.35
        empty.hide_render = True
        col.objects.link(empty)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--render-dir", default="")
    parser.add_argument("--blend-out", default="")
    parser.add_argument("--stl-dir", default="")
    parser.add_argument("--easycfd-stl-dir", default="")
    parser.add_argument("--blueprint-dir", default="assets/models/porsche-718-cayman-gt4-rs/blueprints")
    args = parser.parse_args(argv)

    body, wheels, wing = build_car()
    parts = [body, wing] + wheels

    if args.stl_dir:
        export_stls(parts, args.stl_dir, forward_axis='Y', up_axis='Z', z_lift=0.0)

    if args.easycfd_stl_dir:
        for obj in parts:
            obj.rotation_euler = (0.0, 0.0, math.radians(-90.0))
        bpy.ops.object.select_all(action='DESELECT')
        for obj in parts:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = body
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
        export_stls(parts, args.easycfd_stl_dir, forward_axis='Y', up_axis='Z', z_lift=0.01, swap_lr=True)
        for obj in parts:
            obj.rotation_euler = (0.0, 0.0, math.radians(90.0))
        bpy.ops.object.select_all(action='DESELECT')
        for obj in parts:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = body
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)

    if args.blend_out:
        attach_blueprint_references(args.blueprint_dir)
        os.makedirs(os.path.dirname(args.blend_out), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=args.blend_out)
        print(f"Saved Blender file: {args.blend_out}")

    if args.render_dir:
        setup_studio_materials(body, wheels, wing)
        render_views(args.render_dir)


if __name__ == "__main__":
    main()
