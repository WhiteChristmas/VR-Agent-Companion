"""Create the local V56 undressed fitting study from V55. No client export."""

import hashlib
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

from whale_face39 import head_object
from whale_limbs import master
from whale_pose56 import balance_greeting, relaxed
from whale_sculpt56 import LEGS, SHOD, sculpt
from whale_support56 import TAKES, takes
from whale_wardrobe import BASE, inspect


def display(scene, body):
    visible = {
        body,
        head_object(),
        bpy.data.objects["WhaleIris"],
        bpy.data.objects["Hair"],
    }
    for ob in scene.objects:
        if ob.type in {"MESH", "CURVE", "EMPTY", "LIGHT", "ARMATURE", "CAMERA"}:
            ob.hide_set(ob not in visible)
            if ob.type in {"MESH", "CURVE"}:
                ob.hide_render = ob not in visible
        ob.select_set(False)
    scene.frame_set(16)
    bpy.context.view_layer.objects.active = body
    body.select_set(True)
    body.active_shape_key_index = body.data.shape_keys.key_blocks.find(LEGS)
    for area in bpy.context.screen.areas:
        if area.type != "VIEW_3D":
            continue
        viewport = area.spaces.active
        viewport.overlay.show_overlays = False
        viewport.shading.type = "SOLID"
        viewport.shading.color_type = "SINGLE"
        viewport.shading.single_color = (0.66, 0.72, 0.8)
        viewport.shading.show_cavity = True
        viewport.shading.cavity_type = "WORLD"
        viewport.shading.show_backface_culling = True
        view = viewport.region_3d
        view.view_perspective = "ORTHO"
        view.view_location = Vector((0.036, -0.26, 0.875))
        view.view_rotation = Vector((0, 1, 0)).to_track_quat("-Z", "Y")
        view.view_distance = 2.55
    bpy.context.view_layer.update()


def create(out):
    if out.exists():
        raise FileExistsError(out)
    source = master("v55")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False)
    scene = bpy.context.scene
    body = bpy.data.objects[BASE]
    rig = body.find_armature()
    body.hide_set(False)
    for name in ("idle", *TAKES):
        bpy.data.actions[name].use_fake_user = True
    inspect(body)
    # Keep the shoe last as its own mesh. A shape key cannot change the
    # vertex count or the toe loops of the barefoot study.
    shoe = body.copy()
    shoe.data = body.data.copy()
    shoe.name = SHOD
    body.users_collection[0].objects.link(shoe)
    sculpt(shoe, bare=False)
    inspect(shoe)
    sculpt(body)
    inspect(body)
    balance_greeting(rig)
    takes(body)
    relaxed(rig)
    body["source_v55_sha256"] = digest
    body["fitting_notes"] = (
        "Use the V56 actions barefoot. For shoes, switch to "
        + SHOD
        + " and original actions."
    )
    display(scene, body)
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out))
    print("Saved fitting study", out)


if __name__ == "__main__":
    if sys.argv[-1] != "create":
        raise SystemExit("Expected -- create")
    create(master("v56"))
