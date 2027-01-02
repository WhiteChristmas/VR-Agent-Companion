"""V50. Preserve the upper lip under overlapping vowel and emotion weights."""

from collections import Counter

import numpy as np

from check_whale_face39 import measure, poses
from whale_face39 import current
from whale_lips47 import VOWELS, brush, lip_sampler

GAINS = {"EA_angry_mouth": .20, "EA_sad_mouth": .26}
EMOTIONS = (*GAINS, "EA_happy_mouth", "EA_relaxed_mouth", "EA_surprised_mouth")


def bake(src):
    # A muted V47 study must remain available as a baseline.
    weight = src.extras.get("lips47", {}).get("weight", 0)
    if not weight:
        return
    node = next(n for n in src.doc["nodes"] if n["name"] == "Head")
    mesh = src.doc["meshes"][node["mesh"]]
    lips = mesh["primitives"][4]
    targets = dict(zip(mesh["extras"]["targetNames"], lips["targets"], strict=True))
    # Read the staged V47 surface. current consumes a pending write, so
    # restore it verbatim before touching the two emotion channels.
    index = lips["attributes"]["POSITION"]
    rest = current(src, index)
    src.replace(index, "3f", rest)
    faces = np.array(src.read(lips["indices"], "H")).reshape(-1, 3)
    cheek = mesh["primitives"][0]["attributes"]["POSITION"]
    _, fixed = brush(np.array(rest), faces, set(src.read(cheek, "3f")))

    # At full opening the centre is pushed up against the cheek seam by
    # both shapes. Ease only the upward part of the emotion displacement.
    x, height, _ = np.array(rest).T
    inset = np.exp(-(x/.0065)**2-((height-1.457)/.007)**2)
    inset[fixed] = 0
    maximum = {}
    for name, gain in GAINS.items():
        index = targets[name]["POSITION"]
        shape = np.array(current(src, index))
        delta = weight*gain*inset*np.maximum(shape[:, 1], 0)
        assert not delta[fixed].any()
        shape[:, 1] -= delta
        src.replace(index, "3f", shape.tolist())
        maximum[name] = round(float(delta.max())*1000, 3)
    src.extras["emotion50"] = dict(weight=weight, maxMm=maximum)


def combinations(emotions):
    for emotion in emotions:
        for vowel in VOWELS:
            for a in range(11):
                for b in range(11):
                    yield emotion+"/"+vowel, {emotion: a/10, vowel: b/10}


def mouth_poses(keys):
    yield from poses(keys)
    yield from combinations(GAINS)


def verify(*, greeting_frames=32):
    _, pairs = lip_sampler()
    samples, peak = Counter(), {}
    for label, weights in combinations(EMOTIONS):
        samples[label] += 1
        peak[label] = max(peak.get(label, 0), pairs(weights))
    assert len(samples) == 25 and sum(samples.values()) == 3025
    assert not any(peak.values()), peak
    mouth = measure(mouth_poses)
    assert mouth["samples"] == 2051 + greeting_frames and not mouth["intersections"], mouth
    return dict(samples=sum(samples.values()), gridPeak=peak, mouth=mouth)
