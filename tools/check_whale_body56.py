"""Reopen the V56 fitting study. Check the skinned body independently of clothing."""

import json
import sys
from hashlib import sha256
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_whale_tail import CONTROLS
from whale_limbs import OUT, master
from whale_sculpt56 import SHOD, points
from whale_support56 import TAKES, select, set_time
from whale_wardrobe import BASE, inspect


def sample_times(action, step):
    start, end = action.frame_range
    return [*np.arange(start, end, step), end]


def intersections(body, dep):
    tree = BVHTree.FromObject(body, dep)
    hits = tree.overlap(tree)
    if not hits:
        return 0
    faces = body.evaluated_get(dep).data.polygons
    # A shared edge/vertex is part of the same continuous surface.
    return sum(
        i < j and set(faces[i].vertices).isdisjoint(faces[j].vertices) for i, j in hits
    )


def trace(rig, clip):
    action = select(rig, clip)
    track = []
    for t in sample_times(action, 0.2):
        set_time(t)
        track.append(
            [rig.pose.bones[n].head[:] for n in ("hand.R", "foot.L", "foot.R")]
        )
    return np.array(track)


def pads(v):
    result = {}
    for sign, side in ((1, "L"), (-1, "R")):
        foot = v[(sign * v[:, 0] > 0) & (v[:, 2] < 160)]
        for name, lo, hi in (
            ("heel", 180, 242),
            ("arch", 270, 292),
            ("ball", 325, 366),
            ("toes", 366, 415),
        ):
            strip = foot[(-foot[:, 1] > lo) & (-foot[:, 1] <= hi)]
            gap = float(strip[:, 2].min())
            assert 3 < gap < 25 if name == "arch" else -0.25 < gap < 0.60, (
                name,
                side,
                gap,
            )
            result[name + side] = round(gap, 3)
    return result


def inspect_study(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    body = bpy.data.objects[BASE]
    shoe = bpy.data.objects[SHOD]
    rig = body.find_armature()
    assert body["source_v55_sha256"] == sha256(master("v55").read_bytes()).hexdigest()
    assert rig.animation_data.action.name == "V56 Barefoot"
    assert not body.hide_get() and not body.hide_render
    assert shoe.hide_get() and shoe.hide_render and shoe.find_armature() == rig
    report = {
        "mesh": inspect(body),
        "shoeReference": inspect(shoe),
        "source": body["source_v55_sha256"],
        "study": sha256(path.read_bytes()).hexdigest(),
    }
    for ob in (body, shoe):
        for v in ob.data.vertices:
            assert 1 <= len(v.groups) <= 4 and all(g.weight >= 0 for g in v.groups)
        assert all(len(f.vertices) in (3, 4) for f in ob.data.polygons)
    report["mesh"]["quads"] = sum(len(f.vertices) == 4 for f in body.data.polygons)
    slot = rig.animation_data.action_slot.identifier
    clips = sorted(
        a.name
        for a in bpy.data.actions
        if slot in a.slots and a.name not in CONTROLS and not a.name.startswith("V56 ")
    )
    assert len(clips) == 44 and set(TAKES) <= set(clips)
    step = trace(rig, "V56 Step")
    source = trace(rig, "tailGreeting")
    error = np.linalg.norm(step - source, axis=-1).max(axis=0) * 1000
    report["peakDriftMm"] = dict(
        zip(("hand.R", "foot.L", "foot.R"), error.round(4).tolist(), strict=True)
    )
    assert np.all(error < np.array([2.0, 0.4, 0.4])), error
    return (
        body,
        rig,
        ["V56 Barefoot", *(TAKES.get(name, name) for name in clips)],
        report,
    )


def scan(body, rig, poses, subdiv):
    dep = bpy.context.evaluated_depsgraph_get()
    body.modifiers["V56 Surface"].show_viewport = subdiv
    counts, failed, metrics = {}, {}, {}
    for name in poses:
        action = select(rig, name)
        frames = sample_times(action, 0.5 if name.startswith("V56 ") else 1.0)
        counts[name] = len(frames)
        low, high = np.inf, -np.inf
        for f in frames:
            set_time(f)
            hits = intersections(body, dep)
            if hits:
                failed.setdefault(name, []).append((round(float(f), 4), hits))
            coords = points(body.evaluated_get(dep).data.vertices) * 1000
            assert np.isfinite(coords).all()
            z = float(coords[:, 2].min())
            low, high = min(low, z), max(high, z)
            if name == "V56 Barefoot":
                gaps = pads(coords)
                if f == 16:
                    metrics["standingGapsMm"] = gaps
                    metrics["vertices"] = len(coords)
                    side = coords[(coords[:, 2] < 151) & (coords[:, 0] > 0)]
                    metrics["footLengthMm"] = round(float(np.ptp(side[:, 1])), 3)
                    metrics["footWidthMm"] = round(float(np.ptp(side[:, 0])), 3)
            if name == "V56 Kneel" and 60 <= f <= 180:
                x, y, h = coords.T
                contacts = {
                    part + label: round(float(h[(x * sign > 0) & mask].min()), 3)
                    for sign, label in [(1, "L"), (-1, "R")]
                    for part, mask in [("knee", y < -495), ("foot", y > -155)]
                }
                assert all(-0.25 < gap < 0.65 for gap in contacts.values()), (
                    f,
                    contacts,
                )
                if f == 120:
                    metrics["kneelingGapsMm"] = contacts
        metrics.setdefault("floorRangeMm", {})[name] = [round(low, 4), round(high, 4)]
        if low < -0.25 or (high > 0.65 and name not in {"cheer", "jump", "surprise"}):
            failed.setdefault(name, []).append(["floor", low, high])
        if name in failed:
            print(name, failed[name][:4], flush=True)
        print(
            "surface" if subdiv else "cage",
            name,
            len(frames),
            round(low, 3),
            round(high, 3),
            flush=True,
        )
    return {"counts": counts, "metrics": metrics, "failures": failed}


def finish(report, poses):
    for label in ("cage", "surface"):
        result = report[label]
        assert set(result["counts"]) == set(poses)
        print(
            label,
            sum(result["counts"].values()),
            len(result["failures"]),
            "failing takes",
        )
    out = OUT / "v56" / "body-check.json"
    out.parent.mkdir(exist_ok=True, parents=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf8")
    assert not report["cage"]["failures"] and not report["surface"]["failures"], out


def verify():
    body, rig, poses, report = inspect_study(master("v56"))
    for label in ("cage", "surface"):
        report[label] = scan(body, rig, poses, label == "surface")
    finish(report, poses)


if __name__ == "__main__":
    verify()
