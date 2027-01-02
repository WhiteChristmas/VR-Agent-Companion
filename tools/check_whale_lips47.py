"""Delivery checks for the V47 mouth, on top of the V45 posture tests."""

from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_whale_45 import inspect as check_base
from check_whale_face39 import measure
import whale_lips47


def inspect(model, *, greeting_frames=32):
    report = check_base(model)
    assert not any(report["v45"]["lipPairs"].values()), report["v45"]
    mouth = measure()
    assert mouth["samples"] == 841 + greeting_frames and not mouth["intersections"], mouth
    result = whale_lips47.verify(greeting_frames=greeting_frames)
    assert not result["contacts"] and not result["actionContacts"], result
    assert len(result["vowelGridPeak"]) == 5 and not any(result["vowelGridPeak"].values()), result
    return dict(mouth=mouth, lips=result)


if __name__ == "__main__":
    if not bpy.app.background:
        raise RuntimeError("Use a separate background Blender process")
    paths = sys.argv[sys.argv.index("--")+1:]
    if not paths:
        raise ValueError("Supply at least one V47 or newer GLB")
    for path in paths:
        print(path, inspect(Path(path)))
