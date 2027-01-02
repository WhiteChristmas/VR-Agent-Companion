"""V47. Relax the lip corners in the head's bind space and speech shapes."""

from collections import Counter, defaultdict

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

from whale_face39 import SMILE, current, head_object, vertex_ranges

KEY = "V47 Mouth corners"
VOWELS = ("EA_aa", "EA_ih", "EA_ou", "EA_ee", "EA_oh")
LIPS = dict(vertex_ranges())["smile"]


def lip_faces(mesh):
    return [[i-LIPS.start for i in p.vertices] for p in mesh.polygons if p.vertices[0] in LIPS]


def brush(rest, faces, border):
    # Every triangle is split into separate corners for the glTF shading.
    # Measure adjacency on original physical points, never nearest neighbours
    # in a posed expression, where upper and lower lips can almost coincide.
    points, first, alias = np.unique(rest, axis=0, return_index=True, return_inverse=True)
    alias = alias.ravel()
    tris = alias[faces]
    edges = Counter(tuple(sorted((a, b))) for t in tris for a, b in zip(t, np.roll(t, 1)))
    assert len(points) == 305 and set(edges.values()) == {1, 2}
    boundary = {i for edge, count in edges.items() if count == 1 for i in edge}
    seam = {i for i, point in enumerate(points) if tuple(point) in border}
    opening = boundary-seam
    assert seam < boundary and len(seam) == 46 and len(opening) == 39
    linked = defaultdict(list)
    for (a, b), count in edges.items():
        for i, j in ((a, b), (b, a)):
            if i not in opening or count == 1:
                linked[i].append(j)

    # Smooth along the opening, not across it. Keep the attachment to the
    # cheek fixed, and retain the shape and depth of the lip centre.
    x, height, _ = points.T
    corner = np.exp(-((abs(x)-.014)/.005)**2-((height-1.452)/.005)**2)
    rate = np.full(len(points), .14)
    rate[list(opening)] = .04
    rate += (.39-rate)*corner
    rate[list(seam)] = 0

    averaging = np.zeros((len(points), len(points)))
    for i, others in linked.items():
        averaging[i, others] = 1/len(others)

    def apply(data):
        rows = np.asarray(data)
        values = rows[first]
        assert np.max(abs(rows-values[alias])) < 1e-6
        for _ in range(6):
            values = values+rate[:, None]*(averaging@values-values)
        return values[alias]

    return apply, np.isin(alias, list(seam))


def fit():
    obj = head_object()
    keys = obj.data.shape_keys.key_blocks
    assert KEY not in keys
    base = np.array([p.co[:] for p in keys[0].data])
    previous = keys[SMILE]
    old = np.array([previous.data[i].co[:] for i in LIPS])-base[LIPS]
    rest = base[LIPS]+old*(0 if previous.mute else previous.value)
    # The shared brush measures height on the second axis, in glTF order.
    cheek = base[dict(vertex_ranges())["cheek"]]
    relax, fixed = brush(rest[:, [0, 2, 1]], lip_faces(obj.data),
                         set(map(tuple, cheek[:, [0, 2, 1]])))
    updated = relax(rest)
    # Preserve a tiny opening at the commissures when the corners turn down.
    # The signed direction comes from each point's open vowel motion.
    x, _, z = rest.T
    lift = np.array([keys["EA_aa"].data[i].co[:] for i in LIPS])-base[LIPS]
    clearance = .045*np.exp(-((abs(x)-.014)/.0031)**2-((z-1.452)/.0029)**2)
    clearance[fixed] = 0
    updated[:, 2] += clearance*relax(lift)[:, 2]
    assert np.array_equal(updated[fixed], rest[fixed])
    key = obj.shape_key_add(name=KEY, from_mix=False)
    for i, offset in zip(LIPS, updated-rest, strict=True):
        key.data[i].co += Vector(offset)
    key.value = 1


def align_normals(rest, updated, faces, normals, fixed):
    # Rotate the authored normals by the common surface change, not by
    # each disconnected triangle. Preserve all authored splits and seam normals.
    _, alias = np.unique(rest, axis=0, return_inverse=True)
    alias = alias.ravel()

    def accumulated(points):
        a, b, c = np.array(points)[faces.T]
        cross = np.cross(b-a, c-a)
        sums = np.zeros((alias.max()+1, 3))
        for ids in faces.T:
            np.add.at(sums, alias[ids], cross)
        return sums

    before, after = accumulated(rest), accumulated(updated)
    for i, vertex in enumerate(alias):
        if fixed[i]:
            continue
        a, b = Vector(before[vertex]), Vector(after[vertex])
        if min(a.length, b.length) > 1e-10:
            normals[i] = tuple((a.rotation_difference(b)@Vector(normals[i])).normalized())


def bake(src):
    obj = head_object()
    keys = obj.data.shape_keys.key_blocks
    key = keys[KEY]
    weight = 0 if key.mute else key.value
    assert 0 <= weight <= 1
    if weight == 0:
        return
    node = next(n for n in src.doc["nodes"] if n["name"] == "Head")
    mesh = src.doc["meshes"][node["mesh"]]
    part = mesh["primitives"][4]
    attrs = part["attributes"]
    rest = current(src, attrs["POSITION"])
    indices = src.read(part["indices"], "H")
    faces = np.array(indices).reshape(-1, 3)
    cheek = mesh["primitives"][0]["attributes"]["POSITION"]
    relax, fixed = brush(np.array(rest), faces, set(src.read(cheek, "3f")))
    shift = np.array([(key.data[i].co-keys[0].data[i].co)[:] for i in LIPS])*weight
    assert not shift[fixed].any()
    updated = (rest+shift[:, [0, 2, 1]]*[1, 1, -1]).tolist()
    normals = current(src, attrs["NORMAL"])
    align_normals(rest, updated, faces, normals, fixed)
    src.replace(attrs["POSITION"], "3f", updated)
    src.replace(attrs["NORMAL"], "3f", normals)
    # Compose with the staged V45 lip corrections. Do not write the eye,
    # blink, tooth or tongue channels, nor any action or speech weights.
    changed = []
    for name, target in zip(mesh["extras"]["targetNames"], part["targets"], strict=True):
        if name not in VOWELS and not name.endswith("_mouth"):
            continue
        index = target["POSITION"]
        before = np.array(current(src, index))
        after = before+weight*(relax(before)-before)
        assert np.array_equal(before[fixed], after[fixed])
        src.replace(index, "3f", after)
        changed.append(name)
    src.extras["lips47"] = dict(weight=weight, shapes=changed,
                                maxMm=round(float(np.max(np.linalg.norm(shift, axis=1)))*1000, 3))


def lip_sampler():
    obj = head_object()
    keys = obj.data.shape_keys.key_blocks
    assert len(keys) == 24
    faces = lip_faces(obj.data)
    rest = np.array([keys[0].data[i].co[:] for i in LIPS])
    adjacent = [set(map(tuple, triangle)) for triangle in np.round(rest[faces], 6)]
    deltas = {k.name: np.array([k.data[i].co[:] for i in LIPS])-rest for k in list(keys)[1:]}

    def pairs(weights):
        points = rest.copy()
        for name, value in weights.items():
            if value:
                points += deltas[name]*value
        tree = BVHTree.FromPolygons(points.tolist(), faces, all_triangles=True)
        return sum(1 for i, j in tree.overlap(tree) if i < j and adjacent[i].isdisjoint(adjacent[j]))

    return keys, pairs


def verify(*, greeting_frames=32):
    from check_whale_face39 import poses

    keys, pairs = lip_sampler()
    samples, hits = Counter(), Counter()
    for group, weights in poses(keys):
        samples[group] += 1
        count = pairs(weights)
        if count:
            hits[group] += 1
    peak = {v: max(pairs({v: a/10, "EA_happy_mouth": b/10}) for a in range(11) for b in range(11))
            for v in VOWELS}
    # Also check the authored combinations and halfway points, including
    # blinkLevel and jawLevel. Pure eye rotations have no lip curves.
    clips = frames = 0
    action_hits = Counter()
    for action in bpy.data.actions:
        for bag in action.layers[0].strips[0].channelbags:
            if not bag.fcurves.find('key_blocks["EA_aa"].value'):
                continue
            curves = {k.name: bag.fcurves.find(k.path_from_id("value")) for k in list(keys)[1:]}
            times = [k.co.x for k in curves["EA_aa"].keyframe_points]
            clips += 1
            for t in times+[(a+b)/2 for a, b in zip(times, times[1:])]:
                frames += 1
                if pairs({k: fc.evaluate(t) for k, fc in curves.items()}):
                    action_hits[action.name] += 1
    assert samples["tailGreeting"] == greeting_frames
    assert clips >= 44 and sum(samples.values()) == 841 + greeting_frames
    return dict(samples=sum(samples.values()), contacts=dict(hits), vowelGridPeak=peak,
                clips=clips, frames=frames, actionContacts=dict(action_hits))
