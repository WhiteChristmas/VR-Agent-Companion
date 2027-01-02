"""Barefoot takes for the V56 fitting mesh. Preserve the original shoe actions."""

from math import pi, sin

import bpy
import numpy as np
from mathutils import Quaternion, Vector
from whale_acting import write_keys
from whale_balance import translation
from whale_sculpt56 import bell, points, smooth
from whale_tracks import rotation_curves

TAKES = {
    "tailGreeting": "V56 Step",
    "sitSeiza": "V56 Kneel",
    "kick": "V56 Kick",
    "march": "V56 March",
    "tiptoe": "V56 Tiptoe",
}


def set_time(t):
    bpy.context.scene.frame_set(int(t), subframe=t % 1)


def select(rig, name):
    anim = rig.animation_data
    slot = anim.action_slot.identifier
    anim.use_nla = False
    anim.action = bpy.data.actions[name]
    anim.action_slot = anim.action.slots[slot]
    return anim.action


def bend(rig, action, angles):
    # Work down from the thigh. Counter-rotate children so that editing
    # the hinge doesn't force the forefoot through the floor.
    chain = ("upper_leg", "lower_leg", "foot", "toes")
    curves = {
        k + "." + sd: rotation_curves(rig, action, k + "." + sd)
        for sd in "LR"
        for k in chain
    }
    times = [key.co.x for key in curves["foot.L"][0].keyframe_points]
    values = {k: [] for k in curves}
    for i, t in enumerate(times):
        set_time(t)
        for side in "LR":
            parent = Quaternion()
            for k, angle in zip(chain, angles(t, side), strict=True):
                bone = rig.pose.bones[k + "." + side]
                assert curves[bone.name][0].keyframe_points[i].co.x == t
                basis = bone.matrix.to_quaternion()
                delta = Quaternion((1, 0, 0), angle)
                local = basis.inverted() @ parent.inverted() @ delta @ basis
                values[bone.name].append(bone.rotation_quaternion @ local)
                parent = delta
    for name, qs in values.items():
        write_keys(curves[name], qs)


def kneel(t, side):
    # The two ankle pivots differ in height. Flex the right instep slightly
    # more to let the dorsal pads and both knees settle on the same plane.
    blend = smooth((min(t, 240 - t) - 43) / 14)
    return (
        -0.142 * blend,
        -0.134 * blend,
        (-0.086 if side == "R" else -0.044) * blend,
        0.153 * blend,
    )


def kick(t, side):
    # Fold the right knee early enough to clear the heel before swinging.
    phase = min(t, 40.8 - t)
    w = sin(pi * smooth(phase / 14.0) ** 0.43) if side == "R" else 0.0
    return (-0.109 * w, 0.17 * w, 0.112 * w, 0.113 * w)


def marching(t, side):
    swing = max(0.0, sin(pi * t / 12) * (1 if side == "L" else -1))
    return (-0.07 * swing, 0.063 * swing, -0.13 * swing, -0.084 * swing)


def ground(body, rig, action):
    # Fit vertical travel to the evaluated (skinned) contact surface, leaving
    # lateral motion intact. Insert intermediate keys on the roll into seiza.
    deps = bpy.context.evaluated_depsgraph_get()
    fc = translation(rig, action)
    hips = rig.data.bones["hips"]
    basis = hips.matrix_local
    axis = basis.to_quaternion().inverted() @ Vector((0.0, 0.0, 1.0))
    start, end = action.frame_range
    times = np.unique(
        np.r_[np.arange(start, end, 0.25), [k.co.x for k in fc[0].keyframe_points], end]
    )
    values = []
    for t in times:
        set_time(t)
        low = points(body.evaluated_get(deps).data.vertices)[:, 2].min()
        shift = Vector([curve.evaluate(t) for curve in fc])
        values.append(shift - axis * low)
    for i, curve in enumerate(fc):
        ks = curve.keyframe_points
        ks.clear()
        ks.add(len(times))
        for key, t, row in zip(ks, times, values, strict=True):
            key.co = (t, row[i])
            key.interpolation = "LINEAR"
        curve.update()


def takes(body):
    rig = body.find_armature()
    surface = body.modifiers["V56 Surface"]
    surface.show_viewport = False
    for name in ("sitSeiza", "kick", "tiptoe", "march"):
        action = bpy.data.actions[name].copy()
        action.name = TAKES[name]
        action.use_fake_user = True
        select(rig, action.name)
        if name == "sitSeiza":
            bend(rig, action, kneel)
        elif name == "kick":
            bend(rig, action, kick)
        elif name == "march":
            bend(rig, action, marching)
        ground(body, rig, action)
    surface.show_viewport = True
    seated(body, rig)


def seated(body, rig):
    """Model the compressed form in pose space, then bind it to the deep bend."""
    select(rig, "V56 Kneel")
    sub = body.modifiers["V56 Surface"]
    sub.show_viewport = False
    set_time(120)
    dep = bpy.context.evaluated_depsgraph_get()

    def posed():
        return points(body.evaluated_get(dep).data.vertices) * 1000

    ref = posed()
    base = points(body.data.vertices)
    key = body.shape_key_add(name="V56 Seated", from_mix=False)
    key.value = 1.0
    # Measure the skin Jacobian on the actual dual-quaternion armature.
    # Bind the sculpt with its inverse, including mixed weights at the joint.
    columns = []
    for axis in np.eye(3):
        key.data.foreach_set("co", (base + 0.01 * axis).astype("f").ravel())
        body.data.update()
        bpy.context.view_layer.update()
        columns.append((posed() - ref) / 10)
    _x, y, z = ref.T
    d = -y
    delta = np.zeros_like(ref)
    # The ankle straightens; let the upper arch spread under load and the
    # rounded heel nest under the pelvis without lifting the toe pads.
    foot = smooth((0.211 - base[:, 2]) / 0.064)
    delta[:, 1] -= foot * (35 * bell(d, 110, 84) * smooth((z - 46) / 73))
    delta[:, 2] -= foot * (
        19 * bell(d, 56, 80) * smooth((z - 1) / 33)
        + 9 * bell(d, 36, 50) * smooth((z - 25) / 68)
    )
    # Restore contact on both sides of the knee crease. The monotone
    # contraction retains a thin gap between the two moving surfaces.
    plane = np.interp(
        d, [140, 220, 320, 370, 450, 510, 555, 605], [91, 84, 75, 74, 66, 59, 54, 54]
    )
    signed = z - plane
    mask = (
        smooth((d - 159) / 65)
        * smooth((613 - d) / 44)
        * smooth((0.954 - base[:, 2]) / 0.028)
    )
    mask *= smooth((68 - abs(signed)) / 40) * smooth((z - 10) / 23)
    delta[:, 2] -= mask * 25 * np.tanh(signed / 25) * 0.905
    # Flatten the shin and knee pads over several rows. Otherwise the
    # subdivided surface hovers even when one control point touches.
    pad = smooth((d - 160) / 120) * smooth((20 - z) / 13)
    delta[:, 2] -= pad * np.clip(z, 0, 3.9 + 1.4 * smooth((d - 440) / 70))
    # Blend the compression into the iliac line and ventral hip crease.
    delta[:, 1] -= (
        bell(d, 334, 36) * bell(z, 214, 35) * 8 * smooth((base[:, 2] - 0.82) / 0.09)
    )
    # Relax the waist fold in the deformed pose. The original garment rig
    # bunches several consecutive rows at the front of the flexed pelvis.
    belt = (
        bell(base[:, 2], 0.959, 0.051)
        * smooth((d - 224) / 58)
        * smooth((0.13 - abs(base[:, 0])) / 0.047)
    )
    edges = np.asarray([e.vertices[:] for e in body.data.edges])
    edges = np.vstack((edges, edges[:, ::-1]))
    a, b = edges[belt[edges[:, 0]] > 0.02].T
    count = np.maximum(1, np.bincount(a, minlength=len(ref)))[:, None]
    belt[belt <= 0.02] = 0
    shape = ref + delta
    for _ in range(12):
        total = np.zeros_like(ref)
        np.add.at(total, a, shape[b])
        shape += 0.49 * belt[:, None] * (total / count - shape)
    delta = shape - ref
    shift = np.linalg.solve(np.stack(columns, axis=-1), delta[:, :, None])[:, :, 0]
    key.data.foreach_set("co", (base + shift * 0.001).astype("f").ravel())
    driver = key.driver_add("value").driver
    for side in "LR":
        var = driver.variables.new()
        var.name = "knee" + side
        var.type = "TRANSFORMS"
        target = var.targets[0]
        target.id = rig
        target.bone_target = "lower_leg." + side
        target.transform_type = "ROT_W"
        target.transform_space = "LOCAL_SPACE"
        target.rotation_mode = "QUATERNION"
    driver.expression = "1-smoothstep(0.21,0.31,max(abs(kneeL),abs(kneeR)))"
    body.data.update()
    sub.show_viewport = True
    bpy.context.view_layer.update()
