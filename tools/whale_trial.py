"""Build private client packages and optional comparison APKs offline."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
PAIR = "whale-desktop.glb.sha256"
SDK_SHA = "d035807b2aaba871e8c014759626f566e96934e6ce6f0587056ee81d5228c373"
SDK_FILES = (
    "lib/net462/Microsoft.Web.WebView2.Core.dll",
    "lib/net462/Microsoft.Web.WebView2.WinForms.dll",
    "runtimes/win-x64/native/WebView2Loader.dll",
)
SOURCES = (
    "gradlew.bat", "gradle.properties", "build.gradle.kts", "settings.gradle.kts",
    "gradle/libs.versions.toml", "gradle/wrapper/gradle-wrapper.jar",
    "gradle/wrapper/gradle-wrapper.properties", "app/build.gradle.kts",
    "app/proguard-rules.pro", "app/src/main/AndroidManifest.xml",
    "app/src/main/java/*.kt", "app/src/androidTest/java/*.kt",
    "app/src/main/res/*.png", "app/src/main/res/*.xml",
    "app/src/main/assets/box.usdz", "app/src/main/assets/naiwa-gaga.wav",
    "app/src/main/assets/naiwa.glb", "app/src/main/assets/dragon.glb",
    "app/src/main/assets/whale.glb", "desktop/Companion.cs", "desktop/*.jsx",
    "desktop/*.mjs", "desktop/*.css", "desktop/index.html", "desktop/package.json",
    "desktop/package-lock.json", "desktop/build.ps1", "desktop/build-icon.ps1",
)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def candidates(folder):
    headset = folder / "headset/whale-portrait.glb"
    desktop = folder / "desktop/whale-desktop.glb"
    expected = (desktop.parent / PAIR).read_text(encoding="ascii").lower().split()
    hashes = [digest(headset), digest(desktop)]
    if hashes != expected:
        raise ValueError("Portrait hashes do not match the headset / desktop pair")
    return headset, desktop, hashes


def stage(project, headset, desktop, hashes):
    # Use working copies of tracked source files. Never mirror local.properties,
    # bridge state, personal portraits, Gradle outputs or the existing desktop UI.
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", *SOURCES], cwd=ROOT)
    for item in tracked.decode("utf-8").split("\0"):
        if not item or item.endswith(".test.mjs"):
            continue
        source = ROOT / item
        if source.resolve() != source:
            raise ValueError(f"Unexpected link in build sources: {item}")
        target = project / item
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    detail = project / "build/portraits"
    detail.mkdir(parents=True)
    shutil.copyfile(headset, project / "app/src/main/assets/whale-portrait.glb")
    shutil.copyfile(desktop, detail / "whale-desktop.glb")
    (detail / PAIR).write_text(" ".join(hashes), encoding="ascii")

    # Pre-stage only the verified WebView2 libraries so build.ps1 stays offline.
    sdk = ROOT / "desktop/build/sdk.zip"
    if digest(sdk) != SDK_SHA:
        raise ValueError("WebView2 SDK checksum mismatch")
    with ZipFile(sdk) as archive:
        for item in SDK_FILES:
            archive.extract(item, project / "desktop/build/sdk")


def compile_clients(project, baseline=None):
    env = dict(os.environ, npm_config_offline="true")
    # Let Windows PowerShell discover its own Get-FileHash module when
    # launched through a PowerShell 7 terminal.
    env.pop("PSMODULEPATH", None)
    if not env.get("JAVA_HOME"):
        jdks = Path.home() / ".pico/primer-cli/jdk"
        env["JAVA_HOME"] = str(next(jdks.glob("jdk-21*")))
    subprocess.run(
        ["npm.cmd", "ci", "--offline", "--ignore-scripts", "--no-audit", "--no-fund"],
        cwd=project / "desktop", env=env, check=True,
    )
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
         "Bypass", "-File", "desktop/build.ps1"],
        cwd=project, env=env, check=True,
    )

    def assemble(*tasks):
        # In the private pair project the smaller replacement can otherwise
        # leave an unused 12 MB hole in the incremental APK.
        clean = [":app:clean"] if baseline else []
        subprocess.run(
            [str(project / "gradlew.bat"), "--offline", "--no-daemon", *clean, ":app:assembleDebug", *tasks],
            cwd=project, env=env, check=True,
        )

    if baseline is None:
        assemble()
        return

    # Both APKs come from this fresh isolated project. Keep the real app's
    # assets, Gradle build and installed client untouched throughout.
    staged = project / "app/src/main/assets/whale-portrait.glb"
    saved = project.parent / "candidate.glb"
    staged.rename(saved)
    try:
        shutil.copyfile(baseline, staged)
        assemble()
        shutil.copyfile(project / "app/build/outputs/apk/debug/app-debug.apk", project.parent / "v19.apk")
    finally:
        saved.replace(staged)
    assemble(":app:assembleDebugAndroidTest")
    shutil.copyfile(
        project / "app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk",
        project.parent / "app-debug-androidTest.apk",
    )


def verify(path, entry, expected):
    with ZipFile(path) as package:
        if package.namelist().count(entry) != 1:
            raise ValueError(f"Expected exactly one {entry} in {path.name}")
        with package.open(entry) as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"Wrong portrait in {path.name}")
    return dict(file=path.name, bytes=path.stat().st_size, sha256=digest(path), portrait=actual)


def package_clients(project, output, hashes):
    apk = output / "app-debug.apk"
    shutil.copyfile(project / "app/build/outputs/apk/debug/app-debug.apk", apk)
    client = output / "desktop-preview.zip"
    # Original Windows client only. No service, profile, project or SDK cache.
    files = ["VRCompanion.exe", *(Path(item).name for item in SDK_FILES)]
    files.extend(f"ui/{name}" for name in (
        "index.html", "app.js", "app.css", "companion.png", "avatar.glb", "dragon.glb", "whale.glb",
    ))
    with ZipFile(client, "x", ZIP_DEFLATED) as package:
        for item in files:
            package.write(project / "desktop/build" / item, item)
    return {
        "headset": verify(apk, "assets/whale-portrait.glb", hashes[0]),
        "desktop": verify(client, "ui/whale.glb", hashes[1]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    versions = json.loads(Path(__file__).with_name("whale_versions.json").read_text(encoding="utf8"))
    parser.add_argument("--version", choices=versions, default="30")
    parser.add_argument("--pair", action="store_true", help="Also build the V19 control and instrumentation for V35, V40, V45, V50, V51, V52, V53, V54 or V55")
    args = parser.parse_args()
    version = args.version
    if args.pair and version not in ("35", "40", "45", "50", "51", "52", "53", "54", "55"):
        parser.error("--pair requires --version 35, 40, 45, 50, 51, 52, 53, 54 or 55")
    baseline = ROOT / "app/src/main/assets/whale-portrait.glb" if args.pair else None
    if baseline and (not baseline.is_file() or baseline.resolve() != baseline):
        parser.error("Missing local V19 control model")
    folder = ROOT / "build/portraits" / ("v" + version)
    subprocess.run(["node", "tools/check_portraits.mjs", "--v" + version], cwd=ROOT, check=True)
    headset, desktop, hashes = candidates(folder)
    trial = folder / "trial"
    if trial.resolve() != trial:
        raise ValueError("The private trial directory must be inside the project build folder")
    trial.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(dir=trial, prefix="run-"))
    project = output / "project"
    print("Private trial:", output.relative_to(ROOT), flush=True)
    stage(project, headset, desktop, hashes)
    compile_clients(project, baseline)
    report = package_clients(project, output, hashes)
    if baseline:
        from whale_apk_identity import identity

        control = identity(output / "v19.apk", 19)
        candidate = identity(output / "app-debug.apk", int(version))
        if control["code"] != candidate["code"] or control["portrait"] != digest(baseline):
            raise ValueError("Control model or application code mismatch")
        report["control"] = control
        report["instrumentation"] = digest(output / "app-debug-androidTest.apk")
    (output / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
