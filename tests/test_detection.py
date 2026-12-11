import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dub.config import Config
from dub.providers.base import build_command, detect


class DetectionTests(unittest.TestCase):
    def test_antigravity_version_probe_remains_federation_gated(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "agy"
            path.write_text('#!/bin/sh\n[ "$1" = "--version" ] || exit 99\necho 1.2.7\n')
            path.chmod(0o755)
            with patch.dict(os.environ, {"PATH": folder}):
                rows = {row["provider"]: row for row in detect(Config())}
            self.assertTrue(rows["agy"]["installed"])
            self.assertEqual(rows["agy"]["version"], "1.2.7")
            self.assertFalse(rows["google"]["installed"])
            self.assertFalse(rows["agy"]["headless"])
            with self.assertRaises(ValueError):
                build_command("agy", str(path), "test")

    def test_fake_executable_versions_and_absence(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "codex"
            path.write_text('#!/bin/sh\n[ "$1" = "--version" ] || exit 9\necho "fake 1.2"\n')
            path.chmod(0o755)
            with patch.dict(os.environ, {"PATH": folder}):
                rows = {row["provider"]: row for row in detect(Config())}
            self.assertEqual(rows["codex"]["version"], "fake 1.2")
            self.assertEqual(rows["codex"]["auth"], "unknown")
            self.assertFalse(rows["claude"]["installed"])

    def test_hung_version_is_unknown(self):
        with (
            patch("dub.providers.base.shutil.which", return_value="fake"),
            patch(
                "dub.providers.base.subprocess.run",
                side_effect=subprocess.TimeoutExpired("fake", 5),
            ),
        ):
            self.assertTrue(all(row["version"] == "unknown" for row in detect(Config())))

    def test_prompt_stays_one_argument_and_restrictions_hold(self):
        prompt = 'DUB work: $(touch /tmp/never) ; "quoted"\nnext'
        for key in ("codex", "claude", "grok", "kimi"):
            args = build_command(key, key, prompt)
            self.assertEqual(args[-1], prompt)
        self.assertIn("read-only", build_command("codex", "codex", prompt))
        self.assertIn("Read,Glob,Grep", build_command("claude", "claude", prompt))
        self.assertIn("mcp__*", build_command("claude", "claude", prompt))
        self.assertIn("read-only", build_command("grok", "grok", prompt))
        args = build_command("kimi", "kimi", prompt)
        policy = Path(args[args.index("--agent-file") + 1]).read_text()
        self.assertIn("  - Read", policy)
        self.assertNotIn("  - Bash", policy)

    def test_muse_and_vibe_restrictions(self):
        args = build_command("muse", "muse", "-x", effort="ultra")
        self.assertEqual(args[:3], ["muse", "exec", "--json"])
        self.assertEqual(args[args.index("--permission-profile") + 1], ":read-only")
        for flag in ("--disable-shell", "--disable-write", "--disable-web-tools"):
            self.assertIn(flag, args)
        for flag in ("--yolo", "--disable-sandbox", "--disable-approval", "--trust-workspace"):
            self.assertNotIn(flag, args)
        self.assertEqual(args[-2:], ["--", "-x"])
        self.assertEqual(args[args.index("--reasoning-effort") + 1], "ultra")
        self.assertEqual(
            build_command("muse", "muse", "t", prompt_file="/p")[-2:], ["--prompt-file", "/p"]
        )
        args = build_command("vibe", "vibe", "x", effort="max")
        tools = [args[i + 1] for i, a in enumerate(args) if a == "--enabled-tools"]
        self.assertEqual(tools, ["read_file"])
        self.assertEqual(args[args.index("--approval-policy") + 1], "ask")
        for flag in ("--auto-approve", "--yolo", "--smart-approve", "--trust"):
            self.assertNotIn(flag, args)
        self.assertEqual(args[-2:], ["-p", "x"])
        disabled = [args[i + 1] for i, a in enumerate(args) if a == "--disabled-tools"]
        self.assertTrue({"bash", "edit", "write_file", "web_fetch"} <= set(disabled))
        self.assertEqual(build_command("vibe", "vibe", "t", output_dir="/o")[-2:], ["-p", "t"])
        self.assertEqual(args.count("--output-dir"), 0)
        self.assertIn("--output-dir", build_command("vibe", "vibe", "t", output_dir="/o"))
        self.assertEqual(args[args.index("--thinking") + 1], "max")
        self.assertEqual(
            build_command("vibe", "vibe", "t", prompt_file="/p")[-2:], ["--prompt-file", "/p"]
        )
        for key, bad in (("muse", "ultra!"), ("vibe", "ultra")):
            with self.assertRaises(ValueError):
                build_command(key, key, "t", effort=bad)
            with self.assertRaises(ValueError):
                build_command(key, key, "t", model="--bad")
        with self.assertRaises(ValueError):
            build_command("vibe", "vibe", "--auto-approve")
        self.assertEqual(
            build_command("vibe", "vibe", "--auto-approve", prompt_file="/p")[-2:],
            ["--prompt-file", "/p"],
        )
        with self.assertRaises(ValueError):
            build_command("kimi", "kimi", "t", prompt_file="/p")

    def test_capability_gates_and_effort(self):
        with self.assertRaises(ValueError):
            build_command("google", "gemini", "test")
        with self.assertRaises(ValueError):
            build_command("kimi", "kimi", "test", effort="high")
        with self.assertRaises(ValueError):
            build_command("codex", "codex", "test", model="--bad-flag")
        self.assertIn(
            'model_reasoning_effort="ultra"',
            build_command("codex", "codex", "test", effort="ultra"),
        )
