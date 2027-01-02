"""V40. Step into the greeting, transfer weight and lower the free palm."""

from math import degrees, sin, pi, sqrt

import bpy
import numpy as np
from mathutils import Vector, Quaternion

from whale_acting import write_keys
from whale_balance import BONES, measure_steps, translation, write_translations
from whale_gestures import space_turn
from whale_tracks import rotation_curves, write_rotations
from whale_upper_rig import ease, orient, turn

CLIP = "tailGreeting"
HEM = {"DS_skirt_4_01": 10, "DS_skirt_5_01": 20, "DS_skirt_6_01": 14, "DS_skirtFold_R_Upper": 12}
TRACKS = ("hips", "spine", "lower_arm.R", "upper_arm.L", *BONES, *HEM)
STEP = Vector((.047, .046, 0))


def leg(bones, side, pelvis, shift, step):
    """Close the triangle at a fixed ankle, keeping the original bend at rest."""
    thigh, knee, ankle = [bones[n + "." + side] for n in ("upper_leg", "lower_leg", "foot")]
    pivot = bones["hips"].head_local
    hip = pivot + shift + pelvis @ (thigh.head_local - pivot)
    a = knee.head_local - thigh.head_local
    b = ankle.head_local - knee.head_local
    target = ankle.head_local + step - hip
    axis = target.normalized()
    rest = (a + b).normalized()
    pole = (a - a.dot(rest) * rest).normalized()
    pole = rest.rotation_difference(axis) @ pole
    along = (a.length_squared - b.length_squared + target.length_squared) / (2 * target.length)
    assert 0 < along < a.length, (side, along, a.length)
    upper = along * axis + sqrt(a.length_squared - along**2) * pole
    parent = pelvis
    out = {}
    for bone, delta in ((thigh, a.rotation_difference(upper)),
                        (knee, b.rotation_difference(target-upper)), (ankle, Quaternion())):
        bind = bone.matrix_local.to_quaternion()
        out[bone.name] = bind.inverted() @ parent.inverted() @ delta @ bind
        parent = delta
    return out


def sample(rig, t):
    posed, bones = rig.pose.bones, rig.data.bones
    ramp = min(t, 1-t)
    weight = ease(ramp/.32)
    travel = ease((ramp-.095)/.225)
    lift = .023 * sin(pi * travel)
    pelvis = turn("Z", 8*weight) @ turn("Y", 1.0*weight)
    shift = Vector((.041, -.004, -.012)) * weight
    step = STEP * travel + Vector((0, 0, lift))
    hips = bones["hips"].matrix_local.to_quaternion()
    result = {"hips": hips.inverted() @ pelvis @ hips}
    for side in "LR":
        result.update(leg(bones, side, pelvis, shift, step if side == "R" else Vector()))

    upper = ease((ramp-.028)/.30)
    result["spine"] = space_turn(posed["spine"], turn("Y", -7.0 * upper))
    result["head"] = space_turn(posed["head"], turn("Z", -7.0 * upper) @ turn("Y", 3.0 * upper))
    arm, wrist = posed["lower_arm.R"], posed["hand.R"]
    reach = ease((ramp-.055)/.27)
    follow = ease((ramp-.09)/.27)
    direction = Vector((-.735, .016, -.65))
    bend = Quaternion().slerp((wrist.head-arm.head).rotation_difference(direction), reach)
    result[arm.name] = space_turn(arm, bend)
    palm = orient((-.84, -.28, -.18), (-.20, -.04, 1.))
    current = bend @ wrist.matrix.to_quaternion()
    delta = current.slerp(palm, follow) @ current.inverted()
    result[wrist.name] = space_turn(wrist, bend.inverted() @ delta @ bend)
    result["upper_arm.L"] = space_turn(posed["upper_arm.L"], turn("Y", 7 * reach))
    cloth = ease((ramp-.065)/.31)
    for name, degrees in HEM.items():
        result[name] = space_turn(posed[name], turn("Y", degrees * cloth))
    return hips.inverted() @ shift, result


def fit():
    scene = bpy.context.scene
    rig = bpy.data.objects["Outer skirt"].find_armature()
    anim = rig.animation_data
    old = anim.action, anim.action_slot, anim.use_nla, scene.frame_current_final
    anim.use_nla = False
    try:
        action = anim.action = bpy.data.actions[CLIP]
        anim.action_slot = action.slots[old[1].identifier]
        hips = translation(rig, action)
        times = [k.co.x for k in hips[0].keyframe_points]
        poses = []
        for t in times:
            scene.frame_set(int(t), subframe=t % 1)
            poses.append(sample(rig, t/times[-1]))
        assert set(poses[0][1]) == {*TRACKS, "head", "hand.R"}
        for axis, curve in enumerate(hips):
            for key, (position, _) in zip(curve.keyframe_points, poses, strict=True):
                assert abs(key.co.y) < 1e-6
                key.co.y = position[axis]
            curve.update()
        for name in poses[0][1]:
            curves = rotation_curves(rig, action, name)
            assert all([k.co.x for k in curve.keyframe_points] == times for curve in curves)
            write_keys(curves, [pose[name] for _, pose in poses])
    finally:
        anim.action, anim.action_slot, anim.use_nla, frame = old
        scene.frame_set(int(frame), subframe=frame % 1)


def bake(src):
    rig = bpy.data.objects["Outer skirt"].find_armature()
    write_translations(src, rig, (CLIP,))
    # The V30.41 and V32 passes already write the head and wrist respectively.
    write_rotations(src, rig, {CLIP: TRACKS})
    src.extras["greetingStep"] = [round(v * 1000) for v in STEP]


def measure(body, rig, name, shoe, rest, *, step=STEP, toe=0):
    anim = rig.animation_data
    slot = anim.action_slot.identifier
    action = anim.action = bpy.data.actions[name]
    anim.action_slot = action.slots[slot]
    keys = translation(rig, action)[0].keyframe_points
    frames = np.linspace(0, keys[-1].co.x, 4 * (len(keys) - 1) + 1)
    coords = np.empty(len(body.data.vertices) * 3, np.float32)
    ankle = rig.data.bones["foot.L"].head_local
    sole = rest[:, 2] < .055
    support = sole & (rest[:, 0]*ankle.x > 0)
    moving = sole & ~support
    bends, lifts, travel, drift, errors = [], [], [], [], []
    middle = []
    for f in frames:
        bpy.context.scene.frame_set(int(f), subframe=float(f % 1))
        graph = bpy.context.evaluated_depsgraph_get()
        body.evaluated_get(graph).data.vertices.foreach_get("co", coords)
        delta = coords.reshape(-1, 3)[shoe] - rest
        # Remove only the authored rigid yaw about the ankle. In the hold,
        # compare to the specified landing, independently of the actual pose.
        if toe:
            foot = rig.pose.bones["foot.R"]
            pivot = np.array(foot.bone.head_local)
            shape = rest[moving] - pivot
            rotation = (foot.matrix @ foot.bone.matrix_local.inverted()).to_3x3()
            rotation = np.array(rotation)
            assert np.linalg.norm(rotation[2] - (0, 0, 1)) < .001
            rigid = shape @ (rotation - np.eye(3)).T
        else:
            rigid = 0
        offset = np.mean(delta[moving] - rigid, axis=0)
        slides = [np.linalg.norm(delta[support], axis=1).max()]
        t = min(f/frames[-1], 1-f/frames[-1])
        if t < .08 or t > .34:
            expected = np.array(step) if t > .34 else 0
            if toe and t > .34:
                expected = expected + shape @ (np.array(turn("Z", toe).to_matrix()) - np.eye(3)).T
            slides.append(np.linalg.norm(delta[moving] - expected, axis=1).max())
        drift.append(float(max(slides)))
        lifts.append(float(offset[2]))
        travel.append(float(np.linalg.norm(offset[:2])))
        errors.append(float(np.linalg.norm(delta[moving] - rigid - offset, axis=1).max()))
        for side in "LR":
            hip, knee, foot = [rig.pose.bones[k + "." + side].head
                               for k in ("upper_leg", "lower_leg", "foot")]
            bends.append(degrees((knee-hip).angle(foot-knee)))
        if t >= .1:
            middle.extend(bends[-2:])
    result = dict(minKneeInStep=min(middle), samples=len(frames), maxPlantedSlipMm=max(drift)*1000,
                  maxSoleDeformationMm=max(errors)*1000,
                  stepMm=max(travel)*1000, liftMm=max(lifts)*1000,
                  minLiftMm=min(lifts)*1000, kneeDegrees=[min(bends), max(bends)])
    assert max(drift) < .00025 and max(errors) < .00015, result
    assert min(lifts) > -.0002 and .020 < max(lifts) < .026, result
    assert abs(max(travel) - step.length) < .00025, result
    # The authored rest pose has a 2.92 degree bend. Check the moving phase separately.
    assert 2.5 < min(bends) and min(middle) > 8 and max(bends) < 32, result
    return result


def verify(*, step=STEP, toe=0):
    return measure_steps((CLIP,), lambda *args: measure(*args, step=step, toe=toe))
