"""Build versioned Blender masters and validate the dressed runtime exports."""

import json
from importlib import import_module
from math import atan2, cos, sin, tau
from pathlib import Path
import sys

import bpy
import bmesh
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from whale_limbs import master, Portrait, OUT
from whale_joints import FEET, HANDS, weight_map

BASE = "V24.4 Fitting body"
PASSES = {
    "v25": "whale_upper_rig",
    "v26": "whale_balance",
    "v27": "whale_acting",
    "v29": "whale_finish",
    "v30.2": "whale_rear_hem",
    "v30.3": "whale_bow",
    "v30.4": "whale_accents",
    "v30.41": "whale_greeting",
    "v30.5": "whale_daily",
    "v30.6": "whale_kneeling",
    "v31": "whale_silhouette",
    "v31.1": "whale_reach",
    "v31.2": "whale_clearance",
    "v32": "whale_gestures",
    "v34": "whale_finish34",
    "v37": "whale_locks37",
    "v38": "whale_drape38",
    "v39": "whale_face39",
    "v40": "whale_poise40",
    "v41": "whale_pinch41",
    "v42": "whale_apron42",
    "v43": "whale_fluke43",
    "v44": "whale_shape44",
    "v45": "whale_portrait45",
    "v47": "whale_lips47",
    "v48": "whale_drape48",
    "v49": "whale_locks49",
    "v50": "whale_gather50",
    "v52": "whale_grip52",
    "v53": "whale_cloth53",
    "v54": "whale_proportions54",
    "v55": "whale_greeting55",
}
VERSIONS = (
    "v24.4", "v24.41", "v24.5", "v24.51", "v24.52", "v24.53",
    "v24.54", "v24.55", "v24.56", "v24.57", "v24.58", "v24.60",
    *PASSES,
)
VERSION = next((v for v in VERSIONS if "--" + v in sys.argv), VERSIONS[0])
TAIL = VERSION in PASSES or VERSION == "v24.60"
PLEAT = TAIL or VERSION == "v24.58"
DRAPE = PLEAT or VERSION == "v24.57"
BELT = DRAPE or VERSION == "v24.56"
ROUND_HEM = BELT or VERSION == "v24.55"
CONTACTS = ROUND_HEM or VERSION == "v24.54"
RESHAPE = CONTACTS or VERSION == "v24.53"
DRESSED = RESHAPE or VERSION == "v24.52"
CLEARANCE = DRESSED or VERSION == "v24.51"
FIT = CLEARANCE or VERSION == "v24.5"
SOURCE = "v24.42" if FIT else "v24.32"
REFINE_FOLD = VERSION != "v24.4"
GARMENTS = {
    0: "Bodice and sleeves",
    1: "Shoes",
    2: "Fasteners",
    5: "Cuff trim",
    6: "Waist insert",
}
SKIRT = "Spring_59_skirt"


def positions(obj):
    mesh = obj.data
    points = [v.co.copy() for v in mesh.vertices]
    if mesh.shape_keys:
        for key in list(mesh.shape_keys.key_blocks)[1:]:
            if not key.mute:
                for i, v in enumerate(key.data):
                    points[i] += (v.co - key.relative_key.data[i].co) * key.value
    return points


def source_piece(obj, hands=False):
    # Merge only UV splits before tracing the wrist and hip boundaries.
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    ids = bm.verts.layers.int.new("original")
    pts = positions(obj)
    for v in bm.verts:
        v[ids] = v.index
        v.co = pts[v.index]
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=0.00001)
    unseen = set(bm.verts)
    kept = set()
    while unseen:
        island = [unseen.pop()]
        for v in island:
            for e in v.link_edges:
                u = e.other_vert(v)
                if u in unseen:
                    unseen.remove(u)
                    island.append(u)
        if len(island) > 500 and (not hands or abs(island[0].co.x) > 0.50):
            kept.update(island)
    vs = sorted(kept, key=lambda v: v[ids])
    local = {v: i for i, v in enumerate(vs)}
    data = [(v.co.copy(), weight_map(obj, mesh.vertices[v[ids]])) for v in vs]
    faces = [tuple(local[v] for v in f.verts) for f in bm.faces if f.verts[0] in kept]
    edge = [local[v] for v in vs if v.is_boundary]
    bm.free()
    return data, faces, edge


def connect(faces, a, b):
    assert len(a) == len(b)
    faces.extend((a[i - 1], a[i], b[i], b[i - 1]) for i in range(len(a)))


def assemble():
    core = bpy.data.objects["V24.1 Body foundation"]
    rows = json.loads(core["rows"])
    pts = positions(core)
    data, faces, hem = source_piece(bpy.data.objects[FEET])
    assert len(hem) == 20
    rings = [[min(hem, key=lambda v: (data[v][0] - pts[i]).length) for i in rows[0]]]
    assert len(set(rings[0])) == 20
    assert all(
        (data[v][0] - pts[i]).length < 0.00001 for v, i in zip(rings[0], rows[0])
    )
    for r, row in enumerate(rows[1:], 1):
        current = []
        for k, i in enumerate(row):
            current.append(len(data))
            weights = weight_map(core, core.data.vertices[i])
            if r >= 18:
                neck = (0.10, 0.27, 0.46)[r - 18]
                weights = {"chest": 1 - neck, "neck": neck}
            data.append((pts[i], weights))
        prev = rings[-1]
        for k in range(20):
            # Two 4 x 4 patches become matching 16-edge arm openings.
            if 14 <= r <= 17 and (3 <= k < 7 or 13 <= k < 17):
                continue
            j = (k + 1) % 20
            faces.append((prev[k], prev[j], current[j], current[k]))
        rings.append(current)
    # Extend into the head. The facial mesh stays separate for its morph targets.
    collar = rings[-1]
    for height, rx, ry, cy, head in [
        (1424, 27, 31, -233, 0),
        (1440, 28, 32, -234, 0.15),
        (1456, 29, 32, -235, 0.38),
        (1470, 30, 33, -235, 0.67),
    ]:
        ring = []
        for k in range(20):
            a = tau * k / 20
            ring.append(len(data))
            data.append(
                (
                    Vector((rx * sin(a), cy - ry * cos(a), height)) * 0.001,
                    {"neck": 1 - head, "head": head},
                )
            )
        connect(faces, collar, ring)
        collar = ring
    hands, tris, boundary = source_piece(bpy.data.objects[HANDS], True)
    offset = len(data)
    data.extend(hands)
    faces.extend(tuple(offset + i for i in f) for f in tris)
    for side, sign, k in [("L", 1, 3), ("R", -1, 13)]:
        wrist = [offset + i for i in boundary if hands[i][0].x * sign > 0.5]
        assert len(wrist) == 16
        shoulder = (
            [rings[13][k + i] for i in range(4)]
            + [rings[13 + i][k + 4] for i in range(4)]
            + [rings[17][k + 4 - i] for i in range(4)]
            + [rings[17 - i][k] for i in range(4)]
        )

        def around(ids):
            centre = sum((data[i][0] for i in ids), Vector()) / 16
            return sorted(
                ids,
                key=lambda i: atan2(data[i][0].z - centre.z, data[i][0].y - centre.y),
            )

        # Preserve topological ordering even where the shoulder folds back.
        wrist = around(wrist)
        origin = min(range(16), key=lambda i: data[shoulder[i]][0].y)
        if (
            data[shoulder[(origin + 1) % 16]][0].z
            > data[shoulder[(origin - 1) % 16]][0].z
        ):
            shoulder.reverse()

        def match(ids):
            centre = sum((data[i][0] for i in ids), Vector()) / 16

            def cost(start):
                return sum(
                    (
                        data[ids[(start + j) % 16]][0].y
                        - centre.y
                        - 0.04 * cos(tau * j / 16 - tau / 2)
                    )
                    ** 2
                    + (
                        data[ids[(start + j) % 16]][0].z
                        - centre.z
                        - 0.04 * sin(tau * j / 16 - tau / 2)
                    )
                    ** 2
                    for j in range(16)
                )

            start = min(range(16), key=cost)
            return ids[start:] + ids[:start]

        prev = match(shoulder)
        for i in prev:
            data[i] = (
                data[i][0],
                {"chest": 0.62, "shoulder." + side: 0.23, "upper_arm." + side: 0.15},
            )
        for x, z, ry, rz, upper, twist in [
            (128, 1336, 39, 42, 0.75, 0),
            (145, 1330, 40, 42, 0.95, 0),
            (173, 1320, 39, 40, 1, 0),
            (219, 1311, 36, 36, 1, 0),
            (270, 1305, 33, 34, 0.98, 0),
            (304, 1301, 31, 31, 0.86, 0),
            (322, 1299, 30, 29, 0.67, 0),
            (338, 1298, 29, 28, 0.48, 0),
            (352, 1297, 30, 29, 0.29, 0),
            (368, 1296, 31, 31, 0.12, 0),
            (395, 1295, 33, 32, 0, 0.05),
            (425, 1294, 31, 29, 0, 0.21),
            (463, 1293, 27, 25, 0, 0.5),
            (497, 1291, 24, 21, 0, 0.77),
            (525, 1289, 22, 18, 0, 0.92),
            (540, 1289, 21, 17, 0, 0.97),
            (549, 1289, 21, 16, 0, 1),
        ]:
            ring = []
            for j in range(16):
                angle = tau * j / 16 - tau / 2
                p = (
                    Vector((sign * x, -235 + ry * cos(angle), z + rz * sin(angle)))
                    * 0.001
                )
                w = {
                    "upper_arm." + side: upper,
                    "lower_arm." + side: 1 - upper - twist,
                    "lower_arm_twist." + side: twist,
                }
                if x <= 145:
                    w = {"upper_arm." + side: upper, "shoulder." + side: 1 - upper}
                ring.append(len(data))
                data.append((p, w))
            connect(faces, prev, ring)
            prev = ring
        connect(faces, prev, match(wrist))
    # Omit unused shoulder-patch interiors.
    used = sorted({i for f in faces for i in f})
    mapping = {v: i for i, v in enumerate(used)}
    return [data[i] for i in used], [tuple(mapping[i] for i in f) for f in faces]


def inspect(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    rim = [e for e in bm.edges if e.is_boundary]
    bad = [e for e in bm.edges if not e.is_boundary and not e.is_contiguous]
    from mathutils.bvhtree import BVHTree

    tree = BVHTree.FromBMesh(bm)
    bm.faces.ensure_lookup_table()
    hits = [
        (i, j)
        for i, j in tree.overlap(tree)
        if i < j and set(bm.faces[i].verts).isdisjoint(bm.faces[j].verts)
    ]
    assert not hits, hits[:3]
    assert len(rim) == 20 and all(v.co.z > 1.46 for e in rim for v in e.verts)
    assert not bad
    seen = {bm.verts[:][0]}
    stack = list(seen)
    for v in stack:
        for e in v.link_edges:
            u = e.other_vert(v)
            if u not in seen:
                seen.add(u)
                stack.append(u)
    assert len(seen) == len(bm.verts)
    bm.free()
    assert all(
        abs(sum(g.weight for g in v.groups) - 1) < 1e-4 for v in obj.data.vertices
    )
    return dict(
        vertices=len(obj.data.vertices),
        faces=len(obj.data.polygons),
        neckEdges=len(rim),
    )


def mannequin(data, faces, rig, collection):
    mesh = bpy.data.meshes.new(BASE)
    mesh.from_pydata([p for p, w in data], [], faces)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    obj = bpy.data.objects.new(BASE, mesh)
    collection.objects.link(obj)
    obj.modifiers.new("Body rig", "ARMATURE").object = rig
    for i, (_, weights) in enumerate(data):
        for name, w in weights.items():
            if w > 0:
                assert name in rig.data.bones, name
                g = obj.vertex_groups.get(name) or obj.vertex_groups.new(name=name)
                g.add([i], w, "REPLACE")
    # Keep the armpit fold close to the rib cage when the arm drops.
    # Spread the transition along the upper arm, keeping the elbow untouched.
    end, top, depth, strength = (
        (0.245, 1.365, 0.080, 0.90)
        if CLEARANCE
        else (0.240, 1.355, 0.068, 0.90)
        if REFINE_FOLD
        else (0.205, 1.34, 0.043, 0.85)
    )
    for v in mesh.vertices:
        x, _, z = v.co
        if 0.065 < abs(x) < end and 1.24 < z < top:
            upper = obj.vertex_groups["upper_arm." + ("L" if x > 0 else "R")]
            w = next((g.weight for g in v.groups if g.group == upper.index), 0)
            if w:
                d = (
                    w
                    * min(1, (end - abs(x)) / (end - 0.124))
                    * min(1, (top - z) / depth)
                    * strength
                )
                upper.add([v.index], w - d, "REPLACE")
                obj.vertex_groups["chest"].add([v.index], d, "ADD")
    clay = bpy.data.materials.new("Fitting clay")
    clay.diffuse_color = (0.17, 0.46, 0.63, 1)
    mesh.materials.append(clay)
    for p in mesh.polygons:
        p.use_smooth = True
    return obj


PIECES = {
    "Body": {**GARMENTS, 3: "Visible skin", 4: "Legs and stockings"},
    SKIRT: {0: "Outer skirt", 1: "Lining"},
}


def primitive(src, node, slot):
    mesh = next(n["mesh"] for n in src.doc["nodes"] if n["name"] == node)
    return src.doc["meshes"][mesh]["primitives"][slot]


def split(original, slot, label, collection):
    obj = original.copy()
    obj.data = original.data.copy()
    obj.name = label
    collection.objects.link(obj)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.delete(
        bm, geom=[f for f in bm.faces if f.material_index != slot], context="FACES"
    )
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return obj


def mapping(src, part, obj):
    mesh = obj.data
    indices = src.read(part["indices"], "H")
    assert len(mesh.polygons) * 3 == len(indices)
    ids = sorted({i for (i,) in indices})
    assert len(ids) == len(mesh.vertices)
    assert all(
        ids[v] == i[0] for v, i in zip((l.vertex_index for l in mesh.loops), indices)
    )
    return ids, indices


def reshape(o):
    """Refine only the fitting mesh. Keep the shipped armature and garment indices."""
    from math import exp

    bm = bmesh.new()
    bm.from_mesh(o.data)

    # Preserve fingers, toe patches and the open neck seam.
    def selected(v):
        x, y, z = v.co
        return 0.173 < z < 1.411 and abs(x) < 0.539

    tris = [
        f for f in bm.faces if len(f.verts) == 3 and all(selected(v) for v in f.verts)
    ]
    bmesh.ops.join_triangles(
        bm, faces=tris, angle_face_threshold=0.48, angle_shape_threshold=0.85
    )
    edges = [e for e in bm.edges if all(selected(v) for v in e.verts)]
    bmesh.ops.subdivide_edges(bm, edges=edges, cuts=1, use_grid_fill=True)
    region = [v for v in bm.verts if selected(v)]
    for _ in range(5):
        bm.normal_update()
        edits = {}
        for v in region:
            neighbors = [e.other_vert(v) for e in v.link_edges]
            mean = sum((u.co for u in neighbors), Vector()) / len(neighbors)
            shift = mean - v.co
            edits[v] = v.co + 0.43 * shift - 0.22 * shift.dot(v.normal) * v.normal
        for v, p in edits.items():
            v.co = p
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    o.modifiers[0].use_deform_preserve_volume = True
    # Redistribute the old chest/arm share across the shoulder, then restore
    # the missing deltoid volume with a separate pose-driven key per side.
    deltas = {"L": {}, "R": {}}
    for v in o.data.vertices:
        x, y, z = v.co
        a = abs(x)
        side = "L" if x > 0 else "R"
        if 0.065 < a < 0.27 and z > 1.23:
            upper = o.vertex_groups["upper_arm." + side]
            chest = o.vertex_groups["chest"]
            w = {g.group: g.weight for g in v.groups}
            t = w.get(chest.index, 0) + w.get(upper.index, 0)
            if t:
                u = min(1, max(0, (a - 0.063) / 0.110))
                k = u * u * (3 - 2 * u)
                upper.add([v.index], t * k, "REPLACE")
                deltas[side][v.index] = (
                    0.036
                    * exp(-(((a - 0.158) / 0.080) ** 2))
                    * min(1, max(0, (a - 0.084) / 0.057))
                    * (0.5 + 0.5 * min(1, max(0, (1.37 - z) / 0.055)))
                )
                chest.add([v.index], t * (1 - k), "REPLACE")
        # Ease knee, ankle and wrist transitions without touching palms or shoes.
        if 0.154 < z < 0.74:
            boost = 0.071 * exp(-(((z - 0.554) / 0.052) ** 2)) + 0.10 * exp(
                -(((z - 0.238) / 0.073) ** 2)
            ) * min(1, (z - 0.154) / 0.045)
            v.co.x += (
                x
                - (
                    0.003
                    + (1 if x > 0 else -1)
                    * (0.08 + 0.014 * min(1, max(0, (0.565 - z) / 0.38)))
                )
            ) * boost
        if 0.418 < a < 0.558 and z > 1.20:
            boost = (
                0.08 * exp(-(((a - 0.505) / 0.045) ** 2)) * min(1, (0.558 - a) / 0.023)
            )
            v.co.y += (y + 0.235) * boost
            v.co.z += (z - 1.291) * boost
        if 0.75 < z < 1.15 and a < 0.16:
            v.co.y += (
                0.011
                * exp(-(((z - 0.905) / 0.068) ** 2))
                * min(1, max(0, (y + 0.262) / 0.061))
            )
    for f in o.data.polygons:
        f.use_smooth = True
    o.shape_key_add(name="Basis")
    for side, rows in deltas.items():
        key = o.shape_key_add(name="Deltoid." + side, from_mix=False)
        for i, dz in rows.items():
            key.data[i].co.z += dz
        driver = key.driver_add("value").driver
        var = driver.variables.new()
        var.type = "TRANSFORMS"
        var.name = "swing"
        target = var.targets[0]
        target.id = o.find_armature()
        target.bone_target = "upper_arm." + side
        target.transform_type = "ROT_X"
        target.rotation_mode = "SWING_TWIST_Y"
        target.transform_space = "LOCAL_SPACE"
        driver.expression = "smoothstep(0,1,-swing)"


def arm_width(mesh):
    # Intersect the posed outer arm silhouette with a horizontal plane.
    for sign in (1, -1):
        points = []
        for e in mesh.edges:
            a, b = [mesh.vertices[i].co for i in e.vertices]
            if (a.z < 1.26) == (b.z < 1.26):
                continue
            x = sign * (a.x + (b.x - a.x) * (1.26 - a.z) / (b.z - a.z))
            if x > 0.098:
                points.append(x)
        print("width", sign, (max(points) - min(points)) * 1000)
        assert 0.055 < max(points) - min(points) < 0.079


def correction(rig, side, label, bone):
    # Local additive rotation leaves the original animation channels intact.
    helper = bpy.data.objects.new(label + " clearance." + side, None)
    bpy.context.scene.collection.objects.link(helper)
    helper.empty_display_size = 0.01
    helper.hide_render = True
    helper.hide_select = True
    driver = helper.driver_add("rotation_euler", 0).driver
    c = rig.pose.bones[bone + "." + side].constraints.new("COPY_ROTATION")
    c.name = helper.name
    c.target = helper
    c.owner_space = "LOCAL"
    c.target_space = "WORLD"
    c.mix_mode = "BEFORE"
    return driver


def carrying_angle(o, side, angle):
    from math import radians

    rig = o.find_armature()
    driver = correction(rig, side, "Elbow", "lower_arm")
    var = driver.variables.new()
    var.type = "TRANSFORMS"
    var.name = "swing"
    target = var.targets[0]
    target.id = rig
    target.bone_target = "upper_arm." + side
    target.transform_type = "ROT_X"
    target.rotation_mode = "SWING_TWIST_Y"
    target.transform_space = "LOCAL_SPACE"
    driver.expression = f"{radians(angle)}*smoothstep(1.15,1.32,-swing)"
    if not DRESSED:
        return
    driver.expression = "0.20*smoothstep(0.96,1.215,-swing)"
    # Read the raw quaternion, not the constrained matrix. The local arm
    # direction is +Y, so -2*(wx+yz) is its downward component.
    driver = correction(rig, side, "Shoulder", "upper_arm")
    assert rig.pose.bones["upper_arm." + side].rotation_mode == "QUATERNION"
    for idx, name in enumerate("wxyz"):
        var = driver.variables.new()
        var.name = name
        var.type = "SINGLE_PROP"
        var.targets[0].id = rig
        var.targets[
            0
        ].data_path = f'pose.bones["upper_arm.{side}"].rotation_quaternion[{idx}]'
    driver.expression = "0.16*smoothstep(0.99,1.38,asin(clamp(-2*(w*x+y*z),-1,1)))"


def round_front():
    """Roll the leading edge under using one smooth field across both materials."""
    def smooth(t):
        t = min(1, max(0, t))
        return t * t * (3 - 2 * t)

    for label in PIECES[SKIRT].values():
        mesh = bpy.data.objects[label].data
        for v in mesh.vertices:
            x, y, z = v.co
            # Leave side pleats and the waist fixed. The lowest lace turns
            # further inward than the binding, following the knee in profile.
            front = smooth((-y - 0.46) / 0.12)
            center = smooth(1 - abs(x) / 0.19)
            turn = smooth((0.32 - z) / 0.15)
            v.co.y += 0.034 * center * front * turn
        mesh.update()


def create():
    path = master(VERSION)
    if path.exists():
        raise FileExistsError(path)
    if ROUND_HEM:
        parent = VERSIONS[VERSIONS.index(VERSION) - 1]
        bpy.ops.wm.open_mainfile(filepath=str(master(parent)), load_ui=False)
        if VERSION in PASSES:
            import_module(PASSES[VERSION]).fit()
        elif TAIL:
            import whale_tail_clearance

            whale_tail_clearance.fit()
        elif PLEAT:
            import whale_pleat

            whale_pleat.fit(Portrait(SOURCE).extras["liningAnchors"])
        elif DRAPE:
            import whale_drape

            whale_drape.sculpt()
        elif BELT:
            import whale_belt

            whale_belt.fit()
        else:
            round_front()
        path.parent.mkdir(exist_ok=True, parents=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(path))
        return
    bpy.ops.wm.open_mainfile(filepath=str(master(SOURCE)), load_ui=False)
    data, faces = assemble()
    src = Portrait(SOURCE)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(
        filepath=str(OUT / SOURCE / f"whale-{SOURCE}.glb"), import_pack_images=True
    )
    scene = bpy.context.scene
    scene["parent_digest"] = src.digest

    def group(name):
        col = bpy.data.collections.new(name)
        scene.collection.children.link(col)
        return col

    rig = bpy.data.objects["Body"].find_armature()
    base = mannequin(data, faces, rig, group("01 Fitting body"))
    if RESHAPE:
        reshape(base)
    print(inspect(base))
    if CLEARANCE:
        for side in "LR":
            carrying_angle(base, side, 3.6)
    base.hide_render = True
    base.hide_set(True)
    wardrobe = group("02 Wardrobe")
    skin = group("03 Visible skin")
    for node, labels in PIECES.items():
        original = bpy.data.objects[node]
        for slot, label in labels.items():
            obj = split(
                original,
                slot,
                label,
                skin if node == "Body" and slot in (3, 4) else wardrobe,
            )
            part = primitive(src, node, slot)
            ids, _ = mapping(src, part, obj)
            points = src.read(part["attributes"]["POSITION"], "3f")
            rest = obj.data.attributes.new("source_rest", "FLOAT_VECTOR", "POINT")
            for v, i in zip(obj.data.vertices, ids):
                rest.data[v.index].vector = v.co
                x, y, z = points[i]
                assert (v.co - Vector((x, -z, y))).length < 1e-4, (
                    label,
                    v.index,
                    v.co,
                    points[i],
                )
        bpy.data.objects.remove(original, do_unlink=True)
    if CONTACTS:
        import whale_contacts

        whale_contacts.correct(base)
    bpy.ops.object.select_all(action="DESELECT")
    path.parent.mkdir(exist_ok=True, parents=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(path))


def transfer(src):
    from whale_silhouette import wardrobe_offset
    from whale_tailor import rotate_normals

    edits = {}
    for node, labels in PIECES.items():
        for slot, label in labels.items():
            obj = bpy.data.objects[label]
            assert obj.find_armature() == bpy.data.objects[BASE].find_armature()
            correction = wardrobe_offset(obj)
            assert obj.matrix_basis.is_identity and (
                not obj.data.shape_keys or (CONTACTS and label == "Legs and stockings")
                or (DRAPE and node == SKIRT) or correction is not None
            ), label
            part = primitive(src, node, slot)
            ids, indices = mapping(src, part, obj)
            attr = part["attributes"]
            points = src.read(attr["POSITION"], "3f")
            updated = points.copy()
            count = 0
            for v, i in zip(obj.data.vertices, ids):
                delta = v.co - obj.data.attributes["source_rest"].data[v.index].vector
                if correction is not None:
                    delta += correction[v.index]
                if delta.length > 1e-7:
                    updated[i] = tuple(
                        Vector(points[i]) + Vector((delta.x, delta.z, -delta.y))
                    )
                    count += 1
            if count:
                normals = src.read(attr["NORMAL"], "3f")
                rotate_normals(points, updated, indices, normals)
                src.replace(attr["POSITION"], "3f", updated)
                src.replace(attr["NORMAL"], "3f", normals)
                edits[label] = count
    return edits


def body_intersections(mesh):
    from mathutils.bvhtree import BVHTree

    faces = [p.vertices[:] for p in mesh.polygons]
    tree = BVHTree.FromPolygons([v.co for v in mesh.vertices], faces)
    return [
        (i, j)
        for i, j in tree.overlap(tree)
        if i < j and set(faces[i]).isdisjoint(faces[j])
    ]


def check_clips(o):
    from whale_drape import APRON, preview_weights

    skirt_keys = bpy.data.objects["Outer skirt"].data.shape_keys
    apron = skirt_keys and skirt_keys.key_blocks.get(APRON)
    if apron:
        amount = apron.value
    # Detect accidental activation on the authored actions before clearing animation.
    rig = o.find_armature()
    anim = rig.animation_data
    slot = anim.action_slot.identifier
    anim.use_nla = False
    o.hide_set(False)
    controls = [bpy.data.objects["Elbow clearance." + s] for s in "LR"]
    if DRESSED:
        controls.extend(bpy.data.objects["Shoulder clearance." + s] for s in "LR")
    samples = 0
    checked = set()
    skirt_gaps = []
    for action in bpy.data.actions:
        if slot not in action.slots.keys():
            continue
        anim.action = action
        anim.action_slot = action.slots[slot]
        start, end = action.frame_range
        for frame in [*range(int(start), int(end) + 1, 4), end]:
            if apron:
                preview_weights(action.name, frame, amount)
            bpy.context.scene.frame_set(int(frame), subframe=frame - int(frame))
            if CONTACTS and action.name in {"idle", "bow", "wave", "sitSeiza"}:
                posed = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
                collisions = body_intersections(posed)
                assert not collisions, (action.name, frame, len(collisions))
            if DRESSED and action.name in {"idle", "bow", "wave", "sitSeiza"}:
                skirt_gaps.append(skirt_clearance())
            assert all(abs(c.rotation_euler.x) < 1e-6 for c in controls), (
                action.name,
                frame,
            )
            samples += 1
        if RESHAPE and action.name in {"idle", "bow", "wave", "sitSeiza"}:
            # Keep existing finger and kneeling contacts visible separately
            # from the controlled arm sweep and garment intersection checks.
            middle = (start + end) / 2
            bpy.context.scene.frame_set(int(middle), subframe=middle - int(middle))
            mesh = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            hits = body_intersections(mesh)
            print("midpoint body contacts", action.name, len(hits))
            for i, j in hits:
                for index in (i, j):
                    p = o.data.polygons[index].center
                    assert not (p.z > 1.22 and 0.065 < abs(p.x) < 0.31), (
                        action.name,
                        i,
                        j,
                    )
        checked.add(action.name)
    if apron:
        preview_weights("idle", 0, amount)
    print("neutral correction", len(checked), "actions", samples, "samples")
    assert {"idle", "bow", "wave", "sitSeiza"} <= checked
    if DRESSED:
        print("skirt samples", len(skirt_gaps), "min vertex gap mm", min(skirt_gaps))


def skirt_clearance():
    from mathutils.bvhtree import BVHTree

    graph = bpy.context.evaluated_depsgraph_get()

    def surface(name, threshold=None):
        obj = bpy.data.objects[name]
        evaluated = obj.evaluated_get(graph)
        mesh = evaluated.data
        assert len(mesh.polygons) == len(obj.data.polygons)
        # Select in the rest pose so bent arms never leave the sample.
        faces = [
            f.vertices[:]
            for f in mesh.polygons
            if threshold is None or abs(obj.data.polygons[f.index].center.x) > threshold
        ]
        assert faces, name
        verts = [evaluated.matrix_world @ v.co for v in mesh.vertices]
        return BVHTree.FromPolygons(verts, faces), verts, faces

    skirt = surface("Outer skirt")[0]
    hand_gap = None
    for name, x in [
        ("Visible skin", 0.55),
        ("Bodice and sleeves", 0.34),
        ("Cuff trim", 0.34),
    ]:
        tree, verts, faces = surface(name, x)
        contacts = tree.overlap(skirt)
        assert not contacts, (name, len(contacts))
        if name == "Visible skin":
            hand_gap = min(
                skirt.find_nearest(verts[i])[3] for i in {i for f in faces for i in f}
            )
    return hand_gap * 1000


def check_drop(o):
    # Isolated stress poses on the in-memory probe only, never saved.
    from mathutils import Matrix
    from math import radians

    rig = o.find_armature()
    rig.animation_data_clear()
    for pb in rig.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    o.hide_set(False)
    bpy.context.view_layer.update()
    limit = 77 if DRESSED else 76 if CLEARANCE else 72 if REFINE_FOLD else 65
    poses = [(a, a) for a in [*range(0, 61, 5), *range(61, 78)]]
    if RESHAPE:
        poses.append((54, 54))
    if CLEARANCE:
        poses.extend([(75, 0), (0, 75), (75, 45), (45, 75), (0, 0)])
    if DRESSED:
        poses.extend([(77, 0), (0, 77), (77, 55), (55, 77), (0, 0)])
    for left, right in poses:
        deg = max(left, right)
        for side, sign in [("L", 1), ("R", -1)]:
            pb = rig.pose.bones["upper_arm." + side]
            h = pb.bone.head_local
            pb.matrix = (
                Matrix.Translation(h)
                @ Matrix.Rotation(radians(left if sign == 1 else -right), 4, "Y")
                @ Matrix.Translation(-h)
                @ pb.bone.matrix_local
            )
        bpy.context.view_layer.update()
        ob = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mm = ob.data
        if RESHAPE and left == right == 54:
            arm_width(mm)
        if RESHAPE:
            for side, a in zip("LR", (left, right)):
                key = o.data.shape_keys.key_blocks["Deltoid." + side]
                if a == 0:
                    assert key.value < 1e-5
                if a >= 54:
                    assert key.value > 0.95
        hits = body_intersections(mm)
        print("drop", left, right, "intersections", len(hits))
        if DRESSED:
            gap = skirt_clearance()
            print("hand vertex gap mm", round(gap, 2))
            for side, a in zip("LR", (left, right)):
                elbow = bpy.data.objects["Elbow clearance." + side].rotation_euler.x
                shoulder = bpy.data.objects[
                    "Shoulder clearance." + side
                ].rotation_euler.x
                assert 0 <= elbow <= 0.201 and 0 <= shoulder <= 0.161
                if a <= 54:
                    assert max(elbow, shoulder) < 1e-6
                if a == 77:
                    assert elbow > 0.18 and shoulder > 0.15
        elif CLEARANCE:
            for side, a in zip("LR", (left, right)):
                angle = bpy.data.objects["Elbow clearance." + side].rotation_euler.x
                assert 0 <= angle <= radians(3.61)
                if a <= 65:
                    assert angle < 1e-6
                if a == 75:
                    assert angle > radians(3.4)
        if deg <= limit:
            assert not hits, (deg, hits[:3])


def candidate(probe=False):
    bpy.ops.wm.open_mainfile(filepath=str(master(VERSION)), load_ui=False)
    src = Portrait(SOURCE)
    assert bpy.context.scene["parent_digest"] == src.digest
    body = inspect(bpy.data.objects[BASE])
    if probe:
        before = transfer(Portrait(SOURCE)) if ROUND_HEM else {}
        if ROUND_HEM:
            assert before["Outer skirt"] > 0 and before["Lining"] > 0
        # Vertex zero is on the front panel and already edited in V31.
        # Exercise an untouched point so this must add exactly one edit.
        from whale_silhouette import wardrobe_offset

        skirt = bpy.data.objects["Outer skirt"]
        rest = skirt.data.attributes["source_rest"].data
        offsets = wardrobe_offset(skirt)
        vertex = next(v for v in skirt.data.vertices
                      if (v.co - rest[v.index].vector).length <= 1e-7
                      and (offsets is None or offsets[v.index].length == 0))
        vertex.co.x += 0.001
        test = transfer(src)
        assert test.pop("Outer skirt") == before.get("Outer skirt", 0) + 1
        if ROUND_HEM:
            assert test.pop("Lining") == before["Lining"]
        if CONTACTS:
            assert test.pop("Visible skin") > 0
            from whale_contacts import INNER, EDGE

            legs = bpy.data.objects["Legs and stockings"].data
            profile = legs.attributes.get("V44 contour offset")
            shaped = {v.index for v in legs.vertices if profile and profile.data[v.index].vector.length > 1e-7}
            if legs.shape_keys.key_blocks.get("V54 Lower leg contour"):
                from whale_drape import offsets as key_offsets

                lower = key_offsets(legs.shape_keys.key_blocks["V54 Lower leg contour"])
                shaped.update(i for i, delta in enumerate(lower) if delta.length > 1e-7)
            waist = set(INNER + EDGE)
            assert shaped.isdisjoint(waist)
            assert test.pop("Legs and stockings") == len(waist) + len(shaped)
        # Later passes may already contain garment edits. Moving one skirt
        # vertex must leave the rest of the authored wardrobe unchanged.
        assert test == {name: count for name, count in before.items()
                        if name not in ("Outer skirt", "Lining", "Visible skin", "Legs and stockings")}
        print("isolated edit passed")
        if CLEARANCE:
            check_clips(bpy.data.objects[BASE])
        check_drop(bpy.data.objects[BASE])
        return
    edits = transfer(src)
    if CONTACTS:
        import whale_contacts

        whale_contacts.bake(src, mapping)
    if BELT:
        import whale_belt

        band = whale_belt.bake(src, primitive(src, SKIRT, 0), mapping)
    if DRAPE:
        import whale_drape

        whale_drape.bake(src, mapping)
    if TAIL:
        import whale_tail_clearance

        whale_tail_clearance.bake(src)
    passes = {}
    for version, module in PASSES.items():
        if VERSION not in PASSES:
            break
        stage = import_module(module)
        stage.bake(src)
        passes[version] = stage
        if version == VERSION:
            break

    def verify(obj):
        check = whale_belt.validate_band(band) if BELT else None
        result = whale_contacts.verify(obj, check)
        if DRAPE:
            result["drape"] = whale_drape.verify_transition()
        if PLEAT:
            import whale_pleat

            result["pleat"] = whale_pleat.verify(src.extras["liningAnchors"])
        if TAIL:
            result["tail"] = whale_tail_clearance.verify()
        for version, stage in passes.items():
            options = passes["v55"].CHECKS.get(version, {}) if "v55" in passes else {}
            if version == "v49" and "v54" in passes:
                options = {"head_scale": passes["v54"].SIZE}
            result[version] = stage.verify(**options)
        return result

    src.extras["wardrobe"] = {
        name: list(parts.values()) for name, parts in PIECES.items()
    }
    src.save(
        VERSION,
        dict(fittingBody=body, source=src.digest, edits=edits),
        validate_body=verify if CONTACTS else None,
    )


if __name__ == "__main__":
    {"create": create, "candidate": candidate, "probe": lambda: candidate(True)}[
        sys.argv[-1]
    ]()
