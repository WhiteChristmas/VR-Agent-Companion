"""The barefoot V56 last. Build two closed feet into the open shin loops, in mm."""

import itertools
from math import cos, exp, pi, sin

# Front/instep and back/sole (depth, height), half width, side bias.
# The first rings wrap around the shin; the last ones cross the metatarsals.
SECTIONS = (
    (256, 153, 196, 152, 22.5, 1.4),
    (255, 141, 195, 140, 22.2, 1.0),
    (255, 129, 194, 128, 22.6, 0.6),
    (256, 118, 193, 116, 23.6, 0.3),
    (259, 108, 192, 105, 24.6, 0),
    (263, 99, 191, 95, 25.7, 0),
    (268, 92, 189, 84, 26.2, 0),
    (275, 85, 186, 73, 25.6, 0),
    (282, 79, 182, 62, 24.8, 0),
    (289, 74, 178, 51, 25.5, 0),
    (296, 69, 176, 41, 26.5, 0),
    (302, 65, 175, 31, 27.0, 0),
    (307, 61, 176, 22, 27.7, 0),
    (312, 57, 179, 14, 28.4, 0),
    (316, 54, 184, 7, 29.3, 0),
    (320, 51, 191, 2, 30.1, 0),
    (323, 49, 200, 0, 30.6, 0),
    (326, 47, 211, 0, 31.2, 0),
    (329, 45, 224, 0, 31.7, 0),
    (332, 43, 238, 0, 32.5, 0),
    (335, 41.5, 252, 1.8, 33.6, 0),
    (338, 40, 267, 4.7, 35.3, 0),
    (341, 39, 282, 6.6, 37, 0),
    (344, 38, 297, 5.6, 38.6, -0.3),
    (347, 37, 311, 2.7, 40.3, -0.6),
    (350, 36, 323, 0.6, 42.3, -0.9),
    (353, 35.2, 334, 0, 44.1, -1.2),
    (356, 34.4, 343, 0, 45.0, -1.5),
    (359, 33, 352, 0, 45.0, -1.9),
    (362, 31, 359, 0.6, 44.7, -2.2),
)


def smooth(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def oval(t, power):
    return (1 if t >= 0 else -1) * abs(t) ** power


def ring_points(section):
    fore, high, rear, low, span, bias = section
    # Round the ankle, broaden the underside at both load-bearing pads.
    flat = smooth((27 - low) / 27)
    for k in range(32):
        a = k * pi / 16
        u, v = sin(a), cos(a)
        across = oval(u, 1 - 0.19 * flat)
        mix = 0.5 + 0.5 * oval(v, 1 - 0.21 * flat)
        depth = rear + (fore - rear) * mix
        z = low + (high - low) * mix
        arch = exp(-(((depth - 283) / 38) ** 2))
        # Inner ankle is higher and slightly further forward than the outer.
        knob = exp(
            -(((z - (85 - 8 * u)) / 14) ** 2) - ((depth - (222 - 8 * u)) / 22) ** 2
        )
        x = bias + across * (span + 4.2 * knob)
        x += arch * smooth(-u) * smooth((50 - z) / 42) * 6.5
        z += arch * smooth((0.42 - u) / 1.1) * smooth((47 - z) / 41) * 13.5
        z -= flat * max(0.0, -v) ** 4 * (2.6 + 2 * abs(u))
        # Broad contact pads, not a zero-area tangent. Retain the outside rail.
        z = max(z, 0.0)
        z -= smooth((depth - 307) / 53) * smooth((z - 11) / 19) * u * 3.2
        # Short fifth ray, long second. Keep the dorsal plane taller medially.
        edge = smooth((rear - 245) / 114)
        depth -= edge * (12.8 * u + 6.2 * u * u)
        z -= edge * smooth((z - 4) / 21) * (3.1 * u + 1.1 * u * u)
        # Break the instep into low metatarsal ridges. Thin the Achilles
        # immediately above the heel so it has a readable rear silhouette.
        tendon = exp(-(((z - 88) / 34) ** 2) - ((depth - 201) / 18) ** 2)
        x -= 3.2 * u * tendon
        depth -= 2.7 * exp(-((x / 7) ** 2)) * tendon
        x += 2.0 * u * exp(-(((depth - 211) / 29) ** 2) - ((z - 31) / 28) ** 2)
        ridge = exp(-(((depth - 321) / 44) ** 2)) * smooth((z - 20) / 16)
        z += ridge * (
            1.4 * exp(-(((x + 16) / 9) ** 2))
            + 1.1 * exp(-(((x + 3) / 7) ** 2))
            + 0.78 * exp(-(((x - 11) / 6) ** 2))
        )
        z += (
            0.9
            * exp(-(((depth - 275) / 19) ** 2) - ((x + 8) / 6) ** 2)
            * smooth((z - 49) / 26)
        )
        z += (
            1.9
            * exp(-(((depth - 349) / 12) ** 2) - ((x + 32) / 11) ** 2)
            * smooth((z - 9) / 15)
        )
        z += exp(-(((depth - 279) / 42) ** 2)) * smooth((24 - z) / 12) * (2.7 - 2.5 * u)
        # The thin outer edge may approach the ground while the inside arches.
        x += 3.4 * arch * smooth(-u) * smooth((51 - z) / 23)
        x += 1.7 * exp(-(((depth - 295) / 33) ** 2)) * smooth(u)
        x += 0.87 * exp(-(((depth - 331) / 22) ** 2)) * u
        x += 1.75 * exp(-(((depth - 343) / 18) ** 2)) * min(0, u)
        x += (
            1.4
            * exp(-(((depth - 214) / 16) ** 2))
            * exp(-(((z - 86 + 7 * u) / 12) ** 2))
            * u
        )
        depth -= 2.1 * exp(-(((depth - 183) / 15) ** 2) - ((z - 31) / 17) ** 2)
        depth += 2.1 * exp(-(((depth - 195) / 23) ** 2) - ((z - 71) / 22) ** 2)
        z += 1.5 * exp(-(((depth - 291) / 22) ** 2)) * smooth((z - 36) / 23)
        z -= 1.75 * exp(-(((depth - 327) / 24) ** 2)) * smooth((z - 23) / 14)
        z -= 0.65 * smooth((6 - z) / 6) * smooth((abs(depth - 281) - 26) / 25)
        z = max(0.0, z)
        # A soft recess on either side of the ankle bone.
        x -= 1.7 * u * exp(-(((depth - 218) / 28) ** 2) - ((z - 58) / 11) ** 2)
        yield x, depth, z


def build(bm, body, side):
    sign = 1 if side == "L" else -1
    centre = 96 if sign > 0 else 89.5
    weights = bm.verts.layers.deform.active
    shapes = list(bm.verts.layers.shape.values())
    groups = [
        body.vertex_groups[n + "." + side].index for n in ("lower_leg", "foot", "toes")
    ]

    def point(x, t, z):
        co = (sign * (centre + x) * 0.001, -t * 0.001, z * 0.001)
        v = bm.verts.new(co)
        for layer in shapes:
            v[layer] = co
        shin = smooth((z - 74) / 100) * smooth((305 - t) / 52)
        toe = smooth((t - 325) / 42)
        for idx, w in zip(groups, (shin, 1 - shin - toe, toe), strict=True):
            if w > 0:
                v[weights][idx] = w
        return v

    def bridge(start, end):
        assert len(start) == len(end)
        for i in range(len(start)):
            bm.faces.new((start[i - 1], start[i], end[i], end[i - 1]))

    rim = {
        v for v in bm.verts if v.is_boundary and v.co.z < 0.175 and v.co.x * sign > 0
    }
    assert len(rim) == 32, (side, len(rim))
    loop = [min(rim, key=lambda v: v.co.y)]
    while len(loop) < len(rim):
        v = loop[-1]
        nxt = [
            e.other_vert(v)
            for e in v.link_edges
            if e.is_boundary and e.other_vert(v) not in loop
        ]
        loop.append(max(nxt, key=lambda p: sign * p.co.x))

    for section in SECTIONS:
        ring = [point(*p) for p in ring_points(section)]
        bridge(loop, ring)
        loop = ring

    # Five sockets fan out from a continuous ball. Shared web edges stay
    # manifold as the toes separate. Larger digits get more radial segments.
    cuts = (0, 4, 7, 10, 12, 14)
    widths = (-45.0, -17.8, 0.8, 16.9, 30.6, 43.0)
    lengths = (38.0, 31.3, 26.4, 21.6, 16.5)
    sizes = (22.65, 18.4, 16.5, 14.9, 13.1)

    def root(x):
        return 381.0 - 0.0069 * (x + 18) ** 2

    cols = []
    for i, (a, b) in enumerate(itertools.pairwise(cuts)):
        cols.extend(
            widths[i] + (widths[i + 1] - widths[i]) * (k - a) / (b - a)
            for k in range(a, b)
        )
    cols.append(widths[-1])

    def height(x):
        return 15.6 - (x + 45) * 0.069

    top, bottom = [], []
    for j, x in enumerate(cols):
        edge = abs((x + 1.7) / 44.3)
        half = (12.6 - 4.0 * edge**4) * (1.0 - (x + 45) * 0.0035)
        top.append(point(x, root(x), height(x) + half))
        bottom.append(point(x, root(x), height(x) - half))
    web = [point(x, root(x) - 0.8, height(x)) for x in widths]
    # The final cross section starts at the medial edge and runs over the dorsum.
    mouth = top + [web[-1]] + bottom[::-1] + [web[0]]
    loop = loop[-7:] + loop[:-7]
    for t in (0.285, 0.51, 0.64):
        ring = []
        for u, v in zip(loop, mouth, strict=True):
            p = u.co.lerp(v.co, t) * 1000
            ring.append(point(sign * p.x - centre, -p.y, p.z))
        bridge(loop, ring)
        loop = ring
    bridge(loop, mouth)
    for i, (a, b) in enumerate(itertools.pairwise(cuts)):
        loop = top[a : b + 1] + [web[i + 1]] + bottom[a : b + 1][::-1] + [web[i]]
        cx = 0.5 * (widths[i] + widths[i + 1])
        half = 0.5 * (widths[i + 1] - widths[i])

        # Insert an extra edge along each toe segment. The nail bed
        # runs across the broad upper plane rather than around the pad.
        def connect(prev, r):
            for j, u in enumerate(prev):
                v = prev[(j + 1) % len(prev)]
                k = 2 * j
                bm.faces.new((u, v, r[k + 1]))
                bm.faces.new((u, r[k + 1], r[k]))
                bm.faces.new((v, r[(k + 2) % len(r)], r[k + 1]))

        count = len(loop) * 2
        drift = (4.55, 4.25, 3.85, 2.84, 1.47)[i]
        tilt = (0.07, 0.095, 0.135, 0.175, 0.205)[i]
        layers = (
            (0.080, 0.952, 1.00, 1.7),
            (0.165, 0.942, 0.982, 2.95),
            (0.245, 0.965, 0.971, 2.9),
            (0.318, 0.973, 0.959, 2.85),
            (0.380, 0.939, 0.900, 2.4),
            (0.416, 0.921, 0.88, 1.6),
            (0.468, 0.927, 0.907, 0.9),
            (0.503, 0.953, 0.935, 0.16),
            (0.527, 0.961, 0.94, 0),
            (0.546, 0.966, 0.94, 0),
            (0.561, 0.972, 0.944, 0),
            (0.583, 0.98, 0.938, 0),
            (0.62, 0.992, 0.925, 0),
            (0.71, 1.0, 0.909, 0),
            (0.808, 0.982, 0.888, 0.39),
            (0.852, 0.951, 0.86, 1.03),
            (0.868, 0.935, 0.84, 1.38),
            (0.885, 0.911, 0.808, 1.87),
            (0.912, 0.875, 0.733, 2.8),
            (0.95, 0.745, 0.613, 4.3),
            (0.983, 0.512, 0.402, 6.7),
            (1.0, 0.25, 0.204, 8.7),
        )
        for index, (t, scale, thickness, pad) in enumerate(layers):
            ring = []
            h = sizes[i] * thickness
            for j in range(count):
                theta = 2 * pi * (j - (b - a)) / count
                u, v = sin(theta), cos(theta)
                u = oval(u, 0.788)
                if v > 1.0e-5:
                    radial = {
                        24: (0, 0.32, 0.54, 0.615, 0.693, 0.898),
                        20: (0, 0.39, 0.545, 0.62, 0.728),
                        16: (0, 0.454, 0.576, 0.692),
                    }[count]
                    k = abs(j - (b - a))
                    k = min(k, count - k)
                    factor = smooth((t - 0.2) / 0.27) * smooth((1.0 - t) / 0.09)
                    u = u * (1 - factor) + (1 if u >= 0 else -1) * radial[k] * factor
                    v = (1 - abs(u) ** 2.6) ** 0.5
                # The tips bend in towards the second toe. The little toe
                # rolls slightly out. Each nail bed stays part of the skin.
                x = cx + u * (half - 0.21) * (scale + 0.025 * (1 - t)) + t * drift
                slope = -0.0112 * (cx + 18)
                depth = (
                    root(cx)
                    + t * lengths[i]
                    + u * half * scale * (slope * (1 - t) ** 1.7 - tilt * t)
                )
                z = 0.5 * h * (1 + oval(v, 0.78)) + pad * (sizes[i] / sizes[0])
                z = max(0.0, z - 1.1 * max(-v, 0.0) ** 3)
                z += (
                    (0.50 if i == 0 else 1.55) * exp(-(((t - 0.275) / 0.108) ** 2))
                    - 0.67 * exp(-(((t - 0.408) / 0.041) ** 2))
                ) * max(v, 0.0)
                z += (-1 if i < 2 else 1) * u * v * tilt * 2.2
                if v > 0:
                    box = max(
                        abs(u) / (0.576 if count == 16 else 0.618),
                        abs((t - 0.707) / 0.161),
                    )
                    bevel = exp(-(((box - 1) / 0.077) ** 2))
                    nail = smooth((1.0 - box) / 0.098)
                    z += (0.61 * nail - 0.65 * bevel + 1.56 * (1 - v) * nail) * min(
                        1.0, sizes[i] / 18
                    )
                    depth -= (
                        (1 - u * u)
                        * exp(-(((t - 0.56) / 0.138) ** 2))
                        * (1.8 if i == 0 else 0.85)
                    )
                    depth += (1 - u * u) * exp(-(((t - 0.845) / 0.076) ** 2)) * 0.36
                    z -= (
                        max(0.0, v - 0.3)
                        * smooth((t - 0.635) / 0.24)
                        * smooth((1 - t) / 0.10)
                        * 0.4
                    )
                ring.append(point(x, depth, max(0, z)))
            if index == 0:
                connect(loop, ring)
            else:
                bridge(loop, ring)
            loop = ring
        pole = point(cx + drift, root(cx) + lengths[i] + 0.33, 0.472 * sizes[i])
        for j in range(0, len(loop), 2):
            bm.faces.new((loop[j - 1], loop[j], loop[(j + 1) % len(loop)], pole))
