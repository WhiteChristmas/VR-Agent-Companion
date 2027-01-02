"""Recheck delivered greeting poses after desktop and headset processing."""

import json
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_whale_50 import inspect as inspect_base
import whale_grip52
import whale_proportions54


def inspect(model, version):
    checks = {}
    if version == "--v55":
        import whale_greeting55

        checks = whale_greeting55.CHECKS
    calibrated = version in {"--v54", "--v55"}
    report = inspect_base(
        model, head_scale=whale_proportions54.SIZE if calibrated else 1.0, checks=checks
    )
    report["v52"] = whale_grip52.verify()
    if version == "--v53" or calibrated:
        import whale_cloth53

        report["v53"] = whale_cloth53.verify()
    if calibrated:
        report["v54"] = whale_proportions54.verify(**checks.get("v54", {}))
    if version == "--v55":
        report["v55"] = whale_greeting55.verify()
    return report


if __name__ == "__main__":
    if not bpy.app.background:
        raise RuntimeError("Use a separate background Blender process")
    args = sys.argv[sys.argv.index("--") + 1:]
    if len(args) < 2 or args[0] not in {"--v52", "--v53", "--v54", "--v55"}:
        raise ValueError("Supply --v52, --v53, --v54 or --v55 and at least one standard GLB")
    for path in args[1:]:
        print(path, json.dumps(inspect(Path(path), args[0]), ensure_ascii=False))
