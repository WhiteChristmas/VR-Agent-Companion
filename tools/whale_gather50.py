"""Gather both layers of the right side fold during the authored greeting."""

import struct
from math import sqrt

import bpy
from mathutils import Matrix, Vector
import numpy as np

from whale_acting import write_keys
from whale_contacts import append_float
from whale_drape import NODE, smooth, contact_query, separate_layers
from whale_gestures import space_turn
from whale_joints import weight_map
from whale_tailor import rotate_normals
from whale_tracks import rotation_curves

CLIP = "tailGreeting"
KEY = "GreetingFold"
REACH = Vector((-0.032, -0.004, 0.074))
TRACKS = ("upper_arm.R", "lower_arm.R", "hand.R")


def amount(t):
    # The fingers curl first. The gripped point follows the hand until
    # the wrist relaxes, then eases back as the fingers open.
    return float(smooth((t - 0.35) / 0.125) * smooth((0.65 - t) / 0.105))


def carry(arm, shift, *, aim=None):
    """Two-link reach in armature space. Keep the palm facing the fold."""
    upper, fore, wrist = [arm.pose.bones[k] for k in TRACKS]
    a = fore.head - upper.head
    b = wrist.head - fore.head
    line = a + b + shift
    d = line.length
    axis = line.normalized()
    along = (d * d + a.length_squared - b.length_squared) / (2 * d)
    direction = a if aim is None else aim - upper.head
    pole = (direction - axis * axis.dot(direction)).normalized()
    assert abs(along) < a.length
    elbow = along * axis + sqrt(a.length_squared - along**2) * pole
    first, second = a.rotation_difference(elbow), b.rotation_difference(line - elbow)
    return (
        space_turn(upper, first),
        space_turn(fore, first.inverted() @ second),
        space_turn(wrist, second.inverted()),
    )


def drape(xyz):
    # Use one field for both fabric surfaces, duplicated seams and trim.
    x, y, z = xyz.T
    angle = np.arctan2(0.041 - x, -0.004 - y)
    spread = smooth((0.88 - z) / 0.56)
    fold = smooth((angle - 0.33 + 0.31 * spread) / 0.40) * smooth((1.55 + 0.33 * spread - angle) / 0.31)
    fall = smooth((1.078 - z) / 0.250)
    keep = fold * fall
    offset = keep[:, None] * (np.array(REACH) + [0.0065, 0, -0.0005])
    ridge = keep * smooth((0.835 - angle) / 0.132) * smooth((z - 0.64) / 0.105)
    offset += ridge[:, None] * np.array([-0.002, -0.004, 0.0025])
    offset[:, 0] -= 0.009 * spread * keep
    offset[:, 2] += 0.030 * spread * keep
    return offset


def garment_poses(arm):
    from whale_silhouette import wardrobe_offset

    parts = [bpy.data.objects[n] for n in ("Outer skirt", "Lining")]
    basis, tris, indices, weights = [], [], [], []
    names = [b.name for b in arm.pose.bones]
    offset = 0
    for obj in parts:
        rest = np.array([v.co[:] for v in obj.data.vertices])
        shorten = wardrobe_offset(obj)
        if shorten:
            rest += np.array(shorten)
        basis.append(rest)
        tris.append(np.array([p.vertices[:] for p in obj.data.polygons]) + offset)
        offset += len(rest)
        for v in obj.data.vertices:
            w = weight_map(obj, v)
            assert 0 < len(w) <= 4
            indices.append([names.index(n) for n in w] + [0] * (4 - len(w)))
            weights.append(list(w.values()) + [0.0] * (4 - len(w)))
    indices = np.array(indices)
    weights = np.array(weights)
    rest = np.concatenate(basis)
    faces = np.concatenate(tris)
    dots, contacts = contact_query(rest, faces)
    scene = bpy.context.scene

    def pose(t):
        scene.frame_set(int(t), subframe=float(t % 1))
        bones = np.array([np.array(b.matrix @ b.bone.matrix_local.inverted())[:3] for b in arm.pose.bones])
        m = np.einsum("ij,ijkl->ikl", weights, bones[indices])
        mat = m[:, :, :3]
        points = np.einsum("ijk,ik->ij", mat, rest) + m[:, :, 3]
        return points, mat

    return parts, basis, faces, dots, contacts, pose


def sculpt(arm, times):
    parts, basis, faces, dots, contacts, pose = garment_poses(arm)
    mid, grip = pose(times[-1] * 0.5)
    target = np.linalg.solve(grip, drape(mid)[:, :, None])[:, :, 0]
    delta = target.copy()
    # Factor the skinned correction back through each pose. Resolve the trim
    # first and give the two layers priority on the final pass.
    frame_weights = [amount(t / times[-1]) for t in times]
    samples = []
    # Leave the strongest grip samples until last.
    for t in sorted(np.arange(21, 41.5, 0.5), key=lambda frame: np.interp(frame, times, frame_weights)):
        amp = float(np.interp(t, times, frame_weights))
        if amp < 0.006:
            continue
        posed, m = pose(t)
        samples.append((posed, m * amp, contacts(posed), amp))
    inner = (faces >= len(basis[0])).all(axis=1)
    for step in range(4):
        counts = []
        for posed, m, base, amp in samples:
            for it in range(6):
                fixed = posed + np.einsum("ijk,ik->ij", m, delta)
                pairs = sorted(contacts(fixed) - base)
                if step >= 3:
                    pairs = [(i, j) for i, j in pairs if inner[i] != inner[j]]
                if not it:
                    counts.append(len(pairs))
                if not pairs:
                    break
                move = separate_layers(faces, dots, posed, fixed, pairs, margin=0.000025, require_axis=False)
                affected = np.flatnonzero(move.any(axis=1))
                delta[affected] += (
                    min(1, 3 * amp) * np.linalg.solve(m[affected], move[affected, :, None])[:, :, 0]
                )
        peak = np.linalg.norm(delta - target, axis=1).max() * 1000
        assert peak < 6, ("excessive correction in mm", peak)
        if not max(counts):
            break
    start = 0
    for obj, rest in zip(parts, basis):
        shift = delta[start : start + len(rest)]
        key = obj.shape_key_add(name=KEY, from_mix=False)
        for i in np.flatnonzero(shift.any(axis=1)):
            key.data[int(i)].co += Vector(shift[i])
        key.value = 0
        start += len(rest)


def fit():
    import whale_seat50

    whale_seat50.fit()
    scene = bpy.context.scene
    arm = bpy.data.objects["Outer skirt"].find_armature()
    anim = arm.animation_data
    old = anim.action, anim.action_slot, anim.use_nla, scene.frame_current_final
    bases = [(b, b.matrix_basis.copy()) for b in arm.pose.bones]
    try:
        anim.use_nla = False
        action = anim.action = bpy.data.actions[CLIP]
        anim.action_slot = action.slots[old[1].identifier]
        for b, _ in bases:
            b.matrix_basis = Matrix.Identity(4)
        times = [k.co.x for k in rotation_curves(arm, action, TRACKS[0])[0].keyframe_points]
        rows = []
        for frame in times:
            scene.frame_set(int(frame), subframe=frame % 1)
            w = amount(frame / times[-1])
            # Close the small lateral gap that opens as the torso untwists.
            target = REACH + Vector(
                (
                    -0.0035 * w**2 + 0.004 * float(smooth((frame / times[-1] - 0.46) / 0.12)),
                    -0.0008 * w**2,
                    0.0014 * w**2,
                )
            )
            rows.append(
                carry(arm, target * w)
                if w
                else [arm.pose.bones[b].rotation_quaternion.copy() for b in TRACKS]
            )
        for i, name in enumerate(TRACKS):
            curves = rotation_curves(arm, action, name)
            assert all([k.co.x for k in fc.keyframe_points] == times for fc in curves)
            write_keys(curves, [r[i] for r in rows])
        sculpt(arm, times)
    finally:
        for b, m in bases:
            b.matrix_basis = m
        anim.action, anim.action_slot, anim.use_nla, frame = old
        scene.frame_set(int(frame), subframe=frame % 1)


def bake(src):
    from whale_wardrobe import mapping
    import whale_emotion50

    whale_emotion50.bake(src)
    doc = src.doc
    node = next(i for i, n in enumerate(doc["nodes"]) if n.get("name") == NODE)
    mesh = doc["meshes"][doc["nodes"][node]["mesh"]]
    assert mesh["extras"]["targetNames"] == ["SeatedDrape", "ApronEase"]
    mesh["extras"]["targetNames"].append(KEY)
    mesh["weights"].append(0.0)
    stats = {}

    def staged(index):
        view = doc["accessors"][index]["bufferView"]
        if view not in src.changes:
            return src.read(index, "3f")
        return list(struct.iter_unpack("<3f", src.changes[view]))

    for part, label in zip(mesh["primitives"], ("Outer skirt", "Lining"), strict=True):
        obj = bpy.data.objects[label]
        ids, indices = mapping(src, part, obj)
        key = obj.data.shape_keys.key_blocks[KEY]
        attrs = part["attributes"]
        rest, normals = staged(attrs["POSITION"]), staged(attrs["NORMAL"])
        delta = np.zeros((len(rest), 3))
        for i, dest in enumerate(ids):
            x, y, z = key.data[i].co - key.relative_key.data[i].co
            delta[dest] = x, z, -y
        updated = normals.copy()
        rotate_normals(rest, np.array(rest) + delta, indices, updated)
        part["targets"].append(
            {
                "POSITION": append_float(src, delta, "VEC3"),
                "NORMAL": append_float(src, np.subtract(updated, normals), "VEC3"),
            }
        )
        stats[label] = int(delta.any(axis=1).sum())
    target = {"node": node, "path": "weights"}
    (sit,) = [a for a in doc["animations"] if a["name"] == "sitSeiza"]
    (ch,) = [c for c in sit["channels"] if c["target"] == target]
    i = sit["samplers"][ch["sampler"]]["output"]
    view = doc["accessors"][i]["bufferView"]
    raw = src.changes.pop(view, None)
    data = np.frombuffer(raw, dtype="<f4") if raw else np.array(src.read(i, "f"))
    data = data.reshape(-1, 2)
    src.replace(i, "f", np.column_stack((data, np.zeros(len(data)))).reshape(-1, 1))
    (clip,) = [a for a in doc["animations"] if a["name"] == CLIP]
    clock = clip["samplers"][0]["input"]
    seconds = [t for (t,) in src.read(clock, "f")]
    values = np.array([(0.0, 0.0, amount(t / seconds[-1])) for t in seconds])
    out = append_float(src, values.reshape(-1, 1), "SCALAR")
    clip["channels"].append({"sampler": len(clip["samplers"]), "target": target})
    clip["samplers"].append({"input": clock, "output": out, "interpolation": "LINEAR"})
    src.extras["greetingFold"] = stats


def verify(*, lift_range=(98, 110), greeting_frames=32):
    from whale_pinch41 import greeting_pose
    from whale_pleat import OUTER
    import whale_emotion50

    with greeting_pose() as (scene, _, skirt, end):
        key = skirt.data.shape_keys.key_blocks[KEY]
        rest = np.array([v.co[:] for v in skirt.data.vertices])
        faces = np.array([f.vertices[:] for f in skirt.data.polygons])
        inner = (faces >= OUTER).all(axis=1)
        _, contacts = contact_query(rest, faces)

        def sample(mute):
            key.mute = mute
            bpy.context.view_layer.update()
            mesh = skirt.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            points = np.empty_like(rest, dtype=np.float32)
            mesh.vertices.foreach_get("co", points.ravel())
            assert points[:, 2].min() > 0
            return contacts(points), points

        for frame in (0.0, end):
            scene.frame_set(int(frame), subframe=frame % 1)
            assert key.value == 0
        peak = np.zeros(2)
        layers, added = [], []
        # Include the interpolation intervals before and after the nonzero keys.
        for frame in np.arange(0.0, end, 0.5):
            scene.frame_set(int(frame), subframe=frame % 1)
            if key.value == 0:
                continue
            before, x = sample(True)
            after, y = sample(False)
            extra = after - before
            added.append(len(extra))
            layers.append(sum(inner[i] != inner[j] for i, j in extra))
            lift = 1000 * (y[:, 2] - x[:, 2])
            peak = np.maximum(peak, [lift[:OUTER].max(), lift[OUTER:].max()])
        assert ((peak > lift_range[0]) & (peak < lift_range[1])).all(), peak
        assert max(layers) <= 3 and max(added) <= 4, (layers, added)
        report = dict(
            samples=len(added),
            liftMm=peak.round(2).tolist(),
            layerPeak=int(max(layers)),
            layerFrames=sum(bool(n) for n in layers),
            layerPairs=int(sum(layers)),
            addedPeak=max(added),
            addedPairs=sum(added),
        )
    return dict(greeting=report, emotion=whale_emotion50.verify(greeting_frames=greeting_frames))
