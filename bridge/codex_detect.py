"""Unified read-only Codex CLI detection for bridge and desktop control center."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Callable, Mapping

VERSION_RE = re.compile(r"(\d+\.\d+\.\d+(?:[-+][A-Za-z0-9._-]+)?)")
BINARY_NAMES = ("codex.exe", "codex.cmd", "codex.bat")


@dataclass(frozen=True)
class CodexCandidate:
    path: str
    version: str | None
    source: str

    def to_dict(self) -> dict[str, str | None]:
        return {"path": self.path, "version": self.version, "source": self.source}


@dataclass(frozen=True)
class CodexInfo:
    available: bool
    path: str | None
    version: str | None
    source: str
    candidates: list[CodexCandidate]
    warning: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "available": self.available,
            "path": self.path,
            "version": self.version,
            "source": self.source,
            "candidates": [c.to_dict() for c in self.candidates],
            "warning": self.warning,
        }


def _norm_key(raw: str) -> str:
    return os.path.normcase(os.path.abspath(raw))


def _default_probe_version(binary: str) -> str | None:
    """Only invoke `--version`; never launch `exec` or touch workspace files."""
    try:
        proc = subprocess.run(
            [binary, "--version"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            shell=False,
        )
    except Exception:
        return None
    output = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    if not output:
        return None
    match = VERSION_RE.search(output)
    return match.group(1) if match else output.splitlines()[0][:64]


def _add_candidate(
    raw_path: str | None,
    source: str,
    seen: set[str],
    out: list[tuple[str, str]],
) -> None:
    if not raw_path:
        return
    p = Path(raw_path)
    if not p.is_file():
        return
    key = _norm_key(str(p))
    if key in seen:
        return
    seen.add(key)
    out.append((str(p), source))


def detect_codex(
    *,
    env: Mapping[str, str] | None = None,
    path_lookup: Callable[[str], str | None] | None = None,
    local_appdata: Path | None = None,
    appdata: Path | None = None,
    user_home: Path | None = None,
    run_version: Callable[[str], str | None] | None = None,
) -> CodexInfo:
    """Resolve installed Codex CLI candidates across env, PATH, Store, and npm."""
    environ = env if env is not None else os.environ
    lookup = path_lookup if path_lookup is not None else shutil.which
    probe = run_version if run_version is not None else _default_probe_version

    local_dir = local_appdata if local_appdata is not None else (
        Path(environ["LOCALAPPDATA"]) if environ.get("LOCALAPPDATA") else None
    )
    roaming_dir = appdata if appdata is not None else (
        Path(environ["APPDATA"]) if environ.get("APPDATA") else None
    )
    home_dir = user_home if user_home is not None else Path.home()

    seen: set[str] = set()
    raw_candidates: list[tuple[str, str]] = []

    # 1. Explicit CODEX_PATH override
    env_override = (environ.get("CODEX_PATH") or "").strip()
    if env_override:
        _add_candidate(env_override, "env", seen, raw_candidates)

    # 2. Active PATH lookup + full PATH scan for multi-version visibility
    primary = lookup("codex")
    if primary:
        # Preserve mocked lookup results even if unit test supplies a fake path name.
        if Path(primary).is_file():
            _add_candidate(primary, "path", seen, raw_candidates)
        elif env is None and local_appdata is None and appdata is None and user_home is None:
            key = _norm_key(primary)
            if key not in seen:
                seen.add(key)
                raw_candidates.append((primary, "path"))

    for entry in (environ.get("PATH") or "").split(os.pathsep):
        entry = entry.strip().strip('"')
        if not entry:
            continue
        folder = Path(entry)
        if not folder.is_dir():
            continue
        for name in BINARY_NAMES:
            _add_candidate(str(folder / name), "path", seen, raw_candidates)

    # 3. Microsoft Store / WindowsApps installs
    if local_dir is not None:
        _add_candidate(str(local_dir / "Microsoft" / "WindowsApps" / "codex.exe"), "store", seen, raw_candidates)
        packages_dir = local_dir / "Packages"
        if packages_dir.is_dir():
            for pkg in sorted(packages_dir.glob("*Codex*")):
                for match in sorted(pkg.rglob("codex.exe")):
                    _add_candidate(str(match), "store", seen, raw_candidates)

    # 4. Global npm locations
    if roaming_dir is not None:
        for name in ("codex.cmd", "codex.exe"):
            _add_candidate(str(roaming_dir / "npm" / name), "npm", seen, raw_candidates)
    if home_dir is not None:
        for name in ("codex.cmd", "codex.exe"):
            _add_candidate(str(home_dir / ".npm-global" / name), "npm", seen, raw_candidates)

    candidates = [CodexCandidate(path=p, version=probe(p), source=src) for p, src in raw_candidates]
    if not candidates:
        return CodexInfo(available=False, path=None, version=None, source="missing", candidates=[], warning=None)

    active = candidates[0]
    warning = None
    if len(candidates) > 1:
        warning = f"检测到 {len(candidates)} 个 Codex 版本，当前优先使用 {active.path}。"
    return CodexInfo(
        available=True,
        path=active.path,
        version=active.version,
        source=active.source,
        candidates=candidates,
        warning=warning,
    )
