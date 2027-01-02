"""Read only the selected local acceptance pair. Never extract APK contents."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1] / "build/portraits"


def identity(path, version):
    if path.resolve() != path or path.stat().st_nlink != 1 or not path.is_file():
        raise ValueError("Expected a local APK")
    with path.open("rb") as raw, ZipFile(raw) as apk:
        entries = apk.namelist()
        portrait = "assets/whale-portrait.glb"
        code = sorted(name for name in entries if re.fullmatch(r"classes[0-9]*\.dex", name))
        if "classes.dex" not in code:
            raise ValueError("Missing application code")
        code.append("AndroidManifest.xml")
        if any(entries.count(name) != 1 for name in [portrait, *code]):
            raise ValueError("Missing or ambiguous APK entry")

        with apk.open(portrait) as stream:
            header = stream.read(20)
            magic, fmt, size, length, kind = struct.unpack("<4sIII4s", header)
            if (magic != b"glTF" or fmt != 2 or size != apk.getinfo(portrait).file_size
                    or kind != b"JSON" or not 0 < length <= 16 * 1024**2):
                raise ValueError("Invalid portrait header")
            metadata = stream.read(length)
            glb = json.loads(metadata)
            info = glb["asset"]["extras"]
            if info.get("vrm") is not True or info.get("remaster") != f"Whale portrait study {version}":
                raise ValueError("Unexpected model")
            if version == 19:
                if "profile" in info or "whaleDelivery" in info:
                    raise ValueError("Unexpected baseline")
            elif info.get("profile") != "headset" or info.get("whaleDelivery") != 30:
                raise ValueError("Expected headset delivery")
            clips = [a["name"] for a in glb["animations"]]
            if len(clips) != 48 or len(set(clips)) != 48 or not {"idle", "sitSeiza", "wave", "listen"}.issubset(clips):
                raise ValueError("Unexpected animation library")
            binary = stream.read(8)
            size_bin, chunk = struct.unpack("<I4s", binary)
            if chunk != b"BIN\0" or not size_bin or size_bin + length + 28 != size:
                raise ValueError("Invalid model data")
            digest = hashlib.sha256(header + metadata + binary)
            for chunk in iter(lambda: stream.read(1024**2), b""):
                digest.update(chunk)

        # Asset changes can alter APK signatures. Compare the code and manifest separately.
        app = hashlib.sha256()
        for name in code:
            with apk.open(name) as stream:
                app.update(name.encode("ascii") + b"\0")
                app.update(hashlib.file_digest(stream, "sha256").digest())
        raw.seek(0)
        return dict(
            sha256=hashlib.file_digest(raw, "sha256").hexdigest(),
            portrait=digest.hexdigest(),
            code=app.hexdigest(),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--version", choices=("35", "40", "45", "50", "51", "52", "53", "54", "55"), default="35")
    candidate = int(parser.parse_args().version)
    folder = ROOT / f"v{candidate}/acceptance"
    result = {}
    for version in (19, candidate):
        try:
            result[version] = identity(folder / f"v{version}.apk", version)
        except FileNotFoundError:
            result[version] = None
        except Exception:
            result[version] = {"invalid": True}
    print(json.dumps(result))
