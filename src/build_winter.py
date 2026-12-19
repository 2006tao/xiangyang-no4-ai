"""Winter Snow Edition Geometry & Material Transformer for Xiangyang No. 4 High School ↔ Shuiyunshu.

Exports apply_winter_season(scene, osm_data, mats) creating the `Winter_Snow_Season` collection:
  A. Organic 3D snow blankets over campus lawns, forecourt beds, Shuiyunshu lawns, soccer infields
     and 学海 island + shoveled 至善广场 avenue with sculpted snowbanks around avenue, pillars & 校徽岛
  B. 3D snow caps on building roofs (exact Z queried from built meshes), South Gate, Gym,
     Shuiyunshu gatehouse, 劝学长廊 pitched glass (~75% covered), 学海 coping, benches, pillars & cars
  C. Translucent scalloped shoreline ice shelf hugging 学海 banks and circular tree island
  D. Non-destructive normal-based top snow dusting (alpha-card safe!) + damp wet paving + cold water
  E. Spatial 3D-grid warm 3000K amber classroom/corridor window glow on ~55% of dark_interior bays
  F. ~1,400 delicate faceted drifting snowflakes cleared >1.8m from every scene camera
"""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

from geom import (
    _inset_poly_miter,
    ensure_ccw,
    finish_bmesh_object,
    poly_osm_to_bl,
)

WINTER_COL_NAME = "Winter_Snow_Season"
_WINT_TAG = "_WINT_"

# Exact master frames matching build_campus_arch.py / build_campus_grounds.py / build_shuiyunshu.py
PLAZA_OX, PLAZA_OY, PLAZA_ANG = 20.83, -106.08, 0.142
GATE_OX, GATE_OY, GATE_ANG = 31.0, -176.0, 0.1348
SG_CX, SG_CY = 26.4, -156.73
SYS_GX, SYS_GY, SYS_GROT = -328.0, -118.0, -0.16
XUEHAI_ISL_X, XUEHAI_ISL_Y, XUEHAI_ISL_ROUT, XUEHAI_ISL_RIN = 35.0, 62.0, 5.20, 4.72


# ---------------------------------------------------------------------------
# Fast deterministic geometry & noise helpers
# ---------------------------------------------------------------------------
def _l2w(cx, cy, ang, lx, ly):
    ca, sa = math.cos(ang), math.sin(ang)
    return (cx + lx * ca - ly * sa, cy + lx * sa + ly * ca)


def _w2l(cx, cy, ang, wx, wy):
    dx, dy = wx - cx, wy - cy
    ca, sa = math.cos(ang), math.sin(ang)
    return (dx * ca + dy * sa, -dx * sa + dy * ca)


def _drift_z(x, y, amp=0.036, seed=0.0):
    s = seed * 1.73
    v = (
        0.52 * math.sin(0.19 * x + 0.13 * y + s)
        + 0.30 * math.cos(0.41 * x - 0.37 * y + s * 1.7)
        + 0.18 * math.sin(0.93 * x + 0.81 * y - s * 0.9)
    )
    return v * amp


def _poly_bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def _point_in_poly(x, y, pts, bb=None):
    if bb is not None and (x < bb[0] or x > bb[2] or y < bb[1] or y > bb[3]):
        return False
    inside = False
    n = len(pts)
    j = n - 1
    for i in range(n):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _poly_signed_area(pts):
    s = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return 0.5 * s


def _poly_to_segs(pts, pad=0.0):
    bb = _poly_bbox(pts)
    return (pts, (bb[0] - pad, bb[1] - pad, bb[2] + pad, bb[3] + pad))


def _make_road_segs(pts, half_w):
    segs = []
    min_x = min_y = 1e9
    max_x = max_y = -1e9
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        dx, dy = x2 - x1, y2 - y1
        l2 = dx * dx + dy * dy
        if l2 < 1e-4:
            continue
        segs.append((x1, y1, dx, dy, 1.0 / l2))
        min_x = min(min_x, x1, x2)
        min_y = min(min_y, y1, y2)
        max_x = max(max_x, x1, x2)
        max_y = max(max_y, y1, y2)
    if not segs:
        return None
    return (segs, half_w * half_w, (min_x - half_w, min_y - half_w, max_x + half_w, max_y + half_w))


def _near_road_list(x, y, road_entries):
    for segs, hw2, bb in road_entries:
        if x < bb[0] or x > bb[2] or y < bb[1] or y > bb[3]:
            continue
        for x1, y1, dx, dy, inv_l2 in segs:
            t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) * inv_l2))
            px, py = x1 + dx * t, y1 + dy * t
            if (x - px) ** 2 + (y - py) ** 2 <= hw2:
                return True
    return False


def _resample_polyline(pts, step=1.8, closed=False):
    work = list(pts) + ([pts[0]] if closed else [])
    out = []
    for i in range(len(work) - 1):
        x1, y1 = work[i]
        x2, y2 = work[i + 1]
        dx, dy = x2 - x1, y2 - y1
        elen = math.hypot(dx, dy)
        if elen < 1e-4:
            continue
        ux, uy = dx / elen, dy / elen
        n = max(1, int(round(elen / step)))
        for k in range(n):
            t = k / n
            out.append((x1 + dx * t, y1 + dy * t, ux, uy))
    if not closed and len(work) >= 2:
        dx, dy = work[-1][0] - work[-2][0], work[-1][1] - work[-2][1]
        elen = max(1e-4, math.hypot(dx, dy))
        out.append((work[-1][0], work[-1][1], dx / elen, dy / elen))
    return out


def _safe_inset_poly(pts, inset):
    ccw = ensure_ccw(list(pts))
    if abs(_poly_signed_area(ccw)) < 4.0:
        return ccw
    try:
        res = _inset_poly_miter(ccw, inset)
        if len(res) >= 3 and _poly_signed_area(res) > 0.5:
            return res
    except Exception:
        pass
    cx = sum(p[0] for p in ccw) / len(ccw)
    cy = sum(p[1] for p in ccw) / len(ccw)
    return [(cx + (p[0] - cx) * 0.90, cy + (p[1] - cy) * 0.90) for p in ccw]


def _add_grid_snow_poly(bm, pts, z_base, thick=0.115, step=3.2, drift_amp=0.036,
                        mat_idx=0, seed=0.0, exclude_fn=None, edge_taper=True):
    """Builds a subdivided undulating snow blanket inside `pts`, dropping excluded cells cleanly."""
    if len(pts) < 3:
        return 0
    bb = _poly_bbox(pts)
    nx = max(2, min(140, int(math.ceil((bb[2] - bb[0]) / step))))
    ny = max(2, min(140, int(math.ceil((bb[3] - bb[1]) / step))))
    dx = (bb[2] - bb[0]) / nx
    dy = (bb[3] - bb[1]) / ny

    keep = [[False] * nx for _ in range(ny)]
    kept_any = False
    for j in range(ny):
        cy = bb[1] + (j + 0.5) * dy
        for i in range(nx):
            cx = bb[0] + (i + 0.5) * dx
            if _point_in_poly(cx, cy, pts, bb) and (exclude_fn is None or not exclude_fn(cx, cy)):
                keep[j][i] = True
                kept_any = True
    if not kept_any:
        return 0

    verts = {}

    def _get_v(gi, gj):
        key = (gi, gj)
        v = verts.get(key)
        if v is not None:
            return v
        vx = bb[0] + gi * dx
        vy = bb[1] + gj * dy
        # Count adjacent kept quads: boundary vertices (<4) taper smoothly toward lawn surface
        adj = 0
        for dj in (-1, 0):
            for di in (-1, 0):
                ii, jj = gi + di, gj + dj
                if 0 <= ii < nx and 0 <= jj < ny and keep[jj][ii]:
                    adj += 1
        if edge_taper and adj <= 2:
            vz = z_base + 0.018
        elif edge_taper and adj == 3:
            vz = z_base + thick * 0.72 + _drift_z(vx, vy, drift_amp * 0.7, seed)
        else:
            vz = z_base + thick + _drift_z(vx, vy, drift_amp, seed)
        v = bm.verts.new((vx, vy, vz))
        verts[key] = v
        return v

    faces_added = 0
    for j in range(ny):
        for i in range(nx):
            if not keep[j][i]:
                continue
            f = bm.faces.new((_get_v(i, j), _get_v(i + 1, j), _get_v(i + 1, j + 1), _get_v(i, j + 1)))
            f.material_index = mat_idx
            f.smooth = True
            faces_added += 1
    return faces_added


def _add_pillowed_box_snow(bm, cx, cy, rot_z, sx, sy, z_base, height=0.10, nx=4, ny=4,
                           drift_amp=0.016, mat_idx=0, seed=0.0, skirt_drop=0.012):
    """Builds a smooth rounded snow pillow seated cleanly onto a horizontal surface."""
    grid = []
    for j in range(ny + 1):
        v = j / ny
        sv = math.sin(v * math.pi) ** 0.52
        ly = (v - 0.5) * sy
        row = []
        for i in range(nx + 1):
            u = i / nx
            su = math.sin(u * math.pi) ** 0.52
            lx = (u - 0.5) * sx
            wx, wy = _l2w(cx, cy, rot_z, lx, ly)
            dome = su * sv
            if dome < 1e-4:
                wz = z_base - skirt_drop
            else:
                wz = z_base + height * (0.28 + 0.72 * dome) + _drift_z(wx, wy, drift_amp * dome, seed)
            row.append(bm.verts.new((wx, wy, wz)))
        grid.append(row)
    for j in range(ny):
        for i in range(nx):
            f = bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
            f.material_index = mat_idx
            f.smooth = True


def _add_disk_snow(bm, cx, cy, r_max, z_base, height=0.13, rings=4, segs=36,
                   drift_amp=0.025, mat_idx=0, seed=0.0):
    c_v = bm.verts.new((cx, cy, z_base + height + _drift_z(cx, cy, drift_amp, seed)))
    ring_vs = []
    for ri in range(1, rings + 1):
        t = ri / rings
        r = r_max * t
        prof = math.cos(t * math.pi * 0.5) ** 0.55 if ri < rings else 0.0
        row = []
        for s in range(segs):
            a = 2.0 * math.pi * s / segs
            px, py = cx + math.cos(a) * r, cy + math.sin(a) * r
            wz = (z_base - 0.015) if ri == rings else (z_base + height * (0.25 + 0.75 * prof) + _drift_z(px, py, drift_amp * prof, seed))
            row.append(bm.verts.new((px, py, wz)))
        ring_vs.append(row)
    for s in range(segs):
        sn = (s + 1) % segs
        f = bm.faces.new((c_v, ring_vs[0][s], ring_vs[0][sn]))
        f.material_index = mat_idx
        f.smooth = True
    for ri in range(rings - 1):
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((ring_vs[ri][s], ring_vs[ri + 1][s], ring_vs[ri + 1][sn], ring_vs[ri][sn]))
            f.material_index = mat_idx
            f.smooth = True


def _add_snowbank_ribbon(bm, pts_xy, z_base, width=1.8, h_lo=0.22, h_hi=0.36,
                         step=1.45, closed=False, mat_crest=0, mat_slush=1, seed=0.0):
    """Builds an undulating shoveled snowbank with slush lower shoulders and fresh snow crest."""
    samps = _resample_polyline(pts_xy, step=step, closed=closed)
    if len(samps) < 2:
        return
    hw = width * 0.5
    # 5 cross-section offsets: outer slush skirt -> shoulder -> crest -> inner shoulder -> inner slush skirt
    u_offs = (-1.0, -0.56, 0.0, 0.56, 1.0)
    rows = []
    for k, (x, y, ux, uy) in enumerate(samps):
        nx, ny = -uy, ux
        end_fade = 1.0
        if not closed:
            if k == 0 or k == len(samps) - 1:
                end_fade = 0.25
            elif k == 1 or k == len(samps) - 2:
                end_fade = 0.72
        pulse = 0.5 + 0.5 * math.sin(0.31 * k + seed * 1.9 + 0.22 * math.cos(0.17 * x - 0.19 * y))
        h = (h_lo + (h_hi - h_lo) * pulse) * end_fade
        w_jit = hw * (0.86 + 0.26 * (0.5 + 0.5 * math.cos(0.27 * k + seed)))
        row = []
        for idx, u in enumerate(u_offs):
            ox = nx * (u * w_jit)
            oy = ny * (u * w_jit)
            if idx in (0, 4):
                vz = z_base - 0.015
            elif idx in (1, 3):
                vz = z_base + h * 0.56 + _drift_z(x + ox, y + oy, 0.025, seed + idx)
            else:
                vz = z_base + h + _drift_z(x + ox, y + oy, 0.032, seed + 5.0)
            row.append(bm.verts.new((x + ox, y + oy, vz)))
        rows.append(row)
    if closed:
        rows.append(rows[0])
    # Assign lower outer bands to snow_packed_slush, top 2 crest bands to snow_fresh
    strip_mats = (mat_slush, mat_crest, mat_crest, mat_slush)
    for k in range(len(rows) - 1):
        for c in range(4):
            f = bm.faces.new((rows[k][c], rows[k][c + 1], rows[k + 1][c + 1], rows[k + 1][c]))
            f.material_index = strip_mats[c]
            f.smooth = True


# ---------------------------------------------------------------------------
# Material library guard & non-destructive winter shader transformations
# ---------------------------------------------------------------------------
def _ensure_winter_materials(mats):
    if mats is None:
        mats = {}
    keys = ("snow_fresh", "snow_packed_slush", "ice_lake_rim", "winter_warm_classroom_glow", "snowflake_mat")
    for k in keys:
        if k not in mats or mats[k] is None:
            existing = bpy.data.materials.get(k)
            if existing is not None:
                mats[k] = existing
    if any(k not in mats or mats[k] is None for k in keys):
        import materials as mat_mod
        mat_mod._make_winter_snow_materials(mats)
    return mats


def _mix_rgba(nt, blend="MIX", fac=0.5, name=""):
    node = nt.nodes.new("ShaderNodeMix")
    node.data_type = "RGBA"
    node.blend_type = blend
    if name:
        node.name = name
    fac_in = next(s for s in node.inputs if s.type == "VALUE")
    rgba_ins = [s for s in node.inputs if s.type == "RGBA"]
    fac_in.default_value = fac
    res_out = next(s for s in node.outputs if s.type == "RGBA")
    return node, fac_in, rgba_ins[0], rgba_ins[1], res_out


def _make_snow_bsdf_in_tree(nt, prefix, tint_lo=(0.74, 0.81, 0.91, 1.0), tint_hi=(0.88, 0.92, 0.97, 1.0),
                            sss_w=0.42, rough_lo=0.44, rough_hi=0.68, sparkle=True):
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    geo.name = f"{prefix}Geo"
    n_tex = nt.nodes.new("ShaderNodeTexNoise")
    n_tex.name = f"{prefix}Noise"
    n_tex.inputs["Scale"].default_value = 3.2
    n_tex.inputs["Detail"].default_value = 5.0
    n_tex.inputs["Roughness"].default_value = 0.58
    nt.links.new(geo.outputs["Position"], n_tex.inputs["Vector"])

    _, f_col, a_col, b_col, c_col = _mix_rgba(nt, "MIX", 0.5, f"{prefix}ColMix")
    a_col.default_value = tint_lo
    b_col.default_value = tint_hi
    nt.links.new(n_tex.outputs["Fac"], f_col)

    r_map = nt.nodes.new("ShaderNodeMapRange")
    r_map.name = f"{prefix}Rough"
    r_map.inputs["From Min"].default_value = 0.25
    r_map.inputs["From Max"].default_value = 0.75
    r_map.inputs["To Min"].default_value = rough_lo
    r_map.inputs["To Max"].default_value = rough_hi
    nt.links.new(n_tex.outputs["Fac"], r_map.inputs["Value"])

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.name = f"{prefix}BSDF"
    nt.links.new(c_col, bsdf.inputs["Base Color"])
    nt.links.new(r_map.outputs["Result"], bsdf.inputs["Roughness"])
    bsdf.inputs["Specular IOR Level"].default_value = 0.50
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = sss_w
        bsdf.inputs["Subsurface Scale"].default_value = 0.06
        bsdf.inputs["Subsurface Radius"].default_value = (0.45, 0.72, 1.0)
    if sparkle and "Coat Weight" in bsdf.inputs:
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.name = f"{prefix}Vor"
        vor.feature = "F1"
        vor.inputs["Scale"].default_value = 140.0
        nt.links.new(geo.outputs["Position"], vor.inputs["Vector"])
        sp = nt.nodes.new("ShaderNodeMapRange")
        sp.name = f"{prefix}SpMap"
        sp.clamp = True
        sp.inputs["From Min"].default_value = 0.0
        sp.inputs["From Max"].default_value = 0.12
        sp.inputs["To Min"].default_value = 0.78
        sp.inputs["To Max"].default_value = 0.0
        nt.links.new(vor.outputs["Distance"], sp.inputs["Value"])
        nt.links.new(sp.outputs["Result"], bsdf.inputs["Coat Weight"])
        bsdf.inputs["Coat Roughness"].default_value = 0.05
    return geo, bsdf


def _find_surface_splice_socket(nt):
    """Returns the Shader input socket to splice snow into, preserving Transparent BSDF alpha cutouts."""
    out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.inputs["Surface"].is_linked), None)
    if out is None:
        return None
    src_node = out.inputs["Surface"].links[0].from_node
    # Alpha-cutout foliage sprays terminate in MixShader(Fac=Alpha, Transparent, LeafShader)
    if src_node.type == "MIX_SHADER":
        in1, in2 = src_node.inputs[1], src_node.inputs[2]
        if in1.is_linked and in1.links[0].from_node.type == "BSDF_TRANSPARENT" and in2.is_linked:
            return in2
        if in2.is_linked and in2.links[0].from_node.type == "BSDF_TRANSPARENT" and in1.is_linked:
            return in1
    return out.inputs["Surface"]


def _inject_top_snow_layer(mat, lo=0.28, hi=0.68, strength=0.90, noise_scale=2.6,
                           desat_frost=False, frost_tint=(0.74, 0.79, 0.86, 1.0), tag_suffix="Snow"):
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    nt = mat.node_tree
    prefix = f"{_WINT_TAG}{tag_suffix}_"
    if any(n.name.startswith(prefix) for n in nt.nodes):
        return False
    target_sock = _find_surface_splice_socket(nt)
    if target_sock is None or not target_sock.is_linked:
        return False

    if desat_frost:
        for n in list(nt.nodes):
            if n.type == "BSDF_PRINCIPLED":
                col_in = n.inputs["Base Color"]
                hsv = nt.nodes.new("ShaderNodeHueSaturation")
                hsv.name = f"{prefix}HSV_{n.name}"
                hsv.inputs["Saturation"].default_value = 0.14
                hsv.inputs["Value"].default_value = 1.24
                if col_in.is_linked:
                    src = col_in.links[0].from_socket
                    nt.links.new(src, hsv.inputs["Color"])
                else:
                    hsv.inputs["Color"].default_value = tuple(col_in.default_value)
                _, _, a_f, b_f, c_f = _mix_rgba(nt, "MIX", 0.56, f"{prefix}Tint_{n.name}")
                nt.links.new(hsv.outputs["Color"], a_f)
                b_f.default_value = frost_tint
                nt.links.new(c_f, col_in)
            elif n.type == "BSDF_TRANSLUCENT":
                col_in = n.inputs["Color"]
                hsv = nt.nodes.new("ShaderNodeHueSaturation")
                hsv.name = f"{prefix}THSV_{n.name}"
                hsv.inputs["Saturation"].default_value = 0.12
                hsv.inputs["Value"].default_value = 1.26
                if col_in.is_linked:
                    src = col_in.links[0].from_socket
                    nt.links.new(src, hsv.inputs["Color"])
                else:
                    hsv.inputs["Color"].default_value = tuple(col_in.default_value)
                nt.links.new(hsv.outputs["Color"], col_in)

    orig_shader = target_sock.links[0].from_socket
    geo, snow_bsdf = _make_snow_bsdf_in_tree(nt, prefix)

    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.name = f"{prefix}SepN"
    nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])

    nz_noise = nt.nodes.new("ShaderNodeTexNoise")
    nz_noise.name = f"{prefix}MaskN"
    nz_noise.inputs["Scale"].default_value = noise_scale
    nz_noise.inputs["Detail"].default_value = 5.0
    nz_noise.inputs["Roughness"].default_value = 0.62
    nt.links.new(geo.outputs["Position"], nz_noise.inputs["Vector"])

    mod_n = nt.nodes.new("ShaderNodeMath")
    mod_n.name = f"{prefix}MaskAdd"
    mod_n.operation = "MULTIPLY_ADD"
    mod_n.inputs[1].default_value = 0.42
    mod_n.inputs[2].default_value = -0.21
    nt.links.new(nz_noise.outputs["Fac"], mod_n.inputs[0])

    sum_n = nt.nodes.new("ShaderNodeMath")
    sum_n.name = f"{prefix}MaskSum"
    sum_n.operation = "ADD"
    nt.links.new(sep.outputs["Z"], sum_n.inputs[0])
    nt.links.new(mod_n.outputs["Value"], sum_n.inputs[1])

    mask_mr = nt.nodes.new("ShaderNodeMapRange")
    mask_mr.name = f"{prefix}MaskMR"
    mask_mr.clamp = True
    mask_mr.inputs["From Min"].default_value = lo
    mask_mr.inputs["From Max"].default_value = hi
    mask_mr.inputs["To Min"].default_value = 0.0
    mask_mr.inputs["To Max"].default_value = strength
    nt.links.new(sum_n.outputs["Value"], mask_mr.inputs["Value"])

    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.name = f"{prefix}Mix"
    nt.links.new(mask_mr.outputs["Result"], mix.inputs["Fac"])
    nt.links.new(orig_shader, mix.inputs[1])
    nt.links.new(snow_bsdf.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], target_sock)
    return True


def _apply_damp_winter_paving(mat, darken=0.82, rough_lo=0.28, rough_hi=0.46, frost_max=0.20):
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return
    nt = mat.node_tree
    prefix = f"{_WINT_TAG}Damp_"
    if any(n.name.startswith(prefix) for n in nt.nodes):
        return
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is not None:
        col_in = bsdf.inputs["Base Color"]
        _, _, a_c, b_c, c_c = _mix_rgba(nt, "MULTIPLY", 1.0, f"{prefix}Dark")
        b_c.default_value = (darken, darken * 1.01, darken * 1.06, 1.0)
        if col_in.is_linked:
            nt.links.new(col_in.links[0].from_socket, a_c)
        else:
            a_c.default_value = tuple(col_in.default_value)
        nt.links.new(c_c, col_in)

        r_in = bsdf.inputs["Roughness"]
        r_mr = nt.nodes.new("ShaderNodeMapRange")
        r_mr.name = f"{prefix}Rough"
        r_mr.clamp = True
        r_mr.inputs["From Min"].default_value = 0.0
        r_mr.inputs["From Max"].default_value = 1.0
        r_mr.inputs["To Min"].default_value = rough_lo
        r_mr.inputs["To Max"].default_value = rough_hi
        if r_in.is_linked:
            nt.links.new(r_in.links[0].from_socket, r_mr.inputs["Value"])
        else:
            r_mr.inputs["Value"].default_value = r_in.default_value
        nt.links.new(r_mr.outputs["Result"], r_in)

        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.24
            bsdf.inputs["Coat Roughness"].default_value = 0.22
    _inject_top_snow_layer(mat, lo=0.92, hi=1.18, strength=frost_max, noise_scale=0.38, tag_suffix="Frost")


def _apply_winter_water_tint(mat):
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None or any(n.name.startswith(f"{_WINT_TAG}Wat") for n in nt.nodes):
        return
    bsdf.inputs["Base Color"].default_value = (0.015, 0.036, 0.072, 1.0)
    tag = nt.nodes.new("ShaderNodeValue")
    tag.name = f"{_WINT_TAG}Wat"
    tag.outputs[0].default_value = 1.0


def _apply_winter_warm_windows(mat, lit_prob=0.55, emit_str=2.2):
    """Spatial 3D-grid hash turns ~55% of dark_interior classroom bays into cozy 3000K study light."""
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return
    nt = mat.node_tree
    prefix = f"{_WINT_TAG}WarmWin_"
    if any(n.name.startswith(prefix) for n in nt.nodes):
        return
    out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.inputs["Surface"].is_linked), None)
    if out is None:
        return
    orig_sock = out.inputs["Surface"].links[0].from_socket

    geo = nt.nodes.new("ShaderNodeNewGeometry")
    geo.name = f"{prefix}Geo"
    snap = nt.nodes.new("ShaderNodeVectorMath")
    snap.name = f"{prefix}Snap"
    snap.operation = "SNAP"
    snap.inputs[1].default_value = (3.8, 3.8, 3.4)
    nt.links.new(geo.outputs["Position"], snap.inputs[0])

    wn = nt.nodes.new("ShaderNodeTexWhiteNoise")
    wn.name = f"{prefix}WN"
    wn.noise_dimensions = "3D"
    nt.links.new(snap.outputs["Vector"], wn.inputs["Vector"])

    lt = nt.nodes.new("ShaderNodeMath")
    lt.name = f"{prefix}LT"
    lt.operation = "LESS_THAN"
    lt.inputs[1].default_value = lit_prob
    nt.links.new(wn.outputs["Value"], lt.inputs[0])

    glow = nt.nodes.new("ShaderNodeBsdfPrincipled")
    glow.name = f"{prefix}BSDF"
    glow.inputs["Base Color"].default_value = (1.0, 0.725, 0.408, 1.0)
    glow.inputs["Emission Color"].default_value = (1.0, 0.667, 0.298, 1.0)
    glow.inputs["Emission Strength"].default_value = emit_str
    glow.inputs["Roughness"].default_value = 0.14
    glow.inputs["Specular IOR Level"].default_value = 0.55

    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.name = f"{prefix}Mix"
    nt.links.new(lt.outputs["Value"], mix.inputs["Fac"])
    nt.links.new(orig_sock, mix.inputs[1])
    nt.links.new(glow.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])


def _apply_winter_material_transforms():
    # Evergreen foliage & hedges: lush white snow resting on top, deep green undersides
    for name in ("spray_camphor", "leaf_camphor", "leaf_shrub", "hedge_olive", "hedge_purple", "grass_tuft_alpha"):
        _inject_top_snow_layer(bpy.data.materials.get(name), lo=0.14, hi=0.58, strength=0.92, noise_scale=2.8)
    # Deciduous & weeping willow foliage: frosted silvery-white winter branches (kills spring sakura pink!)
    for name in ("spray_ginkgo", "leaf_ginkgo", "spray_sakura", "leaf_sakura", "spray_magnolia", "spray_willow", "leaf_willow"):
        _inject_top_snow_layer(
            bpy.data.materials.get(name), lo=-0.05, hi=0.45, strength=0.94, noise_scale=3.4,
            desat_frost=True, frost_tint=(0.76, 0.81, 0.88, 1.0),
        )
    # Bark subtle upper-branch frost
    for name in ("bark_dark", "bark_camphor"):
        _inject_top_snow_layer(bpy.data.materials.get(name), lo=0.48, hi=0.86, strength=0.48, noise_scale=2.4)
    # Shoveled plazas & cleared roads: damp wet stone (-46% albedo so cleared granite contrasts sharply against white snowbanks!)
    for name in ("paver_plaza", "paver_light", "paver_dark", "asphalt_worn", "concrete_sidewalk"):
        _apply_damp_winter_paving(bpy.data.materials.get(name), darken=0.54, rough_lo=0.22, rough_hi=0.42, frost_max=0.16)
    # Dust underlying campus lawn/turf mats heavily so zero bright-green strips peek around 3D snow blankets!
    for name in ("lawn_grass", "grass_campus", "grass_park", "lawn_green", "soccer_turf"):
        _inject_top_snow_layer(bpy.data.materials.get(name), lo=-0.20, hi=0.25, strength=0.92, noise_scale=2.2)
    # Colder slate-blue lake/river water
    for name in ("water_lake", "water_river", "water_han"):
        _apply_winter_water_tint(bpy.data.materials.get(name))
    # Cozy 3000K amber classroom window glow on ~58% of dark_interior bays (strong enough to radiate warmly at -3.82 exposure!)
    _apply_winter_warm_windows(bpy.data.materials.get("dark_interior"), lit_prob=0.58, emit_str=8.5)


# ---------------------------------------------------------------------------
# A. Sculpted Lawn Snow Blankets & Shoveled 至善广场 Snowbanks
# ---------------------------------------------------------------------------
def _build_lawn_snow_and_banks(osm_data, mats, col):
    bm_lawn = bmesh.new()
    areas = osm_data.get("areas", {})

    # Precompute exclusion masks so huge base lawn polygons never bury roads, plazas, water, courts or lobbies
    bldg_excl = []
    for key in ("campusBuildings", "shuiyunshu3Buildings", "shuiyunshu3Retail"):
        for b in osm_data.get(key, []):
            pts = poly_osm_to_bl(b.get("points", []))
            if len(pts) >= 3:
                bldg_excl.append(_poly_to_segs(pts, pad=0.35))
    water_excl = []
    for w in osm_data.get("water", []):
        if w.get("id") == 958992294:
            continue
        pts = poly_osm_to_bl(w.get("points", []))
        if len(pts) >= 3:
            water_excl.append(_poly_to_segs(pts, pad=0.55))
    track_excl = []
    soccer_polys = []
    for rel in osm_data.get("campusRelations", []):
        if rel.get("id") in (15030685, 15034905) and rel.get("outers"):
            pts = poly_osm_to_bl(rel["outers"][0])
            if len(pts) >= 3:
                track_excl.append(_poly_to_segs(pts, pad=0.35))
    for p in osm_data.get("pitches", []):
        pts = poly_osm_to_bl(p.get("points", []))
        if len(pts) >= 3:
            if p.get("sport") == "soccer":
                soccer_polys.append(pts)
            else:
                track_excl.append(_poly_to_segs(pts, pad=0.35))

    road_entries = []
    for r in osm_data.get("campusRoads", []):
        if r.get("id") in (823115614, 823115618, 823115619):
            continue
        pts = poly_osm_to_bl(r.get("points", []))
        ent = _make_road_segs(pts, 4.1)
        if ent:
            road_entries.append(ent)
    for r in osm_data.get("roads", []):
        pts = poly_osm_to_bl(r.get("points", []))
        ent = _make_road_segs(pts, 6.2)
        if ent:
            road_entries.append(ent)

    sys_forecourt = [(-347.0, -136.5), (-279.0, -132.5), (-281.5, -100.0), (-347.0, -102.5)]
    sys_fc_bb = _poly_bbox(sys_forecourt)

    def _in_plaza_or_parking(x, y):
        if -53.0 <= x <= -17.0 and -193.0 <= y <= -163.0:
            return True
        if _point_in_poly(x, y, sys_forecourt, sys_fc_bb):
            return True
        # 至善广场 circular ring + entrance throat + promenade + South Gate forecourt
        if (x - PLAZA_OX) ** 2 + (y - PLAZA_OY) ** 2 <= 26.2 ** 2:
            return True
        px, py = _w2l(PLAZA_OX, PLAZA_OY, PLAZA_ANG, x, y)
        if -34.0 <= px <= 34.0 and 20.0 <= py <= 116.5:
            return True
        if -12.5 <= px <= 12.5 and -46.0 <= py <= -20.0:
            return True
        gx, gy = _w2l(GATE_OX, GATE_OY, GATE_ANG, x, y)
        if -53.5 <= gx <= 53.5 and -20.0 <= gy <= 21.0:
            return True
        # Gym T1 / Rotunda / Viewing terrace rough clearings
        if -233.0 <= x <= -133.0 and -50.5 <= y <= 20.0:
            return True
        if (x - 78.0) ** 2 + (y + 108.5) ** 2 <= 12.0 ** 2:
            return True
        if 14.5 <= x <= 31.5 and 48.0 <= y <= 56.5:
            return True
        return False

    def _excluded(x, y):
        if _in_plaza_or_parking(x, y):
            return True
        if (x - XUEHAI_ISL_X) ** 2 + (y - XUEHAI_ISL_Y) ** 2 <= (XUEHAI_ISL_ROUT + 0.4) ** 2:
            return True
        for pts, bb in bldg_excl:
            if _point_in_poly(x, y, pts, bb):
                return True
        for pts, bb in water_excl:
            if _point_in_poly(x, y, pts, bb):
                return True
        for pts, bb in track_excl:
            if _point_in_poly(x, y, pts, bb):
                return True
        if _near_road_list(x, y, road_entries):
            return True
        return False

    # Main campus & Shuiyunshu lawns (organic 0.115m ±0.036m blankets cleanly excluding cleared zones)
    if "campus" in areas:
        c_pts = poly_osm_to_bl(areas["campus"]["points"])
        _add_grid_snow_poly(bm_lawn, c_pts, 0.02, thick=0.115, step=4.0, drift_amp=0.038, mat_idx=0, seed=1.3, exclude_fn=_excluded)
    if "shuiyunshu3" in areas:
        s_pts = poly_osm_to_bl(areas["shuiyunshu3"]["points"])
        _add_grid_snow_poly(bm_lawn, s_pts, 0.03, thick=0.115, step=3.8, drift_amp=0.036, mat_idx=0, seed=2.9, exclude_fn=_excluded)

    # Curbed 至善广场 promenade lawn beds, flagpole flanking beds & South Gate forecourt beds
    for side in (-1.0, 1.0):
        for idx, ly in enumerate((34.5, 57.5, 80.5)):
            wx, wy = _l2w(PLAZA_OX, PLAZA_OY, PLAZA_ANG, side * 28.0, ly)
            _add_pillowed_box_snow(bm_lawn, wx, wy, PLAZA_ANG, 8.4, 18.2, 0.17, height=0.125, nx=5, ny=9, drift_amp=0.026, seed=10 + idx + side)
        wx_f, wy_f = _l2w(PLAZA_OX, PLAZA_OY, PLAZA_ANG, side * 15.2, 112.5)
        _add_pillowed_box_snow(bm_lawn, wx_f, wy_f, PLAZA_ANG, 5.7, 4.1, 0.19, height=0.12, nx=4, ny=4, drift_amp=0.022, seed=20 + side)
        wx_g, wy_g = _l2w(GATE_OX, GATE_OY, GATE_ANG, side * 44.0, -4.0)
        _add_pillowed_box_snow(bm_lawn, wx_g, wy_g, GATE_ANG, 4.1, 15.3, 0.17, height=0.125, nx=3, ny=8, drift_amp=0.024, seed=30 + side)

    # South Gate Open Book turf dome (leaving marble sculpture itself clean in the middle)
    _add_disk_snow(bm_lawn, 31.74, -179.70, 4.75, 0.36, height=0.12, rings=4, segs=32, drift_amp=0.022, seed=41.0)
    # 学海 circular planted tree island snow cap
    _add_disk_snow(bm_lawn, XUEHAI_ISL_X, XUEHAI_ISL_Y, XUEHAI_ISL_RIN, 0.46, height=0.135, rings=4, segs=36, drift_amp=0.028, seed=52.0)
    # Athletic track soccer infields (z=0.12m grass -> thick pristine snow blanket)
    for si, spts in enumerate(soccer_polys):
        _add_grid_snow_poly(bm_lawn, _safe_inset_poly(spts, 0.35), 0.12, thick=0.125, step=4.0, drift_amp=0.036, mat_idx=0, seed=60 + si * 7)

    finish_bmesh_object(bm_lawn, "Winter_Lawn_Snow", [mats["snow_fresh"]], col, recalc_normals=False)

    # Sculpted shoveled snowbanks along 至善广场 central avenue (|lx| < 9.5m stays clear & damp-dark!)
    bm_bank = bmesh.new()
    for side in (-1.0, 1.0):
        # Continuous undulating shoveled banks flanking the cleared central granite walkway (lx = ±10.4m)
        bank_pts = [_l2w(PLAZA_OX, PLAZA_OY, PLAZA_ANG, side * 10.45, ly) for ly in (25.2, 40.0, 56.0, 72.0, 88.0, 97.6)]
        _add_snowbank_ribbon(bm_bank, bank_pts, 0.085, width=1.80, h_lo=0.22, h_hi=0.36, step=1.4, mat_crest=0, mat_slush=1, seed=3.0 + side * 4.1)
        # 8 Zhishan Culture Pillar base snowbank collars hugging plinth (1.96m × 1.96m)
        for p_i, ly in enumerate((29.0, 50.0, 71.0, 92.0)):
            pcx, pcy = _l2w(PLAZA_OX, PLAZA_OY, PLAZA_ANG, side * 21.2, ly)
            ring_pts = [(pcx + math.cos(2.0 * math.pi * k / 16) * 1.48, pcy + math.sin(2.0 * math.pi * k / 16) * 1.48) for k in range(16)]
            _add_snowbank_ribbon(bm_bank, ring_pts, 0.085, width=0.95, h_lo=0.18, h_hi=0.28, step=0.65, closed=True, mat_crest=0, mat_slush=1, seed=20 + p_i + side * 3)

    # Circular 1954 School Crest Island (校徽岛) outer border snowbank ring (r=13.55m outside StepDetails r=12.90m)
    crest_pts = [(PLAZA_OX + math.cos(2.0 * math.pi * k / 48) * 13.55, PLAZA_OY + math.sin(2.0 * math.pi * k / 48) * 13.55) for k in range(48)]
    _add_snowbank_ribbon(bm_bank, crest_pts, 0.085, width=1.35, h_lo=0.22, h_hi=0.34, step=1.5, closed=True, mat_crest=0, mat_slush=1, seed=77.0)

    finish_bmesh_object(bm_bank, "Winter_Shoveled_Snowbanks", [mats["snow_fresh"], mats["snow_packed_slush"]], col, recalc_normals=False)


# ---------------------------------------------------------------------------
# B. Hero 3D Snow Caps (Roofs, 劝学长廊, 学海 Coping, Benches, Pillars, Cars)
# ---------------------------------------------------------------------------
def _query_obj_roof_z(obj, fallback_z=None):
    """Queries the dominant upward-facing roof deck Z directly from a built mesh object."""
    if obj is None or obj.type != "MESH" or not obj.data:
        return fallback_z
    me = obj.data
    mw = obj.matrix_world
    mn = mw.to_3x3()
    buckets = {}
    for p in me.polygons:
        if p.area < 2.0:
            continue
        if (mn @ p.normal).normalized().z > 0.94:
            mat_name = me.materials[p.material_index].name if p.material_index < len(me.materials) and me.materials[p.material_index] else ""
            if mat_name in ("roof_blue_waterproof", "dark_roof"):
                z = round((mw @ p.center).z, 2)
                buckets[z] = buckets.get(z, 0.0) + p.area
    if buckets:
        return max(buckets.items(), key=lambda kv: kv[1])[0]
    bb = [mw @ Vector(c) for c in obj.bound_box]
    return round(max(v.z for v in bb) - 1.25, 2)


def _add_mesh_roof_faces_snow(bm, obj, thick=0.115, min_area=12.0, mat_idx=0, seed=0.0):
    """Directly generates inset puffed snow caps matching upward roof deck faces of complex hero meshes."""
    if obj is None or obj.type != "MESH" or not obj.data:
        return
    me = obj.data
    mw = obj.matrix_world
    mn = mw.to_3x3()
    for pi, p in enumerate(me.polygons):
        if p.area < min_area or (mn @ p.normal).normalized().z <= 0.94:
            continue
        mat_name = me.materials[p.material_index].name if p.material_index < len(me.materials) and me.materials[p.material_index] else ""
        if mat_name not in ("roof_blue_waterproof", "dark_roof"):
            continue
        wverts = [mw @ me.vertices[vi].co for vi in p.vertices]
        pts = [(v.x, v.y) for v in wverts]
        z_top = sum(v.z for v in wverts) / len(wverts)
        if len(pts) >= 3:
            _add_grid_snow_poly(bm, _safe_inset_poly(pts, 0.22), z_top - 0.01, thick=thick, step=4.0, drift_amp=0.028, mat_idx=mat_idx, seed=seed + pi * 0.37)


def _build_hero_snow_caps(osm_data, mats, col):
    bm = bmesh.new()
    obj_by_id = {}
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name.startswith("Campus_"):
            parts = o.name.split("_")
            if len(parts) >= 2 and parts[1].isdigit():
                obj_by_id[parts[1]] = o

    # 1. All OSM campusBuildings roofs (exact Z from built mesh polygons, inset cleanly inside parapets!)
    for idx, b in enumerate(osm_data.get("campusBuildings", [])):
        bid = str(b.get("id", ""))
        pts = poly_osm_to_bl(b.get("points", []))
        if len(pts) < 3:
            continue
        # Skip buildings that get dedicated hero geometry caps below
        b_obj = obj_by_id.get(bid)
        if b_obj is None:
            continue
        roof_z = _query_obj_roof_z(b_obj)
        if roof_z is None or roof_z < 2.2:
            continue
        inset_d = 0.56 if b.get("area", 100.0) > 40.0 else 0.16
        _add_grid_snow_poly(bm, _safe_inset_poly(pts, inset_d), roof_z - 0.01, thick=0.12, step=4.2, drift_amp=0.028, mat_idx=0, seed=100 + idx)

    # 2. Multi-wing hero campus roofs (Gym, BoysAdvDorm 0/1, Zhishan Circular Rotunda)
    for idx, hname in enumerate(("Campus_Gym_T1_Roofs", "Campus_BoysAdvDorm_0", "Campus_BoysAdvDorm_1", "Zhishan_Circular_Rotunda")):
        _add_mesh_roof_faces_snow(bm, bpy.data.objects.get(hname), thick=0.12, min_area=18.0, mat_idx=0, seed=200 + idx * 9)

    # 3. South Gate recessed roof deck + parapet coping pillows
    _add_pillowed_box_snow(bm, SG_CX, SG_CY, GATE_ANG, 57.6, 7.6, 11.08, height=0.13, nx=12, ny=3, drift_amp=0.026, seed=301)
    for fy_p in (-4.42, 4.42):
        wx, wy = _l2w(SG_CX, SG_CY, GATE_ANG, 0.0, fy_p)
        _add_pillowed_box_snow(bm, wx, wy, GATE_ANG, 59.6, 0.66, 11.94, height=0.075, nx=12, ny=2, drift_amp=0.014, seed=302 + fy_p)

    # 4. Shuiyunshu3 Main East Gate canopy, brick side piers & stub wall copings
    _add_pillowed_box_snow(bm, SYS_GX, SYS_GY, SYS_GROT, 6.35, 18.35, 6.43, height=0.115, nx=4, ny=8, drift_amp=0.022, seed=320)
    for sgn in (-1.0, 1.0):
        px, py = _l2w(SYS_GX, SYS_GY, SYS_GROT, 0.0, sgn * 8.2)
        _add_pillowed_box_snow(bm, px, py, SYS_GROT, 2.55, 1.75, 5.41, height=0.095, nx=3, ny=3, drift_amp=0.016, seed=325 + sgn)
        sx, sy = _l2w(SYS_GX, SYS_GY, SYS_GROT, 0.0, sgn * 10.6)
        _add_pillowed_box_snow(bm, sx, sy, SYS_GROT, 0.62, 3.30, 2.91, height=0.085, nx=2, ny=4, drift_amp=0.014, seed=330 + sgn)

    # 5. 劝学长廊 Pitched Glass Roof: sculpted 0.09m snow pillows on ~75% of sloped glass panes
    roads = {r["id"]: r for r in osm_data.get("campusRoads", [])}
    rng = random.Random(2026)
    if 823115618 in roads:
        q_pts = poly_osm_to_bl(roads[823115618]["points"])
        q_samps = _resample_polyline(q_pts, 1.8)
        for k in range(len(q_samps) - 1):
            x1, y1, u1x, u1y = q_samps[k]
            x2, y2, u2x, u2y = q_samps[k + 1]
            n1x, n1y = -u1y, u1x
            n2x, n2y = -u2y, u2x
            # Subtle ridge beam dusting
            if rng.random() < 0.85:
                _add_pillowed_box_snow(bm, (x1 + x2) * 0.5, (y1 + y2) * 0.5, math.atan2(y2 - y1, x2 - x1), math.hypot(x2 - x1, y2 - y1) * 0.96, 0.22, 5.14, height=0.065, nx=2, ny=2, drift_amp=0.01, seed=k)
            for sgn in (-1.0, 1.0):
                if rng.random() > 0.75:
                    continue  # ~25% partially melted dark glass pane for realism
                # Sloped quad pillow hovering cleanly on exterior of glass pane (z=3.80 eave -> z=5.08 ridge)
                grid = []
                for j in range(4):
                    tv = j / 3.0
                    sv = math.sin(tv * math.pi) ** 0.55
                    row = []
                    for i in range(4):
                        tu = i / 3.0
                        su = math.sin(tu * math.pi) ** 0.55
                        bx = (1.0 - tu) * x1 + tu * x2
                        by = (1.0 - tu) * y1 + tu * y2
                        nx_i = (1.0 - tu) * n1x + tu * n2x
                        ny_i = (1.0 - tu) * n1y + tu * n2y
                        off = 2.40 * sgn * (1.0 - tv * 0.94)
                        px = bx + nx_i * off
                        py = by + ny_i * off
                        pz = 3.83 + (5.07 - 3.83) * (tv * 0.94 + 0.03) + (0.092 * su * sv)
                        row.append(bm.verts.new((px, py, pz)))
                    grid.append(row)
                for j in range(3):
                    for i in range(3):
                        vs = (grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i])
                        f = bm.faces.new(vs if sgn > 0 else tuple(reversed(vs)))
                        f.material_index = 0
                        f.smooth = True

    # 6. 学海 shoreline coping, island curb & foreground viewing terrace bench railing
    xh_water = next((w for w in osm_data.get("water", []) if w.get("id") == 789820672), None)
    if xh_water:
        w_pts = ensure_ccw(poly_osm_to_bl(xh_water.get("points", [])))
        coping_pts = []
        n = len(w_pts)
        for i in range(n):
            x1, y1 = w_pts[i]
            x2, y2 = w_pts[(i + 1) % n]
            dx, dy = x2 - x1, y2 - y1
            elen = math.hypot(dx, dy)
            if elen < 0.2:
                continue
            nx_o, ny_o = dy / elen, -dx / elen
            coping_pts.append(((x1 + x2) * 0.5 + nx_o * 0.34, (y1 + y2) * 0.5 + ny_o * 0.34))
        if len(coping_pts) >= 3:
            _add_snowbank_ribbon(bm, coping_pts, 0.415, width=0.42, h_lo=0.06, h_hi=0.105, step=1.8, closed=True, mat_crest=0, mat_slush=0, seed=401)
        isl_rim = [(XUEHAI_ISL_X + math.cos(2.0 * math.pi * k / 40) * 4.96, XUEHAI_ISL_Y + math.sin(2.0 * math.pi * k / 40) * 4.96) for k in range(40)]
        _add_snowbank_ribbon(bm, isl_rim, 0.475, width=0.44, h_lo=0.06, h_hi=0.10, step=0.9, closed=True, mat_crest=0, mat_slush=0, seed=405)
    # Foreground 学海 lakeside granite bench railing
    _add_pillowed_box_snow(bm, 22.5, 55.3, 0.14, 14.4, 0.42, 0.79, height=0.085, nx=9, ny=2, drift_amp=0.014, seed=410)
    _add_pillowed_box_snow(bm, 30.2, 52.8, 0.14, 0.42, 6.4, 0.79, height=0.085, nx=2, ny=5, drift_amp=0.014, seed=411)

    # 7. 12 Campus Benches (seat cushions & backrest top ridges)
    cos_p, sin_p = math.cos(PLAZA_ANG), math.sin(PLAZA_ANG)
    bench_coords = []
    for lx, b_ang in ((-22.85, PLAZA_ANG + math.pi * 0.5), (22.85, PLAZA_ANG - math.pi * 0.5)):
        for ly in (34.5, 57.5, 80.5, 96.0):
            bench_coords.append((PLAZA_OX + lx * cos_p - ly * sin_p, PLAZA_OY + lx * sin_p + ly * cos_p, b_ang))
    bench_coords.extend([(18.0, 50.0, 0.14 + math.pi), (27.0, 51.0, 0.14 + math.pi)])
    bench_coords.extend([(-145.0, -50.8, 0.14), (-178.0, -55.8, 0.14)])
    for bi, (bx, by, bang) in enumerate(bench_coords):
        _add_pillowed_box_snow(bm, bx, by, bang, 1.76, 0.42, 0.458, height=0.078, nx=4, ny=2, drift_amp=0.012, seed=450 + bi)
        ux, uy = math.cos(bang), math.sin(bang)
        _add_pillowed_box_snow(bm, bx - uy * 0.21, by + ux * 0.21, bang, 1.76, 0.08, 0.845, height=0.055, nx=4, ny=2, drift_amp=0.008, seed=470 + bi)

    # 8. 8 Zhishan Culture Pillar Caps (cornice ledge z=7.475m + apex cap z=7.565m)
    for side in (-1.0, 1.0):
        for p_i, ly in enumerate((29.0, 50.0, 71.0, 92.0)):
            pcx, pcy = _l2w(PLAZA_OX, PLAZA_OY, PLAZA_ANG, side * 21.2, ly)
            _add_pillowed_box_snow(bm, pcx, pcy, PLAZA_ANG, 1.34, 1.34, 7.475, height=0.075, nx=3, ny=3, drift_amp=0.012, seed=500 + p_i + side)
            _add_pillowed_box_snow(bm, pcx, pcy, PLAZA_ANG, 0.92, 0.92, 7.565, height=0.11, nx=3, ny=3, drift_amp=0.016, seed=520 + p_i + side)

    # 9. 11 Parked Car Roofs & Hoods (matching exact build_campus_grounds.py coordinates & SUV/sedan profile)
    car_specs = [
        (-49.2, -169.35, 0.080,  math.pi * 0.5, False), (-46.6, -169.35, 0.080,  math.pi * 0.5, True),
        (-41.4, -169.35, 0.080, -math.pi * 0.5, False), (-36.2, -169.35, 0.080,  math.pi * 0.5, False),
        (-31.0, -169.35, 0.080,  math.pi * 0.5, True),  (-49.2, -186.65, 0.080, -math.pi * 0.5, False),
        (-44.0, -186.65, 0.080, -math.pi * 0.5, False), (-38.8, -186.65, 0.080,  math.pi * 0.5, True),
        (-33.6, -186.65, 0.080, -math.pi * 0.5, False), (72.84, -128.94, 0.060, -0.145, False),
        (82.09, -129.68, 0.060, -0.015, True),
    ]
    for ci, (cx, cy, zg, yaw, is_suv) in enumerate(car_specs):
        if is_suv:
            rx, ry = _l2w(cx, cy, yaw, -0.72, 0.0)
            hx, hy = _l2w(cx, cy, yaw, 1.54, 0.0)
            _add_pillowed_box_snow(bm, rx, ry, yaw, 1.92, 1.48, zg + 1.66, height=0.105, nx=4, ny=3, drift_amp=0.012, seed=600 + ci)
            _add_pillowed_box_snow(bm, hx, hy, yaw, 0.96, 1.62, zg + 0.95, height=0.085, nx=3, ny=3, drift_amp=0.01, seed=620 + ci)
        else:
            rx, ry = _l2w(cx, cy, yaw, -0.22, 0.0)
            hx, hy = _l2w(cx, cy, yaw, 1.48, 0.0)
            tx, ty = _l2w(cx, cy, yaw, -1.86, 0.0)
            _add_pillowed_box_snow(bm, rx, ry, yaw, 1.02, 1.42, zg + 1.44, height=0.095, nx=3, ny=3, drift_amp=0.012, seed=600 + ci)
            _add_pillowed_box_snow(bm, hx, hy, yaw, 0.94, 1.58, zg + 0.83, height=0.08, nx=3, ny=3, drift_amp=0.01, seed=620 + ci)
            _add_pillowed_box_snow(bm, tx, ty, yaw, 0.44, 1.48, zg + 0.87, height=0.075, nx=2, ny=3, drift_amp=0.008, seed=640 + ci)

    finish_bmesh_object(bm, "Winter_Hero_SnowCaps", [mats["snow_fresh"]], col, recalc_normals=False)


# ---------------------------------------------------------------------------
# C. Translucent Scalloped Shoreline Ice Shelf on 学海
# ---------------------------------------------------------------------------
def _build_xuehai_ice_rim(osm_data, mats, col):
    xh = next((w for w in osm_data.get("water", []) if w.get("id") == 789820672), None)
    if not xh:
        return
    pts = ensure_ccw(poly_osm_to_bl(xh.get("points", [])))
    if len(pts) < 3:
        return
    z_top = 0.232
    z_bot = 0.223
    bm = bmesh.new()

    def _add_ice_collar(samps, inward_sign, w_min, w_max, seed):
        outer_top, inner_top, inner_bot = [], [], []
        n = len(samps)
        for i, (x, y, ux, uy) in enumerate(samps):
            # Left normal (-uy, ux) points INWARD for CCW polygon; right normal outward
            nx, ny = (-uy * inward_sign, ux * inward_sign)
            wave = 0.5 + 0.5 * math.sin(i * 0.42 + seed + 0.35 * math.cos(i * 0.19 - seed))
            w = w_min + (w_max - w_min) * wave
            ox, oy = x + nx * 0.08, y + ny * 0.08
            ix, iy = x + nx * w, y + ny * w
            outer_top.append(bm.verts.new((ox, oy, z_top)))
            inner_top.append(bm.verts.new((ix, iy, z_top)))
            inner_bot.append(bm.verts.new((ix, iy, z_bot)))
        for i in range(n):
            inext = (i + 1) % n
            f = bm.faces.new((outer_top[i], outer_top[inext], inner_top[inext], inner_top[i]))
            f.material_index = 0
            f.smooth = True
            fe = bm.faces.new((inner_top[i], inner_top[inext], inner_bot[inext], inner_bot[i]))
            fe.material_index = 0

    shore_samps = _resample_polyline(pts, step=1.8, closed=True)
    _add_ice_collar(shore_samps, inward_sign=1.0, w_min=1.5, w_max=3.8, seed=1.4)

    # Scalloped ice shelf looping outward around the circular 学海 tree island
    isl_samps = []
    segs = 44
    for s in range(segs):
        a = 2.0 * math.pi * s / segs
        ca, sa = math.cos(a), math.sin(a)
        isl_samps.append((XUEHAI_ISL_X + ca * XUEHAI_ISL_ROUT, XUEHAI_ISL_Y + sa * XUEHAI_ISL_ROUT, -sa, ca))
    _add_ice_collar(isl_samps, inward_sign=-1.0, w_min=1.6, w_max=2.9, seed=3.7)

    finish_bmesh_object(bm, "Winter_Xuehai_IceRim", [mats["ice_lake_rim"]], col, recalc_normals=False)


# ---------------------------------------------------------------------------
# D. Drifting Faceted 3D Snowflakes
# ---------------------------------------------------------------------------
def _build_snowflakes(scene, mats, col, count=1400):
    rng = random.Random(202612)
    cam_locs = [o.matrix_world.translation.copy() for o in scene.objects if o.type == "CAMERA"]
    zones = (
        (500, (-12.0, 52.0), (-125.0, -5.0), (1.0, 14.0)),     # 至善广场 & 校徽岛
        (300, (-48.0, -6.0), (-48.0, 16.0), (1.2, 13.5)),      # 明德楼 courtyard
        (350, (6.0, 62.0), (46.0, 114.0), (1.0, 13.0)),        # 学海 & 劝学长廊
        (250, (-342.0, -288.0), (-138.0, -96.0), (1.0, 12.0)), # 水云墅 gatehouse
    )
    bm = bmesh.new()
    placed = 0
    for target_n, (x0, x1), (y0, y1), (z0, z1) in zones:
        attempts = 0
        got = 0
        while got < target_n and attempts < target_n * 4:
            attempts += 1
            px = rng.uniform(x0, x1)
            py = rng.uniform(y0, y1)
            pz = rng.uniform(z0, z1)
            p_vec = Vector((px, py, pz))
            if any((p_vec - c).length < 1.8 for c in cam_locs):
                continue
            rad = rng.uniform(0.015, 0.028)
            rot = Matrix.Rotation(rng.uniform(0, 6.283), 3, "Z") @ Matrix.Rotation(rng.uniform(0, 3.142), 3, "X")
            ring = [bm.verts.new(p_vec + rot @ Vector((math.cos(k * math.pi / 3.0) * rad, math.sin(k * math.pi / 3.0) * rad, 0.0))) for k in range(6)]
            bm.faces.new(ring).material_index = 0
            got += 1
            placed += 1
    finish_bmesh_object(bm, "Winter_Snowflakes", [mats["snowflake_mat"]], col, recalc_normals=False)
    return placed


# ---------------------------------------------------------------------------
# Master entry point
# ---------------------------------------------------------------------------
def apply_winter_season(scene, osm_data, mats):
    """Transforms the assembled campus + Shuiyunshu scene into Winter Snow Edition."""
    mats = _ensure_winter_materials(mats)

    old_col = bpy.data.collections.get(WINTER_COL_NAME)
    if old_col is not None:
        for obj in list(old_col.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.collections.remove(old_col)

    col = bpy.data.collections.new(WINTER_COL_NAME)
    scene.collection.children.link(col)

    _build_lawn_snow_and_banks(osm_data, mats, col)
    _build_hero_snow_caps(osm_data, mats, col)
    _build_xuehai_ice_rim(osm_data, mats, col)
    n_flakes = _build_snowflakes(scene, mats, col, count=1400)
    _apply_winter_material_transforms()

    stats = {
        "objects": len(col.objects),
        "snowflakes": n_flakes,
    }
    print(f"[WinterSnow] Applied Winter Snow Edition -> {stats}", flush=True)
    return stats
