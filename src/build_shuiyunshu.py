"""1:1 Metric Builder for 冠通·水云墅三期（桃李湾）, Main East Gate, West-Gate 陪读商业街,
and Central New-Chinese Courtyard Garden & Walk-In 桃李亭 in Blender 4.5 + Cycles."""
import math
import bmesh
from mathutils import Vector, Matrix
import bpy
import geom

TOWER_FLOORS = [14, 15, 16, 12, 13, 15, 16, 14, 11, 12, 13]
RETAIL_SIGNS = [
    "sign_shop_beef_noodle",
    "sign_shop_stationery",
    "sign_shop_bakery",
    "sign_shop_mart",
]


def _xf(ox, oy, rot_z, lx, ly):
    c, s = math.cos(rot_z), math.sin(rot_z)
    return (ox + lx * c - ly * s, oy + lx * s + ly * c)


def _add_disk_z(bm, cx, cy, cz, radius, mat_idx, segs=12):
    vs = [
        bm.verts.new((cx + radius * math.cos(2 * math.pi * i / segs),
                      cy + radius * math.sin(2 * math.pi * i / segs), cz))
        for i in range(segs)
    ]
    f = bm.faces.new(vs)
    f.material_index = mat_idx


def _build_ground_and_fence(osm_data, mats, col):
    area_pts = geom.poly_osm_to_bl(osm_data["areas"]["shuiyunshu3"]["points"])
    geom.create_ground_polygon("Shuiyunshu3_Lawn", area_pts, 0.03, mats["lawn_grass"], col)

    # Wide granite-paved entrance forecourt plaza bridging Yuliangping Ave sidewalk & courtyard
    forecourt_pts = [(-340.0, -134.0), (-288.0, -134.0), (-288.0, -102.0), (-340.0, -102.0)]
    geom.create_ground_polygon("Shuiyunshu3_Forecourt", forecourt_pts, 0.09, mats["paver_plaza"], col)

    # Perimeter stone-base + bronze iron picket fence along South, West, and North edges
    bm = bmesh.new()
    # In area_pts (len 12): idx 11=(-287.4,-251.3) -> 0..6=(-301.0,-10.0) spans South, West, North
    fence_chain = [area_pts[11]] + area_pts[0:7]
    for k in range(len(fence_chain) - 1):
        x1, y1 = fence_chain[k]
        x2, y2 = fence_chain[k + 1]
        dx, dy = x2 - x1, y2 - y1
        seg_len = math.hypot(dx, dy)
        if seg_len < 1.0:
            continue
        ang = math.atan2(dy, dx)
        ux, uy = dx / seg_len, dy / seg_len
        mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5
        geom.add_box(bm, mx, my, 0.28, seg_len, 0.34, 0.56, mat_idx=0, rot_z=ang)
        geom.add_box(bm, mx, my, 0.72, seg_len, 0.06, 0.06, mat_idx=1, rot_z=ang)
        geom.add_box(bm, mx, my, 1.92, seg_len, 0.06, 0.06, mat_idx=1, rot_z=ang)

        n_spans = max(1, int(seg_len / 5.8))
        span = seg_len / n_spans
        for s_i in range(n_spans + 1):
            px, py = x1 + ux * (s_i * span), y1 + uy * (s_i * span)
            geom.add_box(bm, px, py, 1.08, 0.46, 0.46, 2.16, mat_idx=0, rot_z=ang)
            geom.add_box(bm, px, py, 2.20, 0.54, 0.54, 0.09, mat_idx=1, rot_z=ang)
            if s_i < n_spans:
                n_pick = max(2, int((span - 0.5) / 0.32))
                for p_i in range(1, n_pick):
                    d = s_i * span + 0.25 + p_i * ((span - 0.5) / n_pick)
                    geom.add_box(bm, x1 + ux * d, y1 + uy * d, 1.32, 0.035, 0.035, 1.28, mat_idx=1, rot_z=ang)

    geom.finish_bmesh_object(bm, "Shuiyunshu3_PerimeterFence", [mats["granite_warm"], mats["bronze_metal"]], col)


def _build_main_east_gate(mats, col):
    """Photo-exact 冠通·水云墅三期（桃李湾）东主大门 at (-328.0, -118.0), rot_z = -0.16."""
    gx, gy, grot = -328.0, -118.0, -0.16
    bm = bmesh.new()
    # 0=bronze, 1=granite_warm, 2=stone_tan, 3=red_brick, 4=gold, 5=glass, 6=dark_int, 7=lamp_warm, 8=wood, 9=paver_dark
    gate_mats = [
        mats["bronze_metal"], mats["granite_warm"], mats["stone_base_tan"],
        mats["red_brick"], mats["gold_metal"], mats["arch_glass"],
        mats["dark_interior"], mats["lamp_warm"], mats["lawn_grass"], mats["paver_dark"],
        mats["warm_interior_lit"],
    ]

    def box(lx, ly, cz, sx, sy, sz, mi, rz_off=0.0):
        wx, wy = _xf(gx, gy, grot, lx, ly)
        geom.add_box(bm, wx, wy, cz, sx, sy, sz, mat_idx=mi, rot_z=grot + rz_off)

    # Wide cantilevered flat dark-bronze metal canopy (18.5m along Y x 6.4m along X, z=5.4..6.35)
    box(0.0, 0.0, 5.88, 6.4, 18.5, 0.94, 0)
    box(0.0, 0.0, 6.38, 6.65, 18.75, 0.10, 0)
    box(0.0, 0.0, 5.46, 6.50, 18.60, 0.07, 4)

    # 8 recessed warm glowing circular LED ceiling downlights in soffit (z = 5.38m)
    for lx in (-1.4, 1.4):
        for ly in (-6.2, -2.1, 2.1, 6.2):
            wx, wy = _xf(gx, gy, grot, lx, ly)
            _add_disk_z(bm, wx, wy, 5.38, 0.24, 7, segs=12)

    # Central warm-beige stone guardhouse pier (3.2m x 3.8m x 5.4m)
    box(-0.4, 0.0, 0.30, 3.35, 3.95, 0.60, 2)
    box(-0.4, 0.0, 3.00, 3.20, 3.80, 4.80, 1)
    # Guardhouse dark-framed recessed windows (N/S) + recessed east/west door below plaque
    for sgn in (-1.0, 1.0):
        box(-0.3, sgn * 1.91, 2.15, 1.85, 0.08, 1.65, 0)
        box(-0.3, sgn * 1.86, 2.15, 1.72, 0.04, 1.52, 5)
        box(-0.3, sgn * 1.78, 2.15, 1.68, 0.04, 1.48, 6)
    for x_face in (1.20, -2.00):
        box(x_face, 0.0, 1.55, 0.12, 1.95, 2.25, 0)
        box(x_face + (0.04 if x_face > 0 else -0.04), 0.0, 1.55, 0.06, 0.07, 2.15, 0)
        box(x_face + (0.04 if x_face > 0 else -0.04), 0.0, 1.85, 0.06, 1.85, 0.06, 0)
        box(x_face - (0.04 if x_face > 0 else -0.04), 0.0, 1.55, 0.04, 1.75, 2.10, 5)
        box(x_face - (0.12 if x_face > 0 else -0.12), 0.0, 1.55, 0.04, 1.65, 2.00, 10)
    # Bronze mounting frame on east face of guardhouse for gate plaque + low decorative stone planter
    box(1.22, 0.0, 3.85, 0.08, 3.05, 0.72, 0)
    box(1.75, 0.0, 0.24, 0.72, 2.65, 0.48, 2)
    box(1.75, 0.0, 0.50, 0.56, 2.45, 0.10, 8)

    # Flanking red-brick / terracotta side piers & outer wing walls (matching step_82_shot_3.png)
    for sgn in (-1.0, 1.0):
        box(0.0, sgn * 8.2, 0.30, 2.75, 1.95, 0.60, 2)
        box(0.0, sgn * 8.2, 3.00, 2.60, 1.80, 4.80, 3)
        box(0.0, sgn * 8.2, 5.32, 2.72, 1.92, 0.18, 0)
        # Wing wall & granite planter
        box(0.0, sgn * 10.6, 1.35, 0.65, 3.4, 2.70, 3)
        box(0.0, sgn * 10.6, 2.75, 0.76, 3.5, 0.14, 1)
        box(2.35, sgn * 9.8, 0.32, 1.35, 2.8, 0.64, 1)
        box(2.35, sgn * 9.8, 0.65, 1.15, 2.55, 0.08, 8)

        # Open dark-iron pedestrian swing gates (swung inward into courtyard)
        hinge_y = sgn * 7.15
        swing_ang = -sgn * 1.15
        gate_w = 2.6
        gc_lx = -math.sin(abs(swing_ang)) * (gate_w * 0.5)
        gc_ly = hinge_y - sgn * math.cos(swing_ang) * (gate_w * 0.5)
        box(gc_lx, gc_ly, 1.15, 0.06, gate_w, 0.06, 0, rz_off=swing_ang)
        box(gc_lx, gc_ly, 2.05, 0.06, gate_w, 0.06, 0, rz_off=swing_ang)
        for p_i in range(9):
            t = (p_i / 8.0 - 0.5) * (gate_w - 0.18)
            px_l = gc_lx - math.sin(swing_ang) * t
            py_l = gc_ly + math.cos(swing_ang) * t
            box(px_l, py_l, 1.15, 0.035, 0.035, 1.88, 0, rz_off=swing_ang)

    # Granite welcome mirror water basin just inside the gate at (-346, -120)
    wx, wy = -346.0, -120.0
    geom.add_box(bm, wx, wy, 0.16, 9.0, 4.6, 0.16, mat_idx=9, rot_z=grot)
    for dy_w in (-2.1, 2.1):
        cx, cy = _xf(wx, wy, grot, 0.0, dy_w)
        geom.add_box(bm, cx, cy, 0.28, 9.0, 0.42, 0.36, mat_idx=9, rot_z=grot)
    for dx_w in (-4.3, 4.3):
        cx, cy = _xf(wx, wy, grot, dx_w, 0.0)
        geom.add_box(bm, cx, cy, 0.28, 0.42, 4.6, 0.36, mat_idx=9, rot_z=grot)
    geom.add_box(bm, wx, wy, 0.38, 1.4, 1.4, 0.48, mat_idx=0, rot_z=grot)

    geom.finish_bmesh_object(bm, "Shuiyunshu3_MainGate", gate_mats, col)
    geom.create_ground_polygon(
        "Shuiyunshu3_WelcomePoolWater",
        [_xf(wx, wy, grot, -4.05, -1.85), _xf(wx, wy, grot, 4.05, -1.85),
         _xf(wx, wy, grot, 4.05, 1.85), _xf(wx, wy, grot, -4.05, 1.85)],
        0.34, mats["water_lake"], col,
    )

    # Gate plaque ("水云墅") on guardhouse east face (z=3.85m, below canopy soffit)
    px, py = _xf(gx, gy, grot, 1.27, 0.0)
    geom.create_image_quad(
        "Shuiyunshu3_GatePlaque", px, py, 3.85, 2.85, 0.58,
        grot + math.pi * 0.5, mats["sign_shuiyunshu_gate_plaque"], col,
    )
    # 3D raised gold inscription "冠通·水云墅 · 桃李湾" on upper canopy fascia (z=5.88m)
    tx, ty = _xf(gx, gy, grot, 3.24, 0.0)
    geom.create_3d_text(
        "Shuiyunshu3_GateFasciaText", "冠通·水云墅 · 桃李湾",
        tx, ty, 5.88, 0.56, grot + math.pi * 0.5, mats["gold_metal"], col, extrude=0.07,
    )

    # 2 warm architectural Cycles AREA lights under the gate canopy
    for idx, ly in enumerate((-4.2, 4.2)):
        ax, ay = _xf(gx, gy, grot, 0.0, ly)
        ldata = bpy.data.lights.new(f"Shuiyunshu3_GateLight_{idx+1}", type="AREA")
        ldata.energy = 60.0
        ldata.color = (1.0, 0.85, 0.62)
        ldata.size = 2.4
        lobj = bpy.data.objects.new(ldata.name, ldata)
        lobj.location = (ax, ay, 5.28)
        lobj.rotation_euler = (0.0, 0.0, grot)
        col.objects.link(lobj)


def _find_edge_by_normal(pts_ccw, target_nx, target_ny, min_len=6.0):
    best = None
    best_score = -1e9
    n = len(pts_ccw)
    for i in range(n):
        x1, y1 = pts_ccw[i]
        x2, y2 = pts_ccw[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        elen = math.hypot(dx, dy)
        if elen < min_len:
            continue
        nx, ny = dy / elen, -dx / elen
        dot = nx * target_nx + ny * target_ny
        if dot > 0.35 and (dot * 20.0 + elen) > best_score:
            best_score = dot * 20.0 + elen
            best = (x1, y1, x2, y2, elen, math.atan2(dy, dx), nx, ny)
    return best


def _build_residential_towers(osm_data, mats, col):
    bm_port = bmesh.new()
    port_mats = [mats["granite_warm"], mats["bronze_metal"], mats["arch_glass"], mats["warm_interior_lit"]]
    buildings = osm_data["shuiyunshu3Buildings"]

    for idx, b in enumerate(buildings):
        bno = b.get("buildingNo", f"{idx+1}#")
        pts_bl = geom.ensure_ccw(geom.poly_osm_to_bl(b["points"]))
        floors = TOWER_FLOORS[idx % len(TOWER_FLOORS)]
        floor_h = 3.15
        total_h = floors * floor_h

        geom.build_detailed_building(
            f"Shuiyunshu3_{bno}", pts_bl, floors, floor_h, mats, col,
            style="shuiyunshu", seed=idx + 10, add_ac=True, add_penthouse=True,
        )

        # Courtyard-facing entrance lobby portico & glass rain canopy (south facade for rows 1-8, north for 9-11)
        cy = sum(p[1] for p in pts_bl) / len(pts_bl)
        ty_dir = 0.98 if cy < -195.0 else -0.98
        lobby_edge = _find_edge_by_normal(pts_bl, 0.0, ty_dir, min_len=15.0)
        if lobby_edge:
            x1, y1, x2, y2, _, ang, nx, ny = lobby_edge
            mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5
            ux, uy = math.cos(ang), math.sin(ang)
            geom.add_box(bm_port, mx + nx * 1.15, my + ny * 1.15, 0.12, 6.8, 2.5, 0.24, mat_idx=0, rot_z=ang)
            for sgn in (-2.9, 2.9):
                geom.add_box(bm_port, mx + ux * sgn + nx * 2.1, my + uy * sgn + ny * 2.1, 2.0, 0.55, 0.55, 3.8, mat_idx=0, rot_z=ang)
            geom.add_box(bm_port, mx + nx * 1.25, my + ny * 1.25, 3.95, 6.8, 2.6, 0.18, mat_idx=1, rot_z=ang)
            geom.add_box(bm_port, mx + nx * 1.45, my + ny * 1.45, 4.06, 6.5, 2.2, 0.05, mat_idx=2, rot_z=ang)
            geom.add_box(bm_port, mx + nx * 0.05, my + ny * 0.05, 1.85, 3.2, 0.12, 3.3, mat_idx=3, rot_z=ang)

        # Crisp 3D gold building numbers (1#-11#) mounted flush & upright near top of south & east facades
        south_e = _find_edge_by_normal(pts_bl, 0.15, -0.98, min_len=15.0)
        if south_e:
            x1, y1, x2, y2, _, ang, nx, ny = south_e
            mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5
            geom.create_3d_text(
                f"Shuiyunshu3_NumS_{bno}", bno,
                mx + nx * 0.28, my + ny * 0.28, total_h - 3.6, 2.1, ang, mats["gold_metal"], col, extrude=0.14,
            )
        east_e = _find_edge_by_normal(pts_bl, 0.96, 0.20, min_len=6.0)
        if east_e:
            x1, y1, x2, y2, _, ang, nx, ny = east_e
            mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5
            geom.create_3d_text(
                f"Shuiyunshu3_NumE_{bno}", bno,
                mx + nx * 0.28, my + ny * 0.28, total_h - 3.6, 2.0, ang, mats["gold_metal"], col, extrude=0.14,
            )

    geom.finish_bmesh_object(bm_port, "Shuiyunshu3_LobbyPorticos", port_mats, col)


def _add_scooter(bm, wx, wy, ang, body_mi, metal_mi):
    c, s = math.cos(ang), math.sin(ang)
    for lx in (-0.48, 0.48):
        geom.add_box(bm, wx + lx * c, wy + lx * s, 0.28, 0.42, 0.12, 0.42, mat_idx=metal_mi, rot_z=ang)
    geom.add_box(bm, wx, wy, 0.55, 1.32, 0.40, 0.36, mat_idx=body_mi, rot_z=ang)
    geom.add_box(bm, wx - 0.18 * c, wy - 0.18 * s, 0.78, 0.62, 0.32, 0.12, mat_idx=metal_mi, rot_z=ang)
    geom.add_box(bm, wx + 0.44 * c, wy + 0.44 * s, 0.95, 0.12, 0.58, 0.48, mat_idx=body_mi, rot_z=ang)


def _build_retail_street(osm_data, mats, col):
    """Builds 4 West-Gate street-level 陪读商业底商 with true 3D warm-lit storefront interiors."""
    bm = bmesh.new()
    # 0=concrete_sidewalk, 1=granite_warm, 2=bronze, 3=arch_glass, 4=warm_int, 5=lamp_warm, 6=wood, 7=terracotta, 8=dark_metal
    ret_mats = [
        mats["concrete_sidewalk"], mats["granite_warm"], mats["bronze_metal"],
        mats["arch_glass"], mats["warm_interior_lit"], mats["lamp_warm"],
        mats["wood_slat"], mats["terracotta_red"], mats["dark_metal"],
    ]

    for idx, r in enumerate(osm_data["shuiyunshu3Retail"]):
        pts_bl = geom.ensure_ccw(geom.poly_osm_to_bl(r["points"]))
        geom.build_detailed_building(
            f"Shuiyunshu3_Retail_{idx+1}", pts_bl, 2, 4.1, mats, col,
            style="retail", seed=50 + idx, add_ac=False, add_penthouse=False,
        )

        east_e = _find_edge_by_normal(pts_bl, 0.92, 0.0, min_len=14.0)
        if not east_e:
            continue
        x1, y1, x2, y2, elen, ang, nx, ny = east_e
        ux, uy = math.cos(ang), math.sin(ang)
        mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5

        # Concrete sidewalk apron along east storefront
        geom.add_box(bm, mx + nx * 3.1, my + ny * 3.1, 0.04, elen + 1.5, 4.8, 0.08, mat_idx=0, rot_z=ang)

        # True 3D glazed storefront gallery (1.45m deep room in front of east wall -> unobstructed interior!)
        nbays = 3 if elen >= 28.0 else 2
        bay_w = (elen - 1.2) / nbays
        for b_i in range(nbays):
            dc = 0.6 + (b_i + 0.5) * bay_w
            bx, by = x1 + ux * dc, y1 + uy * dc
            inner_w = bay_w - 0.55

            # Floor, ceiling soffit, warm-lit back display wall, and granite side piers
            geom.add_box(bm, bx + nx * 0.72, by + ny * 0.72, 0.08, bay_w, 1.55, 0.16, mat_idx=1, rot_z=ang)
            geom.add_box(bm, bx + nx * 0.72, by + ny * 0.72, 3.40, bay_w, 1.55, 0.16, mat_idx=2, rot_z=ang)
            geom.add_box(bm, bx + nx * 0.08, by + ny * 0.08, 1.74, inner_w, 0.06, 3.16, mat_idx=4, rot_z=ang)
            geom.add_box(bm, bx + nx * 0.72, by + ny * 0.72, 3.28, inner_w * 0.85, 0.22, 0.06, mat_idx=5, rot_z=ang)
            for sgn in (-0.5, 0.5):
                px = bx + ux * (sgn * bay_w) + nx * 0.72
                py = by + uy * (sgn * bay_w) + ny * 0.72
                geom.add_box(bm, px, py, 1.74, 0.45, 1.55, 3.36, mat_idx=1, rot_z=ang)

            # Interior 3D furniture visible through glass: service counter + wooden tables/bookshelves
            geom.add_box(bm, bx + nx * 0.45, by + ny * 0.45, 0.55, inner_w * 0.48, 0.52, 0.92, mat_idx=6, rot_z=ang)
            geom.add_box(bm, bx + nx * 0.45, by + ny * 0.45, 1.03, inner_w * 0.50, 0.58, 0.06, mat_idx=1, rot_z=ang)
            for t_off in (-inner_w * 0.32, inner_w * 0.32):
                tx, ty = bx + ux * t_off + nx * 0.95, by + uy * t_off + ny * 0.95
                if idx == 1:  # Stationery bookstore: tall display shelves
                    geom.add_box(bm, tx, ty, 1.25, 1.4, 0.36, 2.1, mat_idx=6, rot_z=ang)
                else:  # Noodle shop / bakery / mart: indoor dining table & stools
                    geom.add_box(bm, tx, ty, 0.74, 0.95, 0.65, 0.06, mat_idx=6, rot_z=ang)
                    geom.add_box(bm, tx, ty, 0.40, 0.12, 0.12, 0.68, mat_idx=8, rot_z=ang)

            # Front storefront glass & dark bronze mullions
            geom.add_box(bm, bx + nx * 1.46, by + ny * 1.46, 1.74, inner_w, 0.04, 3.16, mat_idx=3, rot_z=ang)
            geom.add_box(bm, bx + nx * 1.48, by + ny * 1.48, 1.74, 0.07, 0.09, 3.16, mat_idx=2, rot_z=ang)
            geom.add_box(bm, bx + nx * 1.48, by + ny * 1.48, 2.48, inner_w, 0.09, 0.07, mat_idx=2, rot_z=ang)

            # Slanted shop awning projecting 1.5m over sidewalk (z=3.45m)
            for s_i in range(5):
                aw_d = 1.64 + s_i * 0.34
                aw_z = 3.48 - s_i * 0.10
                geom.add_box(bm, bx + nx * aw_d, by + ny * aw_d, aw_z, bay_w - 0.15, 0.34, 0.06,
                             mat_idx=(7 if s_i % 2 == 0 else 2), rot_z=ang)

            # Outdoor sidewalk bistro tables & commuter scooters in front of the shops
            if b_i % 2 == 0:
                ox, oy = bx + nx * 3.15, by + uy * 0.4 + ny * 3.15
                geom.add_box(bm, ox, oy, 0.76, 0.90, 0.90, 0.06, mat_idx=6, rot_z=ang)
                geom.add_box(bm, ox, oy, 0.41, 0.10, 0.10, 0.70, mat_idx=8, rot_z=ang)
                for cs in (-0.65, 0.65):
                    geom.add_box(bm, ox + ux * cs, oy + uy * cs, 0.46, 0.38, 0.38, 0.06, mat_idx=6, rot_z=ang)
            else:
                _add_scooter(bm, bx + nx * 3.9, by + ny * 3.9, ang + 0.35, 7 if idx % 2 == 0 else 2, 8)

        # Glowing 2K Chinese shopfront signboard above awning (z=4.35m)
        sign_w = min(11.2, elen * 0.72)
        geom.add_box(bm, mx + nx * 0.30, my + ny * 0.30, 4.35, sign_w + 0.28, 0.24, 1.82, mat_idx=2, rot_z=ang)
        geom.create_image_quad(
            f"Shuiyunshu3_ShopSign_{idx+1}",
            mx + nx * 0.44, my + ny * 0.44, 4.35, sign_w, 1.68, ang,
            mats[RETAIL_SIGNS[idx % len(RETAIL_SIGNS)]], col,
        )

    geom.finish_bmesh_object(bm, "Shuiyunshu3_RetailStorefronts", ret_mats, col)


def _build_courtyard_garden_and_pavilion(mats, col):
    """Builds winding courtyard paths, bronze pergola corridor, mirror pool, and 1:1 walk-in 桃李亭."""
    # Main winding courtyard path from east gate into central garden + branches to lobbies
    main_path = [
        (-328.0, -118.0), (-348.0, -120.0), (-372.0, -124.0),
        (-405.0, -126.0), (-436.0, -126.0), (-472.0, -118.0), (-485.8, -110.0),
    ]
    geom.create_road_ribbon("Shuiyunshu3_PathMain", main_path, 3.6, 0.08, mats["paver_plaza"], col, thickness=0.02)
    geom.create_road_ribbon("Shuiyunshu3_PathMainCurb", main_path, 4.0, 0.06, mats["paver_dark"], col, thickness=0.02)

    branch_paths = [
        [(-372.0, -124.0), (-405.0, -96.0), (-420.0, -76.0)],
        [(-436.0, -126.0), (-450.0, -100.0), (-488.0, -84.0)],
        [(-490.0, -106.0), (-535.0, -114.0), (-555.0, -98.0)],
        [(-436.0, -126.0), (-415.0, -155.0), (-402.0, -196.0)],
        [(-472.0, -118.0), (-468.0, -155.0), (-460.0, -208.0)],
        [(-486.0, -114.0), (-524.0, -148.0), (-518.0, -216.0)],
    ]
    for i, bp in enumerate(branch_paths):
        geom.create_road_ribbon(f"Shuiyunshu3_PathBranch_{i+1}", bp, 2.6, 0.08, mats["paver_plaza"], col, thickness=0.02)

    bm = bmesh.new()
    # 0=paver_dark, 1=paver_plaza, 2=bronze, 3=wood, 4=dark_roof, 5=gold, 6=lamp_warm, 7=granite_warm, 8=dark_metal
    g_mats = [
        mats["paver_dark"], mats["paver_plaza"], mats["bronze_metal"],
        mats["wood_slat"], mats["dark_roof"], mats["gold_metal"],
        mats["lamp_warm"], mats["granite_warm"], mats["dark_metal"],
    ]

    # Dark-bronze courtyard pergola corridor along north side of central lawn (-425,-96) -> (-458,-100)
    px1, py1, px2, py2 = -425.0, -96.0, -458.0, -100.0
    p_len = math.hypot(px2 - px1, py2 - py1)
    p_ang = math.atan2(py2 - py1, px2 - px1)
    p_ux, p_uy = (px2 - px1) / p_len, (py2 - py1) / p_len
    p_nx, p_ny = -p_uy, p_ux
    pmx, pmy = (px1 + px2) * 0.5, (py1 + py2) * 0.5
    geom.add_box(bm, pmx, pmy, 0.08, p_len + 1.0, 3.6, 0.08, mat_idx=0, rot_z=p_ang)
    for k in range(7):
        d = k * (p_len / 6.0)
        for sgn in (-1.55, 1.55):
            cx, cy = px1 + p_ux * d + p_nx * sgn, py1 + p_uy * d + p_ny * sgn
            geom.add_box(bm, cx, cy, 1.65, 0.22, 0.22, 3.10, mat_idx=2, rot_z=p_ang)
    for sgn in (-1.55, 1.55):
        geom.add_box(bm, pmx + p_nx * sgn, pmy + p_ny * sgn, 3.22, p_len + 0.8, 0.24, 0.22, mat_idx=2, rot_z=p_ang)
    for r_i in range(28):
        d = -0.3 + r_i * ((p_len + 0.6) / 27.0)
        geom.add_box(bm, px1 + p_ux * d, py1 + p_uy * d, 3.36, 0.10, 3.85, 0.14, mat_idx=3 if r_i % 2 else 2, rot_z=p_ang)

    # Central Mirror Reflection Pool at (-472, -112), 20m x 9.5m
    pool_x, pool_y, pw, pd = -472.0, -112.0, 20.0, 9.5
    geom.add_box(bm, pool_x, pool_y, -0.35, pw - 0.8, pd - 0.8, 0.12, mat_idx=0)
    for dy_c in (-pd * 0.5 + 0.28, pd * 0.5 - 0.28):
        geom.add_box(bm, pool_x, pool_y + dy_c, 0.19, pw, 0.56, 0.38, mat_idx=0)
    for dx_c in (-pw * 0.5 + 0.28, pw * 0.5 - 0.28):
        geom.add_box(bm, pool_x + dx_c, pool_y, 0.19, 0.56, pd - 1.12, 0.38, mat_idx=0)
    for s_i in range(7):
        sx = pool_x - 3.6 + s_i * 1.2
        sy = pool_y - 4.0 + s_i * 1.32
        geom.add_box(bm, sx, sy, 0.21, 0.92, 1.22, 0.14, mat_idx=1, rot_z=0.12)

    # 1:1 Walk-In 桃李亭 at (-490, -110): open on East & North sides, benches on West & South
    tx, ty = -490.0, -110.0
    geom.add_box(bm, tx, ty, 0.14, 5.2, 5.2, 0.28, mat_idx=0)
    # East & North granite steps
    for st in range(3):
        geom.add_box(bm, tx + 2.75 + st * 0.35, ty, 0.22 - st * 0.06, 0.36, 2.4, 0.12, mat_idx=1)
        geom.add_box(bm, tx, ty + 2.75 + st * 0.35, 0.22 - st * 0.06, 2.4, 0.36, 0.12, mat_idx=1)
    # 4 corner columns + granite plinths
    for cx_o in (-2.05, 2.05):
        for cy_o in (-2.05, 2.05):
            geom.add_box(bm, tx + cx_o, ty + cy_o, 0.36, 0.38, 0.38, 0.16, mat_idx=7)
            geom.add_box(bm, tx + cx_o, ty + cy_o, 1.78, 0.24, 0.24, 2.76, mat_idx=2)
    # Carved wooden benches & backrests on West (-X) and South (-Y) only!
    geom.add_box(bm, tx - 1.72, ty, 0.62, 0.56, 3.85, 0.10, mat_idx=3)
    geom.add_box(bm, tx - 1.98, ty, 1.05, 0.12, 3.85, 0.55, mat_idx=3)
    geom.add_box(bm, tx, ty - 1.72, 0.62, 3.85, 0.56, 0.10, mat_idx=3)
    geom.add_box(bm, tx, ty - 1.98, 1.05, 3.85, 0.12, 0.55, mat_idx=3)
    # Top frieze beams + double-tier upturned Chinese dark-tile roof + hanging lantern
    for sgn in (-2.05, 2.05):
        geom.add_box(bm, tx + sgn, ty, 3.16, 0.22, 4.35, 0.26, mat_idx=2)
        geom.add_box(bm, tx, ty + sgn, 3.16, 4.35, 0.22, 0.26, mat_idx=2)
    for tier, (zw, span, h_step) in enumerate(((3.35, 6.2, 0.16), (3.58, 5.1, 0.22), (3.85, 3.9, 0.26), (4.15, 2.6, 0.28), (4.48, 1.4, 0.30))):
        geom.add_box(bm, tx, ty, zw, span, span, h_step, mat_idx=4)
        if tier in (0, 2):
            for c_ang in (0.785, 2.356, 3.927, 5.498):
                ex = tx + math.cos(c_ang) * (span * 0.68)
                ey = ty + math.sin(c_ang) * (span * 0.68)
                geom.add_box(bm, ex, ey, zw + 0.18, 0.72, 0.18, 0.18, mat_idx=2, rot_z=c_ang)
    geom.add_box(bm, tx, ty, 4.88, 0.26, 0.26, 0.56, mat_idx=5)
    # Hanging warm lantern inside pavilion
    geom.add_box(bm, tx, ty, 3.05, 0.04, 0.04, 0.45, mat_idx=2)
    geom.add_box(bm, tx, ty, 2.74, 0.38, 0.38, 0.42, mat_idx=6)
    geom.add_box(bm, tx, ty, 2.96, 0.44, 0.44, 0.06, mat_idx=2)
    geom.add_box(bm, tx, ty, 2.52, 0.44, 0.44, 0.06, mat_idx=2)

    # Courtyard benches & 0.88m bronze bollard pathway lights
    for bx, by, bang in [(-365, -120.5, 0.1), (-420, -122.5, -0.1), (-455, -121.0, 0.2), (-472, -104.5, 0.0)]:
        geom.add_box(bm, bx, by, 0.46, 1.8, 0.52, 0.08, mat_idx=3, rot_z=bang)
        geom.add_box(bm, bx, by, 0.24, 1.6, 0.44, 0.38, mat_idx=8, rot_z=bang)
    for lx, ly in [
        (-342, -122), (-362, -125), (-388, -127), (-418, -128), (-448, -125),
        (-462, -118), (-483, -115), (-485, -105), (-460, -105), (-430, -99),
    ]:
        geom.add_box(bm, lx, ly, 0.40, 0.14, 0.14, 0.72, mat_idx=2)
        geom.add_box(bm, lx, ly, 0.80, 0.13, 0.13, 0.12, mat_idx=6)
        geom.add_box(bm, lx, ly, 0.87, 0.16, 0.16, 0.04, mat_idx=2)

    geom.finish_bmesh_object(bm, "Shuiyunshu3_CourtyardGarden", g_mats, col)
    geom.create_ground_polygon(
        "Shuiyunshu3_PoolWater",
        [(pool_x - 9.44, pool_y - 4.19), (pool_x + 9.44, pool_y - 4.19),
         (pool_x + 9.44, pool_y + 4.19), (pool_x - 9.44, pool_y + 4.19)],
        0.24, mats["water_lake"], col,
    )


def build_shuiyunshu(osm_data, mats):
    """Builds 冠通·水云墅三期（桃李湾）compound, main gate, 11 towers, 4 retail storefronts & garden."""
    col = geom.get_collection("Shuiyunshu3")
    _build_ground_and_fence(osm_data, mats, col)
    _build_main_east_gate(mats, col)
    _build_residential_towers(osm_data, mats, col)
    _build_retail_street(osm_data, mats, col)
    _build_courtyard_garden_and_pavilion(mats, col)
    return {
        "collection": col.name,
        "towers": len(osm_data["shuiyunshu3Buildings"]),
        "retail_blocks": len(osm_data["shuiyunshu3Retail"]),
        "objects": len(col.objects),
    }
