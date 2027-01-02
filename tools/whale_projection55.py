"""Project colliding triangles back to a single shape key over many skinned poses."""

import numpy as np
from whale_drape import axes
from whale_hem53 import edge_lengths


def project(points, previous, root, faces, groups, poses, conflicts, edges, *, incremental=False):
    """Resolve contacts without separating UV copies or flattening the scallops."""
    frames, first, second = np.array(sorted(conflicts)).T
    ids = faces[np.column_stack((first, second))].reshape(-1, 6)
    base = np.array([poses[i][0][j] for i, j in zip(frames, ids)])
    maps = np.array([poses[i][1][j] for i, j in zip(frames, ids)])
    rows = np.arange(len(ids))

    def posed(coords):
        return base + np.einsum("nvij,nvj->nvi", maps, coords[ids] - root[ids])

    old = posed(previous)
    original = axes(old[:, :3], old[:, 3:]).transpose(0, 2, 1)
    valid = (old[:, 3:] @ original).min(1) > (old[:, :3] @ original).max(1)
    # On an intermediate pull a pair may still overlap. In that case
    # choose its shallowest exit, then keep that side for the next pull.
    if incremental:
        valid[~valid.any(1)] = True
    else:
        assert valid.any(1).all()
    aliases = groups[ids]
    # The first two axes use one triangle's normal. Each remaining
    # direction is the cross product of an edge from each triangle.
    starts = np.array([(0, 1), (3, 4)] + [(i, j) for i in range(3) for j in range(3, 6)])
    ends = starts - starts % 3 + (starts + 1) % 3
    initial = edge_lengths(previous, edges)
    current = edge_lengths(points, edges)
    near = np.isin(groups[edges], np.unique(aliases)).any(1)
    active = near | (current < 0.61 * initial) | (current > 1.24 * initial)
    edges, initial = edges[active], initial[active]
    patch = faces[np.isin(groups[faces], np.unique(aliases)).any(1)]

    def area(coords):
        a, b, c = coords[patch.T]
        return np.cross(b - a, c - a)

    normal = area(previous)
    reference = np.linalg.norm(normal, axis=1)
    normal /= reference[:, None]
    for iteration in range(64 if incremental else 96):
        xyz = posed(points)
        normals = axes(xyz[:, :3], xyz[:, 3:])
        dot = xyz @ normals.transpose(0, 2, 1)
        gap = dot[:, 3:].min(1) - dot[:, :3].max(1)
        axis = np.where(valid, gap, -np.inf).argmax(1)
        depth = 0.000004 - gap[rows, axis]
        lines = points[edges[:, 1]] - points[edges[:, 0]]
        lengths = np.linalg.norm(lines, axis=1)
        error = np.clip(lengths, 0.61 * initial, 1.24 * initial) - lengths
        adjust = np.abs(error) > 1e-8
        loss = 0.18 * reference - np.sum(area(points) * normal, axis=1)
        flatten = loss > 1e-12
        if depth.max() < 1e-8 and not adjust.any() and not flatten.any():
            break
        pick = depth > 1e-8
        row = rows[pick]
        direction = normals[pick, axis[pick]]
        a = xyz[pick]
        choice = axis[pick] % 11
        k = np.arange(len(row))
        left = dot[pick, :3, axis[pick]].argmax(1)
        right = dot[pick, 3:, axis[pick]].argmin(1) + 3
        v = a[k, right] - a[k, left]
        start, stop = starts[choice], ends[choice]
        e, f = (a[k[:, None], stop] - a[k[:, None], start]).transpose(1, 0, 2)
        norm = np.sum(np.cross(e, f) * direction, axis=1)
        # Differentiate the distance along the moving separating plane.
        # The cross product changes as the two defining edges turn. Including
        # this term keeps corrections local even on long narrow triangles.
        assert np.min(abs(norm), initial=1.0) > 1.0e-18
        v = (v - direction * (v * direction).sum(1)[:, None]) / norm[:, None]
        grad = np.zeros_like(a)
        grad[k, left] -= direction
        grad[k, right] += direction
        for j, g in enumerate((np.cross(f, v), np.cross(v, e))):
            grad[k, start[:, j]] -= g
            grad[k, stop[:, j]] += g
        # Backpropagate through joint transforms and the current key weight.
        grad = np.einsum("nvji,nvj->nvi", maps[pick], grad)
        strength = (grad**2).sum(2)
        move = grad * (depth[pick] / np.maximum(strength.sum(1), 1e-10))[:, None, None]
        weight = np.sqrt(strength)
        push, count = np.zeros_like(points), np.zeros(len(points))
        np.add.at(push, aliases[pick], move * weight[:, :, None])
        np.add.at(count, aliases[pick], weight)
        shift = lines[adjust] * (error[adjust] / lengths[adjust])[:, None]
        end = groups[edges[adjust]]
        np.add.at(push, end[:, 0], -0.55 * shift)
        np.add.at(push, end[:, 1], 0.55 * shift)
        np.add.at(count, end, 1.0)
        if flatten.any():
            idx = patch[flatten]
            a, b, c = points[idx.T]
            n = normal[flatten]
            grad = np.stack([np.cross(b - c, n), np.cross(c - a, n), np.cross(a - b, n)], axis=1)
            delta = loss[flatten] / np.sum(grad**2, axis=(1, 2))
            np.add.at(push, groups[idx], grad * delta[:, None, None])
            np.add.at(count, groups[idx], 1.0)
        move = push / np.maximum(count, 0.01)[:, None]
        points += (
            move * np.minimum(0.98, 0.00045 / np.maximum(np.linalg.norm(move, axis=1), 1e-9))[:, None]
        )[groups]
