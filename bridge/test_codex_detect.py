"""Unit tests for unified read-only Codex CLI detection."""

from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest

from codex_detect import detect_codex


class CodexDetectTests(unittest.TestCase):
    def test_detects_missing_codex(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            info = detect_codex(
                env={"PATH": str(root)},
                path_lookup=lambda _name: None,
                local_appdata=root / "local",
                appdata=root / "roaming",
                user_home=root / "home",
                run_version=lambda _p: self.fail("Should not probe when missing"),
            )
            self.assertFalse(info.available)
            self.assertIsNone(info.path)
            self.assertEqual("missing", info.source)
            self.assertEqual([], info.candidates)
            self.assertIsNone(info.warning)

    def test_detects_path_store_npm_deduplicates_and_warns_on_multiple_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            store_dir = root / "local" / "Microsoft" / "WindowsApps"
            pkg_dir = root / "local" / "Packages" / "OpenAI.Codex_abc" / "app"
            npm_dir = root / "roaming" / "npm"
            for d in (bin_dir, store_dir, pkg_dir, npm_dir):
                d.mkdir(parents=True)
            path_bin = bin_dir / "codex.exe"
            store_bin = store_dir / "codex.exe"
            pkg_bin = pkg_dir / "codex.exe"
            npm_bin = npm_dir / "codex.cmd"
            for f in (path_bin, store_bin, pkg_bin, npm_bin):
                f.write_bytes(b"")

            probed = []
            versions = {
                str(path_bin): "0.42.0",
                str(store_bin): "0.41.0",
                str(pkg_bin): "0.41.0",
                str(npm_bin): "0.40.0",
            }

            def fake_probe(binary: str):
                probed.append(binary)
                return versions[binary]

            info = detect_codex(
                env={"PATH": f"{bin_dir}{os.pathsep}{bin_dir}"},
                path_lookup=lambda _name: str(path_bin),
                local_appdata=root / "local",
                appdata=root / "roaming",
                user_home=root / "home",
                run_version=fake_probe,
            )
            self.assertTrue(info.available)
            self.assertEqual(str(path_bin), info.path)
            self.assertEqual("0.42.0", info.version)
            self.assertEqual("path", info.source)
            self.assertEqual(4, len(info.candidates))
            self.assertEqual(len(info.candidates), len(probed))
            self.assertIsNotNone(info.warning)
            self.assertIn("4", info.warning)

    def test_windows_store_only_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store_dir = root / "local" / "Microsoft" / "WindowsApps"
            store_dir.mkdir(parents=True)
            store_bin = store_dir / "codex.exe"
            store_bin.write_bytes(b"")

            info = detect_codex(
                env={"PATH": str(root / "empty")},
                path_lookup=lambda _name: None,
                local_appdata=root / "local",
                appdata=root / "roaming",
                user_home=root / "home",
                run_version=lambda _p: "0.43.1",
            )
            self.assertTrue(info.available)
            self.assertEqual("store", info.source)
            self.assertEqual("0.43.1", info.version)
            self.assertIsNone(info.warning)

    def test_env_override_takes_priority(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            custom = root / "custom" / "codex.exe"
            custom.parent.mkdir(parents=True)
            custom.write_bytes(b"")
            other = root / "bin" / "codex.exe"
            other.parent.mkdir(parents=True)
            other.write_bytes(b"")

            info = detect_codex(
                env={"CODEX_PATH": str(custom), "PATH": str(other.parent)},
                path_lookup=lambda _name: str(other),
                local_appdata=root / "local",
                appdata=root / "roaming",
                user_home=root / "home",
                run_version=lambda p: "1.0.0" if p == str(custom) else "0.9.0",
            )
            self.assertEqual("env", info.source)
            self.assertEqual(str(custom), info.path)
            self.assertEqual("1.0.0", info.version)
            self.assertEqual(2, len(info.candidates))

    def test_default_probe_passes_only_version_flag(self):
        from unittest.mock import MagicMock, patch
        import codex_detect

        fake_proc = MagicMock(stdout="codex-cli 0.44.0\n", stderr="")
        with patch("codex_detect.subprocess.run", return_value=fake_proc) as run_mock:
            ver = codex_detect._default_probe_version("C:\\bin\\codex.exe")
        self.assertEqual("0.44.0", ver)
        args = run_mock.call_args.args[0]
        self.assertEqual(["C:\\bin\\codex.exe", "--version"], args)
        self.assertNotIn("exec", args)
