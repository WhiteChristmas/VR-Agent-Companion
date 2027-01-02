"""V53. Extend the seated side returns and ease the lace towards the floor."""

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from whale_drape import APRON, KEY, axes, contact_query, imported_skirt, sculpt, smooth
from whale_rear_hem import rear_coverage
from whale_seat_contacts import sweep


def drape(points):
    """Move the shell, scallops and lining together, in seated metres."""
    x, y, z = points.T
    side = np.abs(x)
    result = points.copy()

    # Bring up the inside of the fold to close the diagonal sight line.
    # Leave the outside crest alone. It already travels quickly on release.
    turn = smooth((side - .13) / .09) * smooth((.324 - side) / .075)
    turn *= smooth((y + .17) / .145) * smooth((.117 - y) / .097)
    turn *= smooth((z - .012) / .052) * smooth((.218 - z) / .105)
    result[:, 2] += .024 * turn
    result[:, 0] += np.sign(x) * .013 * turn
    back = np.exp(-((side - .042) / .044)**2 - ((y - .204) / .039)**2 - ((z - .023) / .017)**2)
    result[:, 2] += .006 * back * smooth((z - .003) / .012)

    # Settle the side fan without flattening the scallop tips. Stop 8 mm
    # ahead of the seated centre to protect the front three-quarter view.
    height = z - .0018
    fan = smooth((side - .288) / .112) * smooth((y + .285) / .092) * smooth((.121 - y) / .162)
    result[:, 2] -= .50 * fan * .033 * np.tanh(height / .033) * smooth((.13 - z) / .1)
    edge = smooth((side - .397) / .062) * smooth(-y / .123) * smooth((y + .285) / .071)
    result[:, 2] -= .16 * edge * .03 * np.tanh(height / .03) * smooth((.09 - z) / .049)
    lip = smooth((side - .218) / .035) * smooth((.128 - y) / .054) * smooth((y + .04) / .08)
    lip *= smooth((.051 - z) / .032) * smooth((.377 - side) / .039)
    result[:, 2] -= .40 * height * lip
    result[:, 1] -= .0018 * lip
    return result


def edge_lengths(points, edges):
    return np.linalg.norm(points[edges[:, 1]] - points[edges[:, 0]], axis=1)


def relax(points, previous, root, faces, groups, poses, conflicts, edges):
    """Resolve the same face pair across many poses without stretching the trim."""
    frames, first, second = np.array(sorted(conflicts)).T
    ids = faces[np.column_stack((first, second))]
    base = np.array([poses[i][0][j] for i, j in zip(frames, ids)])
    maps = np.array([poses[i][1][j] for i, j in zip(frames, ids)])

    def posed(coords):
        xyz = base + np.einsum("ntvij,ntvj->ntvi", maps, coords[ids] - root[ids])
        return xyz[:, 0], xyz[:, 1]

    # Restrict the escape directions to those that already separated
    # these faces in the previous version at this exact half frame.
    a, b = posed(previous)
    original = axes(a, b).transpose(0, 2, 1)
    valid = (b @ original).min(1) > (a @ original).max(1)
    assert valid.any(1).all()
    aliases = groups[ids]
    rows = np.arange(len(ids))
    initial, current = edge_lengths(previous, edges), edge_lengths(points, edges)
    near = np.isin(groups[edges], np.unique(aliases)).any(1)
    active = near | (current < .60 * initial) | (current > 1.25 * initial)
    edges, initial = edges[active], initial[active]

    for _ in range(110):
        a, b = posed(points)
        normals = axes(a, b)
        directions = normals.transpose(0, 2, 1)
        left, right = a @ directions, b @ directions
        gaps = right.min(1) - left.max(1)
        allowed = valid & (np.linalg.norm(normals, axis=2) > .99)
        assert allowed.any(1).all()
        axis = np.where(allowed, gaps, -np.inf).argmax(1)
        left, right = left[rows, :, axis], right[rows, :, axis]
        mid = (left.max(1) + right.min(1))[:, None] / 2
        offset = np.stack((-np.maximum(left - mid + .000007, 0),
                           np.maximum(mid - right + .000007, 0)), axis=1)

        # Pull each separation gradient back through skinning and the
        # drape weight. Early, almost unweighted poses have less leverage.
        gradient = np.einsum("ntvji,nj->ntvi", maps, normals[rows, axis])
        push, weight = np.zeros_like(points), np.zeros(len(points))
        np.add.at(push, aliases, offset[..., None] * gradient)
        np.add.at(weight, aliases, np.sum(gradient**2, axis=3) * (offset != 0))

        # Short lace edges can receive opposing corrections. Bound strain
        # during the solve, so repairing those edges cannot reopen a seam.
        lines = points[edges[:, 1]] - points[edges[:, 0]]
        lengths = np.linalg.norm(lines, axis=1)
        delta = np.clip(lengths, .60 * initial, 1.25 * initial) - lengths
        adjust = np.abs(delta) > 1e-7
        shift = lines[adjust] * (delta[adjust] / lengths[adjust])[:, None]
        ends = groups[edges[adjust]]
        np.add.at(push, ends[:, 0], -.6 * shift)
        np.add.at(push, ends[:, 1], .6 * shift)
        np.add.at(weight, ends, .9)
        points += .90 * push[groups] / np.maximum(weight[groups], .20)[:, None]
        if np.abs(offset).max() < 1e-8 and not adjust.any():
            break


def preserve(pieces, faces, previous, report, *, shape=drape, solve=relax, attempts=9):
    root = np.concatenate([piece[2] for piece in pieces])
    groups, contacts = contact_query(np.concatenate([piece[1] for piece in pieces]), faces)
    sides = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    edges = np.unique(np.sort(sides, axis=1), axis=0)
    scene = bpy.context.scene
    frame = scene.frame_current
    poses = []
    try:
        for base, maps, allowed in sweep(pieces, contacts):
            old = base + np.einsum("nij,nj->ni", maps, previous - root)
            poses.append((base, maps, allowed & contacts(old)))
    finally:
        scene.frame_set(frame)

    target = shape(previous)
    points = target.copy()
    conflicts = set()
    for step in range(attempts):
        added = set()
        for index, (base, maps, allowed) in enumerate(poses):
            posed = base + np.einsum("nij,nj->ni", maps, points - root)
            added.update((index, i, j) for i, j in contacts(posed) - allowed)
        if not added:
            break
        # Keep previously resolved contacts active for the next iteration.
        conflicts.update(added)
        solve(points, previous, root, faces, groups, poses, conflicts, edges)
    else:
        raise ValueError(f"Seated side returns still introduce {len(added)} contacts")

    def normals(coords):
        a, b, c = coords[faces.T]
        return np.cross(b - a, c - a)

    assert (np.sum(normals(points) * normals(previous), axis=1) > 0).all()
    ratio = edge_lengths(points, edges) / edge_lengths(previous, edges)
    correction = np.linalg.norm(points - target, axis=1).max()
    assert ratio.min() > .59 and ratio.max() < 1.26 and correction < .004
    front = previous[:, 1] < -.285
    assert np.max(abs(points[front] - previous[front])) < 1e-7
    assert points[:, 2].min() >= 0 and not (contacts(points) - contacts(previous))
    report.update(samples=len(poses), passes=step, added=0, correctionMm=round(float(1000 * correction), 3),
                  minEdgeRatio=round(float(ratio.min()), 3), maxEdgeRatio=round(float(ratio.max()), 3))
    return points


def apply():
    """Only edit SeatedDrape. Both greeting and standing keys stay untouched."""
    apron = bpy.data.objects["Outer skirt"].data.shape_keys.key_blocks[APRON]
    previous = apron.value
    report = {}
    try:
        apron.value = 0
        sculpt(lambda p: p, finish=lambda *args: preserve(*args, report))
    finally:
        apron.value = previous
    return report


def verify(*, at=173):
    """Recheck a seated hold using the same view angles and rays as V48."""
    scene = bpy.context.scene
    skirt = imported_skirt()
    assert skirt.find_armature().animation_data.action.name == "sitSeiza"
    frame = scene.frame_current_final
    try:
        scene.frame_set(at)
        assert skirt.data.shape_keys.key_blocks[KEY].value == 1
        cloth = skirt.evaluated_get(bpy.context.evaluated_depsgraph_get())
        assert cloth.matrix_world.is_identity
        faces = [f.vertices[:] for f in cloth.data.polygons]
        x, y, z = np.array([v.co[:] for v in cloth.data.vertices]).T
        views = {}
        for degrees in (-45, -30, -20, 0, 20, 30, 45):
            u, v = np.sin(np.radians(degrees)), np.cos(np.radians(degrees))
            rotated = np.column_stack((v*x - u*(y + .277), u*x + v*(y + .277) - .277, z))
            tree = BVHTree.FromPolygons(rotated.tolist(), faces, all_triangles=True)
            view = rear_coverage(tree)
            misses, high = {0: (49, 11), 20: (145, 55), 30: (145, 15), 45: (255, 45)}[abs(degrees)]
            assert view["rays"] == 10268
            assert view["misses"] <= misses and view["above25mm"] <= high, (degrees, view)
            views[degrees] = view
        return dict(frame=at, byAngle=views)
    finally:
        scene.frame_set(int(frame), subframe=frame % 1)
