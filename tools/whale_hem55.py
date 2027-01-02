"""V55. Let the seated lining follow the rear lace, including the two side returns."""

import bpy
import numpy as np
from whale_drape import APRON, sculpt, smooth
from whale_hem53 import preserve
from whale_projection55 import project


def drape(a, force=0.31, lift=0.004, push=0.007):
    x, y, z = a.T
    r = abs(x)
    result = a.copy()
    # Sink lace locally in the outer fan, keeping air below the scallops.
    sector = smooth((y + 0.285) / 0.075) * smooth((r - 0.137) / 0.096)
    height = z - 0.0018
    result[:, 2] -= force * sector * 0.023 * np.tanh(height / 0.023) * smooth((0.108 - z) / 0.068)
    # Fold a second layer over the gaps at the sides.
    reach = smooth((r - 0.10) / 0.093) * smooth((0.35 - r) / 0.074)
    reach *= smooth((y + 0.137) / 0.13) * smooth((0.155 - y) / 0.096)
    reach *= smooth((z - 0.008) / 0.049) * smooth((0.223 - z) / 0.102)
    result[:, 0] += np.sign(x) * push * reach
    result[:, 2] += lift * reach
    return result


def patch(a, sink, lift, spread, *, corners=False):
    x, y, z = a.T
    r = abs(x)
    result = a.copy()
    bank = smooth((r - 0.174) / 0.097) * smooth((0.433 - r) / 0.08)
    bank *= smooth((y + 0.13) / 0.12) * smooth((0.286 - y) / 0.113)
    bank *= smooth((0.208 - z) / 0.103) * smooth((z - 0.001) / 0.045)
    result[:, 0] += spread * bank * np.sign(x)
    back = np.exp(-(((r - 0.046) / 0.042) ** 2) - ((y - 0.205) / 0.043) ** 2 - ((z - 0.025) / 0.017) ** 2)
    result[:, 2] += lift * back * smooth((z - 0.004) / 0.01)
    height = z - 0.0019
    lower = smooth((r - 0.123) / 0.091) * smooth((y + 0.285) / 0.07) * smooth((0.050 - z) / 0.034)
    if corners:
        lower = lower * smooth((y + 0.095) / 0.13) * smooth((0.233 - y) / 0.067) * smooth((0.408 - r) / 0.034)
    result[:, 2] -= sink * height * lower
    return result


def apply():
    # Each small pull starts with the clearance from the preceding one.
    # Keep the central fan raised over the shoes. Limit the last drop to
    # the rear corners to avoid crushing the lace over the knees.
    records = []

    def settle(pieces, faces, points):
        for field in (
            drape,
            drape,
            drape,
            lambda p: patch(p, 0.25, 0.005, 0.0085),
            lambda p: patch(p, 0.22, 0.002, 0.0),
            lambda p: patch(p, 0.135, 0.0, 0.0, corners=True),
        ):
            report = {}
            points = preserve(pieces, faces, points, report, shape=field, solve=project, attempts=22)
            records.append(report)
            print("Rear lace", len(records), report, flush=True)
        return points

    apron = bpy.data.objects["Outer skirt"].data.shape_keys.key_blocks[APRON]
    saved = apron.value
    try:
        apron.value = 0
        sculpt(lambda p: p, finish=settle)
    finally:
        apron.value = saved
    return records
