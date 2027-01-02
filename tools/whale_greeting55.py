"""V55. Carry the pinched point upwards, let the hem fall and stagger the shoes."""

import json
from math import pi, sin

import bpy
import numpy as np
from mathutils import Matrix, Vector
from whale_acting import write_keys
from whale_balance import BONES, translation
from whale_drape import smooth
from whale_gather50 import CLIP, KEY, TRACKS, amount, carry, garment_poses
from whale_poise40 import leg
from whale_tracks import rotation_curves
from whale_upper_rig import ease, turn

STEP = Vector((0.040, 0.128, 0))
TOE = 10
DIP = 0.016
SUBDIVISIONS = 4
CHECKS = {
    "v40": {"step": STEP, "toe": TOE},
    "v47": {"greeting_frames": 125},
    "v50": {"lift_range": (184, 187), "greeting_frames": 125},
    "v54": {"greeting_range": (914, 918)},
}
GRIP = Vector((0.046, -0.113, 0.082))


def pose(rig, t, strength):
    bones = rig.data.bones
    phase = min(t, 1 - t)
    weight = ease(phase / 0.32)
    travel = ease((phase - 0.095) / 0.225)
    step = travel * STEP + Vector((0, 0, 0.023 * sin(pi * travel)))
    shift = Vector((0.041, -0.004, -0.012)) * weight - Vector((0, 0, DIP * travel))
    local = bones["hips"].matrix_local.to_quaternion().inverted()
    cloth_origin = local @ shift
    shift.x = STEP.x * weight
    pelvis = turn("Z", 8 * weight) @ turn("Y", weight)
    result = leg(bones, "L", pelvis, shift, Vector())
    result.update(leg(bones, "R", pelvis, shift, step))
    # Turn in the air and plant the whole sole. The opposite foot stays put.
    bind = bones["foot.R"].matrix_local.to_quaternion()
    result["foot.R"] @= bind.inverted() @ turn("Z", TOE * travel) @ bind
    reach = ease((phase - 0.295) / 0.19)
    if reach:
        elbow = rig.pose.bones["lower_arm.R"].head
        # Lead the sleeve towards the viewer at the hairline, after clearing the waist.
        lead = ease((phase - 0.408) / 0.014) * ease((0.464 - phase) / 0.027)
        aim = elbow.lerp(Vector((-0.159, -0.348 - 0.007 * lead, 1.088)), reach)
        close = ease((t - 0.53) / 0.065) * ease((0.65 - t) / 0.04)
        arm_shift = GRIP * strength + Vector((0.00034, 0.0005, -0.0003)) * close
        result.update(zip(TRACKS, carry(rig, arm_shift, aim=aim), strict=True))
    else:
        result.update({name: rig.pose.bones[name].rotation_quaternion.copy() for name in TRACKS})
    return local @ shift, result, cloth_origin


def gather(points):
    x, y, z = points.T
    side = smooth((-x - 0.110) / 0.230)
    rise = smooth((1.135 - z) / 0.247)
    hold = side * rise * smooth((0.16 - y) / 0.38)
    offset = hold[:, None] * np.array(GRIP)
    # Bring the outer lace back below the hand while retaining the pinch.
    wing = np.maximum(-x - 0.355, 0)
    offset[:, 0] += 0.50 * np.where(wing < 0.09, wing**2 / 0.18, wing - 0.045)
    return offset


def project_fold(sample, times, grip, root, previous, faces, groups, contacts):
    """Tension both layers together. Solve four small pulls to keep the trim on its original side."""
    from whale_projection55 import project

    edges = np.unique(
        np.sort(np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1), axis=0
    )
    swing = gather(previous)
    weights = [amount(t / times[-1]) for t in times]
    inverse = np.linalg.inv(grip)
    poses = []
    for frame in np.arange(0, times[-1], 0.5):
        amplitude = np.interp(frame, times, weights)
        if amplitude <= 0:
            continue
        base, skin = sample(frame)
        allowed = contacts(base)
        # A pre-existing, tangential contact inside the stitched trim.
        # Count this separately on the exported garment in whale_fold53.
        allowed.add((9948, 10532))
        poses.append((base, skin @ inverse * amplitude, allowed))
    assert len(poses) == 44
    last = previous
    for _ in range(4):
        points = last + swing * 0.25
        conflicts = set()
        for iteration in range(13):
            added = set()
            for i, (base, skin, allowed) in enumerate(poses):
                posed = base + np.einsum("nij,nj->ni", skin, points - root)
                added.update((i, j, k) for j, k in contacts(posed) - allowed)
            if not added or (iteration >= 5 and len(added) <= 18):
                break
            conflicts.update(added)
            project(points, last, root, faces, groups, poses, conflicts, edges, incremental=True)
        last = points
    return last


def fold(rig, times):
    parts, _basis, faces, groups, contacts, sample = garment_poses(rig)
    values = [obj.data.shape_keys.key_blocks[KEY] for obj in parts]
    delta = np.array([v.co[:] for key in values for v in key.data])
    delta -= np.array([v.co[:] for key in values for v in key.relative_key.data])
    mid, grip = sample(times[-1] * 0.5)
    previous = mid + np.einsum("nij,nj->ni", grip, delta)
    points = project_fold(sample, times, grip, mid, previous, faces, groups, contacts)
    delta = np.linalg.solve(grip, (points - mid)[:, :, None])[:, :, 0]
    from whale_trim55 import adjust

    adjust(delta)
    start = 0
    for obj, key in zip(parts, values, strict=True):
        rest = np.array([v.co[:] for v in key.relative_key.data])
        key.data.foreach_set("co", (rest + delta[start : start + len(rest)]).astype(np.float32).ravel())
        obj.data.update()
        start += len(rest)


def fit():
    import whale_hem55

    bpy.context.scene["v55_hem"] = json.dumps(whale_hem55.apply(), sort_keys=True)
    fit_greeting()


def support_straight_arm(rig):
    """Fade out the manual arm-drop correctives once the greeting bends the elbow."""
    # Read raw channels so these drivers do not depend on the constrained arm.
    forearm = rig.pose.bones["lower_arm.R"]
    assert forearm.rotation_mode == "QUATERNION"
    for label in ("Elbow", "Shoulder"):
        helper = bpy.data.objects[label + " clearance.R"]
        driver = helper.animation_data.drivers.find("rotation_euler", index=0).driver
        for index, name in ((1, "elbowX"), (3, "elbowZ")):
            var = driver.variables.new()
            var.type = "SINGLE_PROP"
            var.name = name
            var.targets[0].id = rig
            var.targets[0].data_path = forearm.path_from_id("rotation_quaternion") + f"[{index}]"
        # Y is the long axis, so axial twist on its own has no influence.
        driver.expression = f"({driver.expression})*smoothstep(.86,.98,1-2*(elbowX*elbowX+elbowZ*elbowZ))"


def fit_greeting():
    rig = bpy.data.objects["Outer skirt"].find_armature()
    support_straight_arm(rig)
    scene, anim = bpy.context.scene, rig.animation_data
    old = anim.action, anim.action_slot, anim.use_nla, scene.frame_current_final
    bases = [(bone, bone.matrix_basis.copy()) for bone in rig.pose.bones]
    try:
        anim.use_nla = False
        action = anim.action = bpy.data.actions[CLIP]
        anim.action_slot = action.slots[old[1].identifier]
        for bone, _ in bases:
            bone.matrix_basis = Matrix.Identity(4)
        hips = translation(rig, action)
        times = [k.co.x for k in hips[0].keyframe_points]
        rows = []
        frames = np.interp(
            np.linspace(0, len(times) - 1, SUBDIVISIONS * (len(times) - 1) + 1), np.arange(len(times)), times
        )
        weights = [amount(t / times[-1]) for t in times]
        for frame in frames:
            scene.frame_set(int(frame), subframe=float(frame % 1))
            rows.append(pose(rig, float(frame / times[-1]), float(np.interp(frame, times, weights))))
        for axis, curve in enumerate(hips):
            for key, (_, _, position) in zip(curve.keyframe_points, rows[::SUBDIVISIONS], strict=True):
                key.co.y = position[axis]
            curve.update()
        for name in (*TRACKS, *BONES):
            curves = rotation_curves(rig, action, name)
            assert all([k.co.x for k in c.keyframe_points] == times for c in curves)
            if name in TRACKS:
                for curve in curves:
                    for i, frame in enumerate(frames):
                        if i % SUBDIVISIONS:
                            point = curve.keyframe_points.insert(frame, 0, options={"FAST"})
                            point.interpolation = "LINEAR"
                    curve.update()
                    assert len(curve.keyframe_points) == len(frames)
                write_keys(curves, [row[name] for _, row, _ in rows])
            else:
                write_keys(curves, [row[name] for _, row, _ in rows[::SUBDIVISIONS]])
        # Sculpt in the V54 lateral frame. Translate pelvis and cloth together
        # onto the final step axis, keeping the new leg IK anchored.
        fold(rig, times)
        for axis, curve in enumerate(hips):
            for key, (position, _, _) in zip(curve.keyframe_points, rows[::SUBDIVISIONS], strict=True):
                key.co.y = position[axis]
            curve.update()
    finally:
        for bone, basis in bases:
            bone.matrix_basis = basis
        anim.action, anim.action_slot, anim.use_nla, frame = old
        scene.frame_set(int(frame), subframe=frame % 1)


def bake(src):
    src.extras["greetingStep"] = [round(v * 1000) for v in STEP]
    src.extras["greetingTurn"] = TOE
    src.extras["rearDrape"] = json.loads(bpy.context.scene["v55_hem"])
    refine_clock(src)


def refine_clock(src):
    """Keep a shared clock for the PICO player, including weight channels."""
    from mathutils import Quaternion
    from whale_contacts import append_float

    rig = bpy.data.objects["Outer skirt"].find_armature()
    clip = next(a for a in src.doc["animations"] if a["name"] == CLIP)
    samples = clip["samplers"]
    times = np.array(src.read(samples[0]["input"], "f")).ravel()
    count = (len(times) - 1) * SUBDIVISIONS + 1
    steps = np.linspace(0, len(times) - 1, count)
    seconds = np.interp(steps, np.arange(len(times)), times)
    clock = append_float(src, seconds[:, None], "SCALAR")
    usage = {c["sampler"]: c["target"] for c in clip["channels"]}
    assert len(samples) == len(usage)
    for i, s in enumerate(samples):
        assert s.get("interpolation", "LINEAR") == "LINEAR"
        assert np.allclose(np.array(src.read(s["input"], "f")).ravel(), times)
        out = s["output"]
        a = src.doc["accessors"][out]
        width = {"VEC4": 4, "VEC3": 3, "SCALAR": 1}[a["type"]]
        view = a["bufferView"]
        data = src.changes.get(view)
        original = (
            np.frombuffer(data, dtype="<f4")
            if data is not None
            else np.array(src.read(out, str(width) + "f"))
        ).reshape(len(times), -1)
        target = usage[i]
        node = src.doc["nodes"][target["node"]]
        if target["path"] == "rotation" and node["name"] in TRACKS:
            curves = rotation_curves(rig, bpy.data.actions[CLIP], node["name"])
            x, y, z, w = node.get("rotation", (0, 0, 0, 1))
            rest = Quaternion((w, x, y, z))
            rows = []
            previous = None
            for t in seconds:
                q = rest @ Quaternion([fc.evaluate(t * 24) for fc in curves])
                q.normalize()
                if previous is not None and q.dot(previous) < 0:
                    q.negate()
                rows.append((*q[1:], q.w))
                previous = q
            values = np.array(rows)
        elif target["path"] == "rotation":
            quats = [Quaternion((w, x, y, z)) for x, y, z, w in original]
            rows = []
            for step in steps:
                k = min(int(step), len(times) - 2)
                q = quats[k].slerp(quats[k + 1], float(step - k))
                rows.append((*q[1:], q.w))
            values = np.array(rows)
        else:
            values = np.column_stack([np.interp(steps, np.arange(len(times)), col) for col in original.T])
        # A source buffer may also be used by a different clip.
        s.update(input=clock, output=append_float(src, values.reshape(-1, width), a["type"]))


def verify():
    """Check the delivered pinch, shoes and low diagonal views independently of the GLB extras."""
    from whale_hem53 import verify as hem
    from whale_pinch41 import greeting_pose
    from whale_poise40 import verify as feet

    with greeting_pose() as (scene, body, skirt, _):
        scene.frame_set(31)
        bones = body.find_armature().pose.bones
        finger = bones["thumb_distal.R"].head
        cloth = skirt.evaluated_get(bpy.context.evaluated_depsgraph_get())
        spread = round(1000 * (finger.x - min(v.co.x for v in cloth.data.vertices)), 2)
        stagger = round(1000 * (bones["foot.R"].head.y - bones["foot.L"].head.y), 2)
        assert 170 < spread < 180 and abs(stagger - 128) < 0.25, (spread, stagger)
    holds = {}
    for frame in (64, 90, 120, 150, 173, 176):
        rear = hem(at=frame)["byAngle"]
        rays = sum(row["rays"] for row in rear.values())
        misses = sum(row["misses"] for row in rear.values())
        assert rays == 71876 and misses == 0, (frame, rear)
        holds[frame] = {"rays": rays, "misses": misses}
    return {
        "overhangMm": spread,
        "staggerMm": stagger,
        "rearByFrame": holds,
        "shoes": feet(**CHECKS["v40"]),
    }
