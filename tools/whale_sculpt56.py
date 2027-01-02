"""V56 · sculpt layers for the rigged whale fitting mesh (Blender, metres)."""

import bmesh
import numpy as np

CHEST = "V56 Ribcage and pelvis"
ARMS = "V56 Shoulders and hands"
LEGS = "V56 Thighs and knees"
SHOD = "V56 Shoe fitting body"


def smooth(x):
    t = np.clip(x, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def bell(t, centre, sigma):
    return np.exp(-np.square((t - centre) / sigma))


def profile(x, rows):
    """Cubic Hermite section profiles with a horizontal tangent at extrema."""
    t, *columns = np.asarray(rows, dtype=float).T
    i = np.clip(np.searchsorted(t, x) - 1, 0, len(t) - 2)
    step = t[i + 1] - t[i]
    u = np.clip((x - t[i]) / step, 0, 1)
    for values in columns:
        m = np.diff(values) / np.diff(t)
        slope = np.zeros_like(t)
        same = m[:-1] * m[1:] > 0
        slope[1:-1][same] = 2 / (1 / m[:-1][same] + 1 / m[1:][same])
        yield (
            values[i]
            + (values[i + 1] - values[i]) * smooth(u)
            + u * (1 - u) * step * ((1 - u) * slope[i] - u * slope[i + 1])
        )


def points(seq):
    buf = np.empty((len(seq), 3), dtype=np.float32)
    seq.foreach_get("co", buf.ravel())
    return buf.astype(float)


def refine(body, bare):
    """Split the coarse cage, interpolating the four joint correctives and weights."""
    mesh = body.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    try:
        if bare:
            bmesh.ops.delete(
                bm, geom=[v for v in bm.verts if v.co.z < 0.16], context="VERTS"
            )

        def flow():
            bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
            bm.normal_update()
            bmesh.ops.join_triangles(
                bm,
                faces=[f for f in bm.faces if len(f.verts) == 3],
                angle_face_threshold=0.48,
                angle_shape_threshold=0.64,
            )

        flow()
        edges = [
            e
            for e in bm.edges
            if (e.calc_length() > 0.007 or e.is_boundary)
            and all(v.co.z < 1.455 and abs(v.co.x) < 0.556 for v in e.verts)
        ]
        bmesh.ops.subdivide_edges(bm, edges=edges, cuts=1, use_grid_fill=True)
        flow()
        if bare:
            import whale_feet56

            for side in "LR":
                whale_feet56.build(bm, body, side)
            bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(mesh)
    finally:
        bm.free()
    mesh.update()
    for poly in mesh.polygons:
        poly.use_smooth = True


def core(p):
    # Section heights, added half-width, anterior and posterior displacement,
    # in millimetres. Leave the neck/head opening and both armholes intact.
    x, y, z = p.T
    r = abs(x)
    dx, front, back = profile(
        z,
        [
            (790, 0, 0, 0),
            (862, 2, -1, 3),
            (906, 6, -3, 6),
            (950, 10, -7, 4),
            (985, 14, -12, 4),
            (1025, 16, -10, 8),
            (1070, 19, -2, 12),
            (1110, 20, 1, 14),
            (1145, 22, -1, 15),
            (1180, 23, -5, 10),
            (1210, 22, -8, 6),
            (1240, 19, -10, 3),
            (1270, 14, -7, 1),
            (1300, 6, -5, 0),
            (1345, 0, 0, 0),
            (1372, 0, -3, 1),
            (1394, 2, -3, 2),
            (1427, 0, 0, 0),
        ],
    )
    (mid,) = profile(
        z,
        [
            (800, -271),
            (960, -261),
            (1100, -285),
            (1220, -274),
            (1290, -256),
            (1380, -231),
        ],
    )
    h = y - mid
    anterior = smooth((-h + 2) / 48)
    posterior = smooth((h + 2) / 48)
    dx *= np.tanh(r / 55) * smooth((155 - r) / 60)
    dy = front * anterior + back * posterior
    # The garment has its own relief. This is the undetailed tailoring form.
    dy -= anterior * (
        28 * bell(r, 47, 43) * bell(z, 1248, 48)
        + 5 * bell(r, 0, 65) * bell(z, 1014, 55)
    )
    dy += anterior * (
        1.6 * bell(z, 1192, 16) * bell(r, 45, 40)
        - 4.4 * bell(z, 1346 + 0.12 * r, 8) * bell(r, 57, 35)
    )
    dy += posterior * (
        6 * bell(r, 49, 36) * bell(z, 1299, 55)
        - 3.4 * bell(r, 0, 13) * bell(z, 1183, 183)
        + 8 * bell(r, 67, 56) * bell(z, 863, 52)
        - 5 * bell(z, 908, 30)
    )
    mask = smooth((z - 780) / 62) * smooth((1430 - z) / 19)
    mask *= 1 - smooth((r - 80) / 40) * smooth((z - 1238) / 50)
    return np.column_stack((np.sign(x) * dx, dy, np.zeros_like(x))) * mask[:, None]


def limbs(p):
    x, y, z = p.T
    r = abs(x)
    # Follow the radius and ulna, winding down through two different wrist
    # landmarks into the metacarpals. The hand pivot is asymmetric on the rig.
    cy = -235 - 2 * smooth((r - 435) / 125)
    cz = np.interp(
        r, [145, 215, 341, 465, 558, 600], [1328, 1309, 1298, 1293, 1289, 1286]
    )
    sy, sz, lift = profile(
        r,
        [
            (85, 0, 0, 0),
            (122, 0.055, 0.02, -3),
            (165, 0.059, 0.035, -3),
            (232, 0.024, 0.05, 0),
            (284, 0.012, 0.04, 0),
            (339, -0.025, -0.01, 0),
            (373, 0.015, 0.02, 0),
            (417, 0.024, 0.05, 0),
            (474, 0.04, 0.085, 0),
            (532, 0.11, 0.17, 0),
            (569, 0.18, 0.24, 0),
            (586, 0.16, 0.26, 0),
            (607, 0.071, 0.15, 0),
            (636, 0, 0, 0),
        ],
    )
    dx = np.zeros_like(x)
    dy = sy * (y - cy)
    dz = sz * (z - cz) + lift
    dz += 3.4 * bell(r, 342, 18) * smooth((z - cz) / 15)
    dy += np.tanh((y - cy) / 10) * bell(r, 581 + np.tanh((y - cy) / 8) * 5, 9) * 1.45
    # Ease the palm through the thumb pad and break the line of the knuckles.
    dz -= 2.0 * bell(r, 626, 26) * bell(y, -258, 22) * smooth((1286 - z) / 9)
    for i, (joint, axis) in enumerate(
        [(675, -261), (676, -241), (674, -222), (666, -205)]
    ):
        dz += (
            (1.7 - i * 0.17)
            * bell(y, axis, 7.0)
            * bell(r, joint, 10)
            * smooth((z - 1281) / 12)
        )
    mask = smooth((z - 1200) / 49) * smooth((r - 88) / 35)
    return np.column_stack((dx, dy, dz)) * mask[:, None]


def legs(p):
    x, y, z = p.T
    r = abs(x)
    # Centres of successive shin, knee and thigh rings in the bind pose.
    cx, cy, sx, sy, move = profile(
        z,
        [
            (139, 97, -228, 0, 0, 0),
            (177, 98, -225, 0, -0.02, -1),
            (224, 100, -223, -0.016, -0.035, -3),
            (287, 99, -222, 0.012, 0.015, -5),
            (367, 95, -221, 0.052, 0.048, -4),
            (430, 91, -222, 0.052, 0.03, -3),
            (492, 87, -230, -0.01, -0.018, -1),
            (525, 83, -243, 0.0, 0.015, 1),
            (555, 79, -253, 0.025, 0.005, 3),
            (580, 79, -258, 0.025, 0.025, 3),
            (623, 79, -265, 0.012, 0.017, 2),
            (700, 81, -271, 0.048, 0.038, 1),
            (775, 78, -275, 0.044, 0.028, 0),
            (845, 77, -273, 0.018, 0.006, 0),
            (891, 73, -265, 0, 0, 0),
        ],
    )
    inside = smooth((cx - r) / 25)
    outer = smooth((r - cx) / 25)
    front = smooth((cy - y) / 27)
    rear = smooth((y - cy) / 28)
    dx = (r - cx) * sx + move
    dx += 3.3 * bell(z, 778, 73) * outer - 3.4 * bell(z, 619, 38) * inside
    dx += 1.05 * bell(z, 548, 19) * outer - 1.05 * bell(z, 548, 19) * inside
    dx += 1.8 * bell(z, 446, 55) * outer - 2.2 * bell(z, 397, 61) * inside
    dy = (y - cy) * sy
    dy += front * (
        -4.25 * bell(z, 560, 26) * bell(r, cx, 28)
        + 2.0 * bell(z, 527, 14)
        - 3 * bell(z, 688, 77)
        - 2.0 * bell(r, cx, 13) * bell(z, 393, 120)
    )
    dy += rear * (4.0 * bell(z, 413, 71) - 2.8 * bell(z, 552, 19))
    mask = smooth((z - 139) / 40) * smooth((894 - z) / 43)
    return np.column_stack((np.sign(x) * dx, dy, np.zeros_like(x))) * mask[:, None]


def finger_weights(body):
    """Remove weight spill across adjacent fingers without crossing the palm web."""
    from whale_contacts import branches

    rest = points(body.data.vertices) * 1000
    bones = body.find_armature().data.bones
    for side in "LR":
        pieces = sorted(
            branches(body.data, side, 0.684),
            key=lambda group: rest[list(group), 1].mean(),
        )
        assert len(pieces) == 5
        for group, digit in zip(
            pieces, ("thumb", "index", "middle", "ring", "little"), strict=True
        ):
            names = [
                digit + "_" + joint + "." + side
                for joint in ("proximal", "intermediate", "distal")
            ]
            joints = np.array([abs(bones[n].head_local.x) * 1000 for n in names])
            ids = [body.vertex_groups[n].index for n in ["hand." + side] + names]
            for i in group:
                vertex = body.data.vertices[i]
                x = abs(rest[i, 0])
                t = smooth((x - 684) / 10)
                bends = smooth(0.5 + (x - joints) / np.array([25.0, 22.0, 17.0]))
                target = dict(zip(ids, -np.diff(np.r_[1.0, bends, 0.0]), strict=True))
                old = {g.group: g.weight for g in vertex.groups}
                weights = {
                    k: (1 - t) * old.get(k, 0.0) + t * target.get(k, 0.0)
                    for k in old.keys() | target.keys()
                }
                keep = sorted(weights, key=weights.get, reverse=True)[:4]
                total = sum(weights[k] for k in keep)
                for k in old:
                    body.vertex_groups[k].remove([i])
                for k in keep:
                    if weights[k] > 0:
                        body.vertex_groups[k].add(
                            [i], float(weights[k] / total), "REPLACE"
                        )


def relax(body, p):
    """Redistribute tightly bunched poles and cross-web skin influences."""
    mesh = body.data
    edges = np.array([e.vertices[:] for e in mesh.edges])
    x, y, z = p.T
    r = abs(x)
    # Tension knots on the back of the middle finger and at the pelvic seam.
    web = smooth((31 - abs(y + 244)) / 13) * smooth((26 - abs(r - 705)) / 13)
    hip = smooth((70 - r) / 45) * smooth((66 - abs(z - 898)) / 35)
    thumb = smooth((33 - abs(r - 659)) / 17) * smooth((24 - abs(y + 270)) / 14)
    fingers = smooth((r - 676) / 18) * smooth((770 - r) / 12)
    wrist = bell(r, 583, 21) * smooth((z - 1200) / 39)
    weight = np.maximum(
        hip * 0.54 + web * 0.51 + thumb * 0.09, fingers * 0.28 + wrist * 0.31
    )
    weight[weight < 1.0e-4] = 0
    edges = np.vstack((edges, edges[:, ::-1]))
    a, b = edges[weight[edges[:, 0]] > 0].T
    count = np.maximum(1, np.bincount(a, minlength=len(p)))[:, None]

    def average(values, factor, steps):
        result = values.copy()
        for _ in range(steps):
            accum = np.zeros_like(result)
            np.add.at(accum, a, result[b])
            result += (accum / count - result) * factor[:, None]
        return result

    # Smooth position and weights on the same edge graph to preserve the crease.
    delta = average(p, weight, 6) - p

    def blend(names, region, strength, steps):
        ids = [body.vertex_groups[k].index for k in names]
        values = np.zeros((len(p), len(ids)))
        for j in set(a) | set(b):
            for g in mesh.vertices[j].groups:
                if g.group in ids:
                    values[j, ids.index(g.group)] = g.weight
        new = average(values, strength * region, steps)
        for i in np.flatnonzero(region > 0):
            if new[i].sum() < 1e-6:
                continue
            w = new[i] * values[i].sum() / new[i].sum()
            for k, v in zip(ids, w, strict=True):
                body.vertex_groups[k].add([int(i)], float(v), "REPLACE")

    blend(("hips", "upper_leg.L", "upper_leg.R"), hip, 0.66, 12)
    for side, sign in (("L", 1), ("R", -1)):
        names = [
            k + "." + side
            for k in ("hand", "thumb_proximal", "thumb_intermediate", "thumb_distal")
        ]
        blend(names, thumb * (x * sign > 0), 0.71, 10)
        # Move the wrist skin weights with the relaxed rings. Leaving them
        # at their old coordinates folds the inner wrist on a tight grip.
        blend(
            [n + "." + side for n in ("lower_arm", "lower_arm_twist", "hand")],
            wrist * (x * sign > 0) * (weight > 0),
            0.31,
            6,
        )
    return delta


def limit_weights(body):
    # New edges inherit the union of both endpoints' joint sets. Keep this
    # usable on a four-influence skin, including tiny residual finger weights.
    for vertex in body.data.vertices:
        influences = {g.group: g.weight for g in vertex.groups}
        if len(influences) <= 4:
            continue
        kept = sorted(influences, key=influences.get, reverse=True)[:4]
        total = sum(influences[j] for j in kept)
        for j, weight in influences.items():
            group = body.vertex_groups[j]
            if j in kept:
                group.add([vertex.index], weight / total, "REPLACE")
            else:
                group.remove([vertex.index])


def change_knees(body):
    p = points(body.data.vertices) * 1000
    x, y, z = p.T
    for sd, sign in [("L", 1), ("R", -1)]:
        key = body.data.shape_keys.key_blocks["Knee fold." + sd]
        q = points(key.data) * 1000
        center = -225 - 32 * smooth((z - 438) / 105)
        w = (sign * x > 0) * smooth((z - 137) / 95) * smooth((570 - z) / 90)
        q[:, 1] -= w * (smooth((center + 22 - y) / 59) * 19.58)
        q[:, 1] += (
            (sign * x > 0) * smooth((y - center + 12) / 21) * bell(z, 454, 83) * 2.585
        )
        key.data.foreach_set("co", (q * 0.001).astype("f").ravel())


def sculpt(body, *, bare=True):
    refine(body, bare)
    if bare:
        change_knees(body)
    finger_weights(body)
    keys = body.data.shape_keys.key_blocks
    base = points(body.data.vertices)
    p = (
        base + points(keys["V54 Lower leg contour"].data) - points(keys[0].data)
    ) * 1000
    # The original corrective held the lateral edge up almost level with
    # the neck. Roll the volume around the arm as it lowers instead.
    for side in "LR":
        k = keys["Deltoid." + side]
        weight = points(k.data) - base
        weight[:, 2] *= 0.78
        k.data.foreach_set("co", (base + weight).astype(np.float32).ravel())
    fix = relax(body, p)
    limit_weights(body)
    for name, design in [(CHEST, core), (ARMS, limbs), (LEGS, legs)]:
        shift = design(p)
        if name == CHEST:
            shift += fix * (abs(p[:, 0]) < 300)[:, None]
        if name == ARMS:
            shift += fix * (abs(p[:, 0]) >= 300)[:, None]
        key = body.shape_key_add(name=name, from_mix=False)
        key.data.foreach_set("co", (base + shift * 0.001).astype(np.float32).ravel())
        key.value = 1.0
    for side, sign in (("L", 1), ("R", -1)):
        x, y, z = p.T
        r = x * sign
        # Reserve axillary space for the humerus when the elbow crosses the flank.
        relief = np.zeros_like(p)
        wall = smooth((r - 35) / 43) * smooth((120 - r) / 24)
        relief[:, 0] = -sign * wall * bell(z, 1256, 63) * bell(y, -250, 65) * 13
        relief[:, 2] = (
            4 * bell(r, 168, 44) * smooth((1306 - z) / 23) * smooth((z - 1215) / 40)
        )
        relief[:, 1] = (
            4 * bell(r, 154, 44) * smooth((-235 - y) / 23) * bell(z, 1293, 32)
        )
        k = body.shape_key_add(name="V56 Arm clearance." + side, from_mix=False)
        k.data.foreach_set("co", (base + relief * 0.001).astype(np.float32).ravel())
        driver = k.driver_add("value").driver
        var = driver.variables.new()
        var.name = "swing"
        var.type = "TRANSFORMS"
        ret = var.targets[0]
        ret.id = body.find_armature()
        ret.bone_target = "upper_arm." + side
        ret.transform_space = "LOCAL_SPACE"
        ret.transform_type = "ROT_X"
        ret.rotation_mode = "SWING_TWIST_Y"
        driver.expression = "smoothstep(0.28,1.07,-swing)"
    mod = body.modifiers.new("V56 Surface", "SUBSURF")
    mod.subdivision_type = "CATMULL_CLARK"
    mod.levels = mod.render_levels = 1
    mod.show_only_control_edges = True
    body.data.update()
