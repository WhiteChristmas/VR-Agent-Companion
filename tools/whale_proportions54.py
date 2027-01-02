"""V54. Match the illustrated head, back hair and visible shins in the dressed master."""

import bpy
import numpy as np
from mathutils import Vector

import whale_standing54
from whale_drape import offsets, smooth
from whale_face39 import current, head_object
from whale_locks49 import area_bounds
from whale_pinch41 import greeting_pose
from whale_shape44 import BASE, sections
from whale_silhouette import add_key
from whale_tailor import rotate_normals


SIZE = 1.067
PIVOT = np.array((0., -.265, 1.415))
HEAD = "V54 Crown to chin"
HAIR = "V54 Crown and back locks"
LEG = "V54 Lower leg contour"


def shins(p):
    x, y, z = p.T
    # Keep the shoe rim and upper calf. Two lobes define the ankle bone and
    # the beginning of the calf, with a shallow hollow between the two.
    ramp = smooth((z-.124)/.029) * smooth((.250-z)/.044)
    ankle = np.exp(-((z-.146)/.013)**2)
    calf = smooth((z-.155)/.048)
    gain = ramp * (.092 + .014*ankle + .092*calf)
    cx = np.where(x > 0, .098, -.092)
    return np.stack(((x-cx)*gain + np.sign(x)*.0003*ankle*ramp,
                     (y+.227)*.62*gain, np.zeros_like(x)), 1)


def scale_head(p):
    return (p-PIVOT) * (SIZE-1)


def locks(p):
    x, y, z = p.T
    # Keep the short ends at the collar and the ribbons beside the puff
    # sleeves. Continue the crown into a fuller arc behind each shoulder.
    top = smooth((z-1.401)/.079)
    shift = scale_head(p)*top[:, None]
    back = smooth((y+.175)/.158) * smooth((1.51-z)/.172)
    width = smooth((abs(x)-.099)/.157)
    wave = .5 + .5*np.sin(19*y + 10*z + 4*x)
    shift[:, 0] += np.sign(x)*width*back*(.033 + .019*wave)
    shift[:, 1] += back*width*(.011+.016*wave)
    shift[:, 2] -= back*width*(.006+.010*wave)
    # Preserve the inner curtain on the long side. In seiza it crosses the
    # sight line to the tail outlet, while the free outer ends can still fan.
    inner = smooth((-x-.04)/.05) * (1-smooth((-x-.31)/.12))
    return shift * (1-inner*smooth((1.46-z)/.06))[:, None]


def composite(obj):
    # Include earlier static sculpt keys. Exclude transient blink and lip weights.
    p = np.array([v.co[:] for v in obj.data.vertices])
    if obj.data.shape_keys:
        for key in obj.data.shape_keys.key_blocks:
            if key.name.startswith("V"):
                p += np.array(offsets(key))
    return p


def align_eyes(rig):
    # Independent gaze needs the same centre as the scaled eye surfaces.
    view = bpy.context.view_layer
    previous = view.objects.active
    view.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for side in "LR":
            eye = rig.data.edit_bones["eye." + side]
            assert not eye.use_connect and not eye.children
            move = Vector(scale_head(np.array(eye.head)))
            eye.head += move
            eye.tail += move
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        view.objects.active = previous
    action = bpy.data.actions["gazeLevel"]
    slot = action.slots[rig.animation_data.action_slot.identifier]
    curves = action.layers[0].strips[0].channelbag(slot).fcurves
    for side in "LR":
        for axis in range(3):
            path = rig.pose.bones["eye." + side].path_from_id("location")
            curve = curves.find(path, index=axis)
            for key in curve.keyframe_points:
                key.co.y *= SIZE
            curve.update()


def fit():
    for name in (BASE, "Legs and stockings"):
        add_key(bpy.data.objects[name], LEG, shins)
    for obj, label, field in ((head_object(), HEAD, scale_head), (bpy.data.objects["WhaleIris"], HEAD, scale_head),
                              (bpy.data.objects["Hair"], HAIR, locks)):
        shift = field(composite(obj))
        add_key(obj, label, lambda _: shift)
    rig = head_object().find_armature()
    align_eyes(rig)
    whale_standing54.fit(rig)


def bake_eyes(src, rig):
    # glTF stores joint-local translations and column-major inverse binds.
    # Derive the local movement from the parent bind, including its scale.
    doc = src.doc
    skin, = doc["skins"]
    index = skin["inverseBindMatrices"]
    matrices = np.array(src.read(index, "16f")).reshape(-1, 4, 4).transpose(0, 2, 1)
    nodes = {n["name"]: i for i, n in enumerate(doc["nodes"])}
    head = nodes["head"]
    parent = matrices[skin["joints"].index(head)]
    gaze = next(a for a in doc["animations"] if a["name"] == "gazeLevel")
    for side in "LR":
        name = "eye." + side
        i = nodes[name]
        assert i in doc["nodes"][head]["children"]
        bind = matrices[skin["joints"].index(i)]
        x, y, z = rig.data.bones[name].head_local
        target = np.array([x, z, -y])
        old = np.linalg.inv(bind)[:3, 3]
        pivot = PIVOT[[0, 2, 1]] * [1, 1, -1]
        assert np.linalg.norm(target - (pivot + (old-pivot)*SIZE)) < 2e-6
        local = (parent @ [*target, 1])[:3]
        channel, = [c for c in gaze["channels"] if c["target"] == {"node": i, "path": "translation"}]
        output = gaze["samplers"][channel["sampler"]]["output"]
        samples = np.array(src.read(output, "3f"))
        assert np.allclose(samples[1], doc["nodes"][i]["translation"])
        src.replace(output, "3f", (local + SIZE*(samples-samples[1])).tolist())
        doc["nodes"][i]["translation"] = local.tolist()
        bind[:3, 3] = -bind[:3, :3] @ target
    src.replace(index, "16f", matrices.transpose(0, 2, 1).reshape(-1, 16).tolist())


def bake(src):
    rig = head_object().find_armature()
    bake_eyes(src, rig)
    report = {"headScale": SIZE}
    for name, obj in (("Head", head_object()), ("WhaleIris", bpy.data.objects["WhaleIris"]),
                      ("Hair", bpy.data.objects["Hair"])):
        key = obj.data.shape_keys.key_blocks[HAIR if name == "Hair" else HEAD]
        assert key.value == 1 and not key.mute
        move = np.array(offsets(key))[:, [0, 2, 1]] * [1, 1, -1]
        node = next(n for n in src.doc["nodes"] if n["name"] == name)
        start = 0
        for part in src.doc["meshes"][node["mesh"]]["primitives"]:
            attrs = part["attributes"]
            old = current(src, attrs["POSITION"])
            stop = start + len(old)
            if name == "Hair":
                new = (np.array(old) + move[start:stop]).tolist()
                indices = src.read(part["indices"], "H")
                area_bounds(old, new, indices)
                if "NORMAL" in attrs:
                    normals = current(src, attrs["NORMAL"])
                    rotate_normals(old, new, indices, normals)
                    src.replace(attrs["NORMAL"], "3f", normals)
            else:
                # Apply a single similarity to every face island. Preserve
                # coincident mouth seams, including their float rounding.
                anchor = PIVOT[[0, 2, 1]] * [1, 1, -1]
                new = (np.array(old)-anchor)*SIZE + anchor
                assert np.max(abs(new-old-move[start:stop])) < 2e-6
                new = new.tolist()
                for target in part.get("targets", []):
                    pos = target["POSITION"]
                    src.replace(pos, "3f", (np.array(current(src, pos))*SIZE).tolist())
            src.replace(attrs["POSITION"], "3f", new)
            start = stop
        assert start == len(move)
        report[name] = round(float(np.linalg.norm(move, axis=1).max())*1000, 2)
    report["standing"] = whale_standing54.bake(src, rig)
    src.extras["proportions54"] = report


def span(obj, axis=0):
    values = np.empty((len(obj.data.vertices), 3), np.float32)
    obj.data.vertices.foreach_get("co", values.ravel())
    return round(float(np.ptp(values[:, axis])) * 1000, 2)


def verify(*, greeting_range=(1099, 1104)):
    """Measure exported surfaces and posed cloth independently of authoring metadata."""
    hair = bpy.data.objects["Hair"]
    rest = dict(headHeight=span(head_object(), 2), irisSpan=span(bpy.data.objects["WhaleIris"]),
                hairWidth=span(hair))
    assert 298 < rest["headHeight"] < 299 and 120 < rest["irisSpan"] < 121, rest
    assert 875 < rest["hairWidth"] < 878, rest
    with greeting_pose() as (scene, body, skirt, _):
        legs = sections(body, lower_leg=True)
        for side in "LR":
            widths = [legs[side + str(z)][0] for z in (135, 146, 168, 190, 220, 260)]
            assert 43 < widths[0] < 44.5 and 47 < widths[1] < 48, legs
            assert 46 < widths[2] < widths[1] and 51 < widths[3] < 53, legs
            assert 56 < widths[4] < 58 and 60 < widths[5] < 62, legs
        scene.frame_set(31)
        greeting = span(skirt.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        rig = skirt.find_armature()
        anim = rig.animation_data
        slot = anim.action_slot.identifier
        action = anim.action = bpy.data.actions["idle"]
        anim.action_slot = action.slots[slot]
        skirt.data.shape_keys.key_blocks["GreetingFold"].mute = True
        scene.frame_set(16)
        idle = span(skirt.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        hip = round(1000 * (rig.pose.bones["hips"].head.x - rig.data.bones["hips"].head_local.x), 2)
        assert greeting_range[0] < greeting < greeting_range[1] and 790 < idle < 825 and 42 < hip < 46, (greeting, idle, hip)
    return dict(restMm=rest, shinWidthDepthMm=legs, idleHipMm=hip,
                skirtWidthMm=dict(greeting=greeting, idle=idle), stance=whale_standing54.verify())
