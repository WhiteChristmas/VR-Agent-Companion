"""Re-import both final V50 assets and check the fitted shapes and animation slots."""

from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_whale_lips47 import inspect as inspect_lips
from check_whale_tail import verify_actions
import whale_drape48
import whale_locks49
import whale_gather50
import whale_pinch41


def inspect(model, *, head_scale=1.0, checks=None):
    checks = checks or {}
    report = inspect_lips(model, **checks.get("v47", {}))
    report.update(
        v48=whale_drape48.verify(),
        v49=whale_locks49.verify(head_scale=head_scale),
        grip=whale_pinch41.verify(),
        v50=whale_gather50.verify(**checks.get("v50", {})),
    )
    tail = verify_actions({"tailGreeting"}, half_steps=True)["tailGreeting"]
    assert tail["samples"] == 126
    assert not any(tail[key] for key in ("lowerFrames", "flukeFrames", "detachedFrames", "obstacleFrames")), (
        tail
    )
    report["greetingTail"] = tail
    return report


if __name__ == "__main__":
    if not bpy.app.background:
        raise RuntimeError("Use a separate background Blender process")
    paths = sys.argv[sys.argv.index("--") + 1 :]
    if not paths:
        raise ValueError("Supply at least one V50 GLB")
    for path in paths:
        print(path, inspect(Path(path)))
