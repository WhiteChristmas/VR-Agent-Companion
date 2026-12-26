"""Build the local animated GLB from the user's existing refined model.

Run from the repository root with bridge's Python (only NumPy is needed).
Positions use the original, unrotated Y-up mesh space, +Z toward the face.
"""
from pathlib import Path
import json
import struct

import numpy as np
from companion_props import props
from naiwa_limbs import SHOULDER, arms, limbs, normals, torso

ASSETS = Path(__file__).resolve().parents[1] / "app/src/main/assets"
SOURCE = ASSETS / "naiwa-refined.glb"
import subprocess
import sys

# Bake visible geometry so the headset never needs to seek a paused animation.
if len(sys.argv) == 1:
    for outfit in range(6):
        subprocess.run([sys.executable, __file__, str(outfit)], check=True)
    sys.exit(0)
character = sys.argv[1] if sys.argv[1] in ("whale", "dragon") else None
if character:
    variant = 0
    TARGET = ASSETS / (character + ".glb")
    g = dict(asset={"version":"2.0"}, scene=0, meshes=[], accessors=[], bufferViews=[],
             materials=[{}, dict(pbrMetallicRoughness=dict(metallicFactor=0, roughnessFactor=.65))])
    data = bytearray()
else:
    variant = int(sys.argv[1])
    TARGET = ASSETS / ("naiwa-animated.glb" if not variant else f"naiwa-animated-{variant}.glb")
    with SOURCE.open("rb") as src:
        assert src.read(4) == b"glTF"
        src.seek(12)
        length, tag = struct.unpack("<I4s", src.read(8))
        assert tag == b"JSON"
        g = json.loads(src.read(length))
        length, tag = struct.unpack("<I4s", src.read(8))
        assert tag == b"BIN\0"
        data = bytearray(src.read(length))

def positions(i):
    a = g["accessors"][i]
    v = g["bufferViews"][a["bufferView"]]
    assert a["type"] == "VEC3" and a["componentType"] == 5126 and "byteStride" not in v
    return np.frombuffer(data, "<f4", a["count"] * 3, v["byteOffset"] + a.get("byteOffset", 0)).reshape(-1, 3).copy()


def add(values, kind, *, integer=False, bounds=False, indices=False):
    arr = np.asarray(values, dtype="<u4" if indices else "<u2" if integer else "<f4")
    assert np.isfinite(arr).all()
    data.extend(bytes(-len(data) % 4))
    view = dict(buffer=0, byteLength=arr.nbytes, byteOffset=len(data))
    data.extend(arr.tobytes())
    a = dict(bufferView=len(g["bufferViews"]), count=len(arr), type=kind, componentType=5125 if indices else 5123 if integer else 5126)
    if bounds:
        a.update(min=[float(arr.min())], max=[float(arr.max())])
    g["bufferViews"].append(view)
    g["accessors"].append(a)
    return len(g["accessors"]) - 1


nodes, index, pivots = [], {}, {}


def bone(name, parent, *point):
    pivots[name] = np.array(point, dtype=float)
    offset = pivots[name] - pivots.get(parent, 0)
    index[name] = len(nodes)
    if parent:
        nodes[index[parent]].setdefault("children", []).append(len(nodes))
    nodes.append(dict(name=name, translation=offset.tolist()))


bone("hips", None, 0, 1.42, 0)
bone("chest", "hips", 0, 2.04, 0)
bone("head", "chest", 0, 3.94, .03)
bone("jaw", "head", 0, 4.00 if character else 4.525, .78)
bone("belly", "chest", 0, 2.48, .4)
for side, sign in (("L", -1), ("R", 1)):
    for part in ("arm", "elbow", "hand"):
        bone(part+side, "chest", *(SHOULDER * [sign,1,1]))
    bone("leg"+side, "hips", .57*sign, 1.47, 0)
    bone("foot"+side, "leg"+side, .65*sign, .31, 0)
    bone("eye"+side, "head", .255*sign, 4.32 if character else 4.75, .62)
    bone("pupil"+side, "eye"+side, .29*sign, 4.76, .68)


def smooth(x, lo, hi):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t*t*(3-2*t)


bone("room", "hips", 0, 0, 0)


def bind(mesh, prim):
    attr = prim["attributes"]
    xyz = positions(attr["POSITION"])
    x, y, z = xyz.T
    u = abs(x)
    w = np.zeros((len(x), len(nodes)))
    if mesh != "Naiwa_Body":
        part, side = mesh.split(".")
        w[:, index[part.lower()+side]] = 1
    elif prim["material"] == 2:
        w[:, index["jaw"]] = 1
    else:
        head = smooth(y, 3.60, 4.22)
        trunk = smooth(y, 1.43, 2.33)
        legs = (1-trunk)*(1-smooth(y, 1.02, 1.64))
        foot = 1-smooth(y, .20, .53)
        belly = smooth(z, .45, 1.12) * (1-smooth(y, 2.8, 3.58)) * trunk
        lip = (1-smooth(u, .12, .25))*smooth(z, .71, .81)*(1-smooth(abs(y-4.525), .009, .053))
        w[:, index["head"]] = head - lip
        w[:, index["jaw"]] = lip
        w[:, index["hips"]] = 1-trunk-legs
        w[:, index["chest"]] = trunk*(1-head)-belly
        w[:, index["belly"]] = belly
        for side, mask in (("L", x<0), ("R", x>=0)):
            w[:, index["leg"+side]] = mask * legs * (1-foot)
            w[:, index["foot"+side]] = mask * legs * foot
    joints = np.argsort(-w, axis=1)[:, :4]
    weights = np.take_along_axis(w, joints, axis=1).clip(0)
    assert np.allclose(weights.sum(axis=1), 1, atol=1e-4)
    weights /= weights.sum(axis=1, keepdims=True)
    joints[weights == 0] = 0
    attr["JOINTS_0"] = add(joints, "VEC4", integer=True)
    attr["WEIGHTS_0"] = add(weights, "VEC4")
    attr.pop("TEXCOORD_0", None)  # Vertex colors only. Keep all primitive layouts identical.
    for key in ("JOINTS_0","WEIGHTS_0"):
        g["bufferViews"][g["accessors"][attr[key]]["bufferView"]]["target"] = 34962
    prim.pop("targets", None)


def geometry(xyz, normal, colors, triangles):
    attr = {key:add(arr,"VEC3") for key,arr in
            (("POSITION",xyz), ("NORMAL",normal), ("COLOR_0",colors))}
    return dict(attributes=attr, indices=add(triangles.flatten(),"SCALAR",indices=True), material=1)


prims = []
for mesh in g["meshes"]:
    for prim in mesh["primitives"]:
        if mesh["name"] == "Naiwa_Body" and prim["material"] == 1:
            attr = prim["attributes"]
            a = g["accessors"][prim["indices"]]
            assert a["componentType"] == 5123
            offset = g["bufferViews"][a["bufferView"]]["byteOffset"]
            faces = np.frombuffer(data, "<u2", a["count"], offset).astype(int).reshape(-1,3)
            prim = geometry(*torso(positions(attr["POSITION"]),positions(attr["COLOR_0"]),faces))
        bind(mesh["name"], prim)
        prims.append(prim)
for side, sign in ([] if character else (("L",-1),("R",1))):
    for part, xyz, faces, color in limbs(sign):
        xyz += pivots[part+side]
        prim = geometry(xyz, normals(xyz,faces), np.tile(color,(len(xyz),1)), faces)
        bind(part+"."+side, prim)
        prims.append(prim)
if character:
    from companions import shapes
    for joint, (xyz, faces, color) in shapes(character):
        prim = geometry(xyz, normals(xyz, faces), np.tile(color, (len(xyz), 1)), faces)
        bind(joint, prim)
        prims.append(prim)
for group, (xyz, faces, color) in props():
    if group not in (("", "cap", "cans")[variant % 3], "room" if variant >= 3 else ""):
        continue
    prim = geometry(xyz, normals(xyz, faces), np.tile(color, (len(xyz), 1)), faces)
    bind("room." if group == "room" else "head.", prim)
    prims.append(prim)
inv = np.tile(np.eye(4), (len(nodes), 1, 1))
inv[:, 3, :3] = -np.array(list(pivots.values()))
g["skins"] = [dict(name="NaiwaRig", joints=list(range(len(nodes))), skeleton=0, inverseBindMatrices=add(inv,"MAT4"))]
g["meshes"] = [dict(name=character or "Naiwa", primitives=prims)]
nodes.append(dict(name=character or "Naiwa", mesh=0, skin=0))
g["scenes"] = [dict(nodes=[len(nodes)-1])]
nodes[-1]["children"] = [0]
g["nodes"] = nodes
g["animations"] = []


def quat(x, y, z):
    a, b, c = np.deg2rad([x,y,z]) / 2
    i,j,k = np.sin([a,b,c])
    u,v,w = np.cos([a,b,c])
    return [i*v*w-u*j*k, u*j*w+i*v*k, u*v*k-i*j*w, u*v*w+i*j*k]


def pose(name, t, seconds):
    p = t/seconds
    def sin(n=1):
        return np.sin(2*np.pi*p*n)
    def pulse(center, width):
        return .5+.5*np.cos(np.pi*min(1, abs(p-center)/width))
    def blink_at(at):
        return pulse(at, .115/seconds)

    tracks = {}
    def track(node, path, value):
        tracks[node, path] = value
    def rot(node, x=0, y=0, z=0):
        track(node, "rotation", quat(x,y,z))
    def move(node, x=0, y=0, z=0):
        track(node, "translation", np.array(nodes[index[node]]["translation"])+[x,y,z])

    blink = blink_at(.68)
    gaze = 0
    opening = 0
    breath = sin()
    bounce = 0
    if name == "idle":
        blink += blink_at(.23)
        gaze = pulse(.34,.13)-pulse(.79,.12)
        rot("head", 2*sin(2), 12*gaze, 4*sin())
        breath = sin(2)
    elif name == "peek":
        gaze = pulse(.27,.22)-pulse(.73,.23)
        rot("chest", 5*sin()**2, 8*gaze, -5*gaze)
        rot("head", -4*sin(), 18*gaze, 7*gaze)
    elif name == "sleep":
        blink = .96*pulse(.5,.48)**.25
        rot("head", 19*blink, 4*sin(), 10*blink)
        rot("chest", 6*blink)
        opening = .28*pulse(.58,.19)
    elif name == "stretch":
        a = pulse(.52,.46)
        rot("chest", -8*a)
        rot("head", -14*a, 9*sin())
        blink = a
        opening = .87*pulse(.5,.33)
        bounce = a
    elif name == "listen":
        rot("head", 5+2*sin(2), -12+4*sin(), -13+2*sin())
        rot("chest", 5+2*sin())
        gaze = .35
    elif name == "nod":
        rot("head", 16*sin(2), 0, 3*sin())
        rot("chest", 3*sin(2))
    elif name == "shake":
        rot("head", -3*sin(), 22*sin(3), 4*sin(3))
        gaze = -.6*sin(3)
    elif name == "think":
        gaze = .8*sin()
        rot("head", -11+4*sin(2), 13*sin(), 9*sin())
    elif name == "work":
        rot("head", 8+5*sin(3), 11*sin())
        rot("chest", 3+1.5*sin(3))
        bounce = .46*sin(4)
    elif name in ("talk","chat","explain","gaga","laugh"):
        opening = (.55-.45*np.cos(2*np.pi*p*6))*(.68+.31*sin(2))
        rot("head", 5*sin(3), 8*sin(), 3*sin(2))
        if name == "chat":
            rot("chest", 3*sin(2), 6*sin())
            bounce = .4*sin(3)
        elif name == "explain":
            rot("head", -6*sin(2), -12*sin(), 6*sin())
        elif name == "gaga":
            beat = pulse(.09,.09)-pulse(.24,.08)
            finish = pulse(.79,.2)
            opening = max(pulse(at,width) for at,width in [(.09,.08),(.24,.07),(.41,.10),(.6,.09),(.81,.16)])
            rot("head", 8*abs(beat)-17*finish, 10*beat, 6*beat)
            bounce = beat+.4*finish
        elif name == "laugh":
            rot("head", -16+6*sin(5), 5*sin(), 7*sin(2))
            rot("chest", -7+3*sin(5))
            blink = .76+.19*sin(3)
            opening = .75+.22*sin(5)
            breath = sin(5)
            bounce = .53*sin(5)
    elif name in ("march","dance","kick","stomp","jump","cheer"):
        step = sin(2)
        swing = sin()
        lift = 0
        if name in ("jump","cheer"):
            flight = max(0,1-((p-.51)/.25)**2)
            lift = .29*flight-.09*(pulse(.20,.10)+pulse(.84,.11))
            rot("head", -10*flight)
            bounce = flight
            step = .45*flight
            if name == "cheer":
                opening = flight
        if name == "dance":
            rot("chest", 3*step, 12*swing, 8*swing)
            rot("head", 5*sin(4), -12*swing, -13*swing)
            bounce = step
            opening = .4*abs(sin(5))
        if name == "march":
            rot("chest", 0, 8*step)
            bounce = -.75*step
        if name == "kick":
            step = pulse(.46,.34)
            rot("chest", -7*step, 0, 5*step)
        if name == "stomp":
            step = pulse(.24,.19)-pulse(.7,.19)
            rot("head", 8*sin(2))
            lift = -.06*(pulse(.45,.1)+pulse(.91,.08))
        move("hips", .045*swing if name=="dance" else 0, lift)
        for sign,side in ((-1,"L"),(1,"R")):
            a = max(0,sign*step)
            rot("leg"+side, -(28 if name=="kick" else 13)*a, 0, sign*4*a)
            rot("foot"+side, (13 if name=="kick" else -9)*a)
            move("leg"+side, 0, (.15 if name=="stomp" else .06)*a)
    elif name == "bow":
        bend = pulse(.49,.43)
        rot("chest", 26*bend)
        rot("head", 14*bend)
        blink = bend
        move("hips", 0, -.045*bend, -.12*bend)
    elif name == "shrink":
        rot("head", 13+4*sin(), -7, -6)
        rot("chest", 7+2*sin())
        gaze = -.8
    elif name == "pat":
        bounce = sin(3)
        breath = -.9*abs(bounce)
        rot("head", 10*abs(bounce), 8*sin())
    elif name == "rub":
        rot("head", 9*abs(sin()))
    elif name in ("wave","hello","clap","hug","salute","fly"):
        a = smooth(min(p,1-p),0,.24)
        rot("head", 5*sin(3)*a, 7*sin(), (9 if name=="wave" else 4)*a)
        rot("chest", (8 if name=="hug" else 3)*a, 4*sin(), 3*sin(2))
        opening = (.42+.18*sin(5))*a if name in ("wave","hello","hug") else 0
    elif name in ("shy","puzzle","shrug","proud","sneeze","shiver"):
        a = smooth(min(p,1-p),0,.26)
        if name=="shy":
            rot("head", 12*a, -13*a, 6*sin(2))
            rot("chest", 6*a, 8*sin(), 4*sin())
            gaze = -.9*a
            blink = max(blink, .8*pulse(.42,.19))
        elif name=="puzzle":
            rot("head", -4*a, 9*sin(), -18*a+4*sin(4))
            gaze = .9*a
            opening = .42*pulse(.54,.29)
        elif name=="shrug":
            rot("head", 3*a, 10*sin(), 9*a)
            rot("chest", -5*a, 4*sin())
            opening = .58*pulse(.37,.21)
            move("chest", 0, .09*a)
        elif name=="proud":
            rot("head", -13*a, 16*a, -5*a)
            rot("chest", -7*a, -11*a)
            breath = a
            blink = .65*a
        elif name=="sneeze":
            inhale = pulse(.29,.27)
            sneeze = pulse(.58,.15)
            rot("head", -17*inhale+18*sneeze, -8*sneeze)
            rot("chest", -5*inhale+17*sneeze)
            move("hips", 0, -.08*sneeze, -.07*sneeze)
            blink = max(blink, pulse(.57,.16)**.4)
            opening = .55*inhale+.93*sneeze
            breath = inhale-sneeze
        else:
            rot("head", 8*a, 4*sin(9)*a, 3*sin(8)*a)
            rot("chest", 6*a, -4*sin(9)*a)
            blink = .74*a
            opening = (.33+.24*sin(9))*a
    elif name in ("robot","disco"):
        robot = name=="robot"
        accent = np.tanh(5*sin(2)) if robot else sin(2)
        rot("chest", 0, 14*accent, 3*accent if robot else -10*accent)
        rot("head", 6*sin(4), -20*accent, 6*accent)
        move("hips", .06*accent, -.045*sin(4)**2)
        for sign,side in ((-1,"L"),(1,"R")):
            step = max(0,sign*sin(2))
            rot("leg"+side, -10*step, 0, 4*step*sign)
            rot("foot"+side, -7*step)
            move("leg"+side, 0, .08*step)
    elif name == "wink":
        rot("head", -4*sin(), 9*sin(), 14*pulse(.43,.37))
        opening = .38*pulse(.46,.31)
    elif name == "sway":
        rot("chest", 0, 9*sin(), 7*sin())
        rot("head", 2*sin(2), -5*sin(), 8*sin())
        bounce = sin()
    elif name == "surprise":
        jolt = pulse(.27,.25)
        rot("head", -16*jolt, 9*sin())
        rot("chest", -6*jolt)
        opening = .97*jolt
        bounce = jolt
    else:
        raise ValueError(name)
    for side,sign in (("L",-1),("R",1)):
        shut = pulse(.42,.14) if name=="wink" and side=="R" else blink
        track("eye"+side,"scale",[1,1-.94*shut,1])
        move("pupil"+side, .025*gaze, 0, -.008*sign*gaze)
        for part,origin,pitch,yaw,roll in arms(name,p,sign,bounce):
            move(part+side, *(origin-pivots[part+side]))
            rot(part+side, pitch, yaw, roll)
    # Keep supporting feet planted during hip sway, anticipation and landing.
    # The thigh weights fade into the pelvis, so only the soft upper leg stretches.
    hip_key = ("hips", "translation")
    if hip_key in tracks:
        offset = tracks[hip_key] - pivots["hips"]
        offset[1] = min(offset[1], 0.)
        for side in ("L", "R"):
            leg = "leg" + side
            key = (leg, "translation")
            rest = pivots[leg] - pivots["hips"]
            tracks[key] = tracks.get(key, rest) - offset
            if (leg, "rotation") not in tracks or np.allclose(tracks[leg, "rotation"], [0,0,0,1]):
                lift = max(0., tracks[hip_key][1] - pivots["hips"][1])
                assert np.allclose(tracks[key] + tracks[hip_key], pivots[leg] + [0, lift, 0], atol=1e-6), (name, t, leg)
    # Room is a sibling of the torso under the hip root. Cancel all hip motion.
    if hip_key in tracks:
        track("room", "translation", -tracks[hip_key])
    track("jaw","scale",[1+.08*opening,1+4.4*opening,1])
    move("jaw", 0, -.012*opening, .014*opening)
    track("belly","scale",[1+.012*breath,1+.01*breath,1+.035*breath])
    return tracks


durations = dict(idle=7.2, peek=3.4, stretch=3.1, sleep=4.4, listen=2.6, nod=1.2, think=3.2,
                 work=1.8, cheer=1.3, talk=1.6, chat=1.9, explain=2.2, shrink=2.1, laugh=1.4,
                 gaga=1.32, dance=3.05, shake=1.6, march=2.0, kick=1.7, stomp=1.8, jump=1.5,
                 bow=2.1, pat=1.8, rub=2., wink=1.6, sway=2.3, surprise=1.4,
                 wave=2.4, hello=2.6, clap=2.4, hug=2.8, salute=2.1, fly=3.0,
                 shy=2.8, puzzle=2.6, shrug=2.2, proud=2.6, sneeze=1.8, shiver=2.1, robot=3.2, disco=3.4)
for name, duration in durations.items():
    times = np.linspace(0, duration, round(duration*30)+1)
    frames = [pose(name, t, duration) for t in times]
    time_id = add(times, "SCALAR", bounds=True)
    anim = dict(name=name, channels=[], samplers=[])
    # Include neutral tracks for every animated property. Players that retain
    # the previous action's transforms must put e.g. a kicked foot back down.
    neutral_time = add([0, duration], "SCALAR", bounds=True)
    for joint in index:
        for path, kind, default in (("rotation","VEC4",[0,0,0,1]),("translation","VEC3",nodes[index[joint]]["translation"]),
                                    ("scale","VEC3",[1,1,1])):
            if joint == "room" and path != "translation":
                continue
            if path == "rotation" and joint.startswith(("hips","jaw","eye","pupil","belly")):
                continue
            if path == "translation" and joint.startswith(("head","eye","foot","belly")):
                continue
            if path == "scale" and not joint.startswith(("jaw","eye","belly")):
                continue
            values = np.array([frame.get((joint,path),default) for frame in frames])
            constant = np.allclose(values, values[0])
            if constant:
                values = values[[0,-1]]
            assert np.allclose(values[0], values[-1]), (name, joint, path)
            if path == "rotation":
                assert np.allclose(np.linalg.norm(values, axis=1),1)
            out = add(values, kind)
            anim["channels"].append(dict(sampler=len(anim["samplers"]), target=dict(node=index[joint],path=path)))
            anim["samplers"].append(dict(input=neutral_time if constant else time_id,output=out,interpolation="LINEAR"))
    g["animations"].append(anim)

# Paused on a dedicated layer, sampled at t = speech amplitude (0..1).
jaw = index["jaw"]
base = np.array(nodes[jaw]["translation"])
time_id = add([0, 1, 1.1], "SCALAR", bounds=True)
mouth = dict(name="jawLevel", channels=[], samplers=[])
for path, neutral, opened in (("translation", base, base + [0, -.012, .014]),
                              ("scale", [1, 1, 1], [1.08, 5.4, 1])):
    out = add([neutral, opened, neutral], "VEC3")
    mouth["channels"].append(dict(sampler=len(mouth["samplers"]), target=dict(node=jaw, path=path)))
    mouth["samplers"].append(dict(input=time_id, output=out, interpolation="LINEAR"))
g["animations"].append(mouth)

def combine():
    arrays = {k: [] for k in ("POSITION","NORMAL","COLOR_0","JOINTS_0","WEIGHTS_0")}
    indices = []
    base = 0
    for prim in prims:
        attr = prim["attributes"]
        count = g["accessors"][attr["POSITION"]]["count"]
        for key in [*arrays, "indices"]:
            if key == "COLOR_0" and key not in attr:
                part = np.ones((count,3))
            else:
                a = g["accessors"][prim["indices"] if key=="indices" else attr[key]]
                v = g["bufferViews"][a["bufferView"]]
                kind = {5121:"u1",5123:"<u2",5125:"<u4",5126:"<f4"}[a["componentType"]]
                size = {"SCALAR":1,"VEC3":3,"VEC4":4}[a["type"]]
                part = np.frombuffer(data,kind,size*a["count"],v["byteOffset"]).copy().reshape(-1,size)
            if key == "COLOR_0":
                part *= g["materials"][prim["material"]]["pbrMetallicRoughness"].get("baseColorFactor",[1]*4)[:3]
            if key == "indices":
                indices.append(part.astype("<u4").flatten()+base)
            else:
                arrays[key].append(part)
        base += count
    attr = {}
    for k,parts in arrays.items():
        attr[k] = add(np.concatenate(parts),"VEC4" if k in ("JOINTS_0","WEIGHTS_0") else "VEC3",integer=k=="JOINTS_0")
        g["bufferViews"][-1]["target"] = 34962
    g["accessors"][attr["POSITION"]].update(min=np.concatenate(arrays["POSITION"]).min(0).tolist(),
                                            max=np.concatenate(arrays["POSITION"]).max(0).tolist())
    ix = np.concatenate(indices)
    idx = add(ix,"SCALAR",indices=True)
    g["bufferViews"][-1]["target"] = 34963
    g["meshes"][0]["primitives"] = [dict(attributes=attr,indices=idx,material=1)]


combine()
# Repack only the merged geometry and animation accessors. Original UVs, static
# primitives and unused morph targets must not double the install footprint.
old = data
data = bytearray()
views = g["bufferViews"]
accessors = g["accessors"]
g["accessors"], g["bufferViews"] = [], []
mapping = {}
prim = g["meshes"][0]["primitives"][0]
prim["material"] = 0
g["materials"] = [g["materials"][1]]
refs = [(prim,"indices"), (g["skins"][0],"inverseBindMatrices")]
refs.extend((prim["attributes"], k) for k in prim["attributes"])
refs.extend((s,k) for anim in g["animations"] for s in anim["samplers"] for k in ("input","output"))
for obj, key in refs:
    i = obj[key]
    if i not in mapping:
        a = accessors[i]
        view = views[a["bufferView"]]
        start = view["byteOffset"]
        data.extend(bytes(-len(data)%4))
        view["byteOffset"] = len(data)
        data.extend(old[start:start+view["byteLength"]])
        a["bufferView"] = len(g["bufferViews"])
        mapping[i] = len(g["accessors"])
        g["bufferViews"].append(view)
        g["accessors"].append(a)
    obj[key] = mapping[i]
g["buffers"] = [dict(byteLength=len(data))]
header = json.dumps(g, separators=(",",":")).encode()
header += b" "*(-len(header)%4)
data.extend(bytes(-len(data)%4))
result = struct.pack("<4sIIII", b"glTF", 2, 28+len(header)+len(data), len(header), 0x4E4F534A)
# GLB has a 12-byte file header, followed by two 8-byte chunk headers.
TARGET.write_bytes(result+header+struct.pack("<I4s",len(data),b"BIN\0")+data)
print(f"{TARGET.name}: {len(index)} joints, {len(durations)} actions + jaw layer, {TARGET.stat().st_size} bytes")
