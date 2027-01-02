"""Author a relaxed fitting-room stance on a copy of the idle loop."""

import bpy
from mathutils import Quaternion
from whale_acting import rotation_at, write_keys
from whale_tracks import rotation_curves
from whale_upper_rig import DIGITS, JOINTS, orient, turn


def relaxed(rig):
    anim = rig.animation_data
    scene = bpy.context.scene
    slot = anim.action_slot.identifier
    action = bpy.data.actions["idle"].copy()
    action.name = "V56 Barefoot"
    anim.use_nla = False
    anim.action = action
    anim.action_slot = action.slots[slot]
    scene.frame_set(16)
    for side, sign in (("L", 1), ("R", -1)):
        # Work from the shoulder down, distributing palm roll up the forearm.
        targets = {
            "upper_arm": orient((sign * 0.32, -0.04, -0.948), (sign * 0.94, 0.18, 0.3)),
            "lower_arm": orient(
                (sign * 0.241, -0.274, -0.932), (sign * 0.94, -0.29, 0.22)
            ),
            "lower_arm_twist": orient(
                (sign * 0.241, -0.274, -0.932), (sign * 0.72, -0.65, 0.20)
            ),
            "hand": orient((sign * 0.165, -0.21, -0.97), (sign * 0.635, -0.731, 0.23)),
        }
        world = {"shoulder": rig.pose.bones["shoulder." + side].matrix.to_quaternion()}
        offsets = {}
        for bone, q in targets.items():
            b = rig.data.bones[bone + "." + side]
            parent = world[b.parent.name.split(".")[0]]
            local = b.parent.matrix_local.to_quaternion().rotation_difference(
                b.matrix_local.to_quaternion()
            )
            offsets[bone] = (parent @ local).rotation_difference(q)
            world[bone] = q
        for i, finger in enumerate(DIGITS):
            for j, name in enumerate(JOINTS):
                amount = ((-4, -11, -4), (-7, -14, -6), (-10, -18, -7), (-13, -22, -8))[
                    i
                ][j]
                splay = sign * (-3.0, -0.8, 0.8, 2.6)[i] if not j else 0
                offsets[finger + "_" + name] = turn("Z", splay) @ turn("X", amount)
        for k, name in enumerate(JOINTS):
            offsets["thumb_" + name] = Quaternion().slerp(
                rig.pose.bones["thumb_" + name + "." + side].rotation_quaternion, 0.47
            )
        for bone, q in offsets.items():
            fc = rotation_curves(rig, action, bone + "." + side)
            frames = [key.co.x for key in fc[0].keyframe_points]
            delta = q @ rotation_at(fc, 16).inverted()
            write_keys(fc, [delta @ rotation_at(fc, t) for t in frames])
    scene.frame_start = 0
    scene.frame_end = int(action.frame_range[1])
    scene.frame_set(16)
    return action


SWIVEL = -0.74


def balance_greeting(rig):
    """Redirect the two knee poles on the fitting take. Preserve foot transforms."""
    from mathutils import Vector
    from whale_balance import BONES
    from whale_upper_rig import ease

    scene = bpy.context.scene
    anim = rig.animation_data
    slot = anim.action_slot.identifier
    action = bpy.data.actions["tailGreeting"].copy()
    action.name = "V56 Step"
    action.use_fake_user = True
    anim.use_nla = False
    anim.action = action
    anim.action_slot = action.slots[slot]
    arm = ("upper_arm.R", "lower_arm.R", "hand.R")
    curves = {name: rotation_curves(rig, action, name) for name in (*BONES, *arm)}
    times = [k.co.x for k in curves[arm[0]][0].keyframe_points]
    values = {name: [] for name in curves}
    for t in times:
        scene.frame_set(int(t), subframe=t % 1)
        phase = min(t, times[-1] - t) / times[-1]
        shoulder, elbow, palm = [rig.pose.bones[name] for name in arm]
        turn_axis = (palm.head - shoulder.head).normalized()
        mask = ease((phase - 0.256) / 0.135) * ease((0.506 - phase) / 0.091)
        swivel = Quaternion(turn_axis, SWIVEL * mask)
        top = shoulder.matrix.to_quaternion()
        end = palm.matrix.to_quaternion()
        values[arm[0]].append(
            shoulder.rotation_quaternion @ top.inverted() @ swivel @ top
        )
        values[arm[1]].append(elbow.rotation_quaternion.copy())
        values[arm[2]].append(
            palm.rotation_quaternion @ end.inverted() @ swivel.inverted() @ end
        )
    times = [k.co.x for k in curves["foot.L"][0].keyframe_points]
    for t in times:
        scene.frame_set(int(t), subframe=t % 1)
        phase = min(t, times[-1] - t) / times[-1]
        for side, sign in (("L", 1), ("R", -1)):
            thigh, shin, foot = [
                rig.pose.bones[k + "." + side]
                for k in ("upper_leg", "lower_leg", "foot")
            ]
            a, b = shin.head - thigh.head, foot.head - shin.head
            axis = (a + b).normalized()
            projection = axis * a.dot(axis)
            arc = a - projection
            aim = Vector((sign * 0.12, -1, 0))
            aim -= axis * aim.dot(axis)
            q = Quaternion().slerp(arc.rotation_difference(aim), ease(phase / 0.17))
            new = projection + q @ arc
            parent = Quaternion()
            for bone, delta in (
                (thigh, a.rotation_difference(new)),
                (shin, b.rotation_difference(a + b - new)),
                (foot, Quaternion()),
            ):
                basis = bone.matrix.to_quaternion()
                local = basis.inverted() @ parent.inverted() @ delta @ basis
                values[bone.name].append(bone.rotation_quaternion @ local)
                parent = delta
    for name, keys in curves.items():
        assert len(keys[0].keyframe_points) == len(values[name])
        write_keys(keys, values[name])
    return action
