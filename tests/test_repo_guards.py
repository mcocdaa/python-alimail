"""Repository-level machine guards (path leaks, zero runtime deps, doc hygiene)."""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

import alimail
from alimail import _http

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src" / "alimail"

# Patterns are assembled from segments so this guard file never triggers a literal grep hit.
_FORBIDDEN_PATH_PATTERNS = (
    ("linux-home", re.compile(r"/" + r"home/")),
    ("macos-home", re.compile(r"/" + r"Users/")),
    ("windows-users", re.compile(r"[A-Za-z]:\\" + r"Users\\")),
    ("windows-local-dir", re.compile(r"ALLFile" + r"Dir")),
)


def _tracked_files() -> list[Path]:
    if (REPO_ROOT / ".git").exists():
        proc = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=REPO_ROOT,
            capture_output=True,
            check=True,
        )
        paths = [REPO_ROOT / entry.decode("utf-8") for entry in proc.stdout.split(b"\0") if entry]
        return [path for path in paths if path.is_file() and not path.is_symlink()]
    candidates: list[Path] = []
    for root_name in ("src", "tests", "docs", "examples", "scripts"):
        root = REPO_ROOT / root_name
        if root.exists():
            candidates.extend(p for p in root.rglob("*") if p.is_file())
    for top in ("README.md", "README_EN.md", "AGENTS.md", "pyproject.toml"):
        path = REPO_ROOT / top
        if path.is_file():
            candidates.append(path)
    return candidates


class RepoGuardTests(unittest.TestCase):
    def test_no_machine_local_absolute_paths_in_tracked_files(self):
        offenders: list[str] = []
        for path in _tracked_files():
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            rel = path.relative_to(REPO_ROOT).as_posix()
            for lineno, line in enumerate(text.splitlines(), start=1):
                for label, pattern in _FORBIDDEN_PATH_PATTERNS:
                    if pattern.search(line):
                        offenders.append(f"{rel}:{lineno} [{label}]")
        self.assertEqual(offenders, [], f"Machine-local paths found: {offenders}")

    def test_zero_third_party_runtime_imports(self):
        allowed = set(sys.stdlib_module_names) | {"alimail"}
        offenders: list[str] = []
        for path in sorted(SRC_ROOT.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            rel = path.relative_to(REPO_ROOT).as_posix()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".", 1)[0]
                        if top not in allowed:
                            offenders.append(f"{rel}:{node.lineno} import {alias.name}")
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    top = node.module.split(".", 1)[0]
                    if top not in allowed:
                        offenders.append(f"{rel}:{node.lineno} from {node.module}")
        self.assertEqual(offenders, [], f"Non-stdlib runtime imports found: {offenders}")

    def test_pyproject_metadata_matches_version_and_zero_deps(self):
        pyproject = REPO_ROOT / "pyproject.toml"
        text = pyproject.read_text(encoding="utf-8")
        version_match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
        self.assertIsNotNone(version_match)
        assert version_match is not None
        self.assertEqual(version_match.group(1), alimail.__version__)
        self.assertIn(f"python-alimail/{alimail.__version__}", _http.USER_AGENT)
        self.assertRegex(
            text,
            re.compile(r"^dependencies\s*=\s*\[\s*\]", re.M),
            "Runtime dependencies must be empty",
        )

    def test_agents_md_concise_and_claude_symlink(self):
        agents = REPO_ROOT / "AGENTS.md"
        if not agents.exists():  # pragma: no cover - sdist without repo docs
            self.skipTest("AGENTS.md not present outside git checkout")
        lines = agents.read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(len(lines), 40, f"AGENTS.md has {len(lines)} lines (>40)")
        claude = REPO_ROOT / "CLAUDE.md"
        self.assertTrue(claude.exists() or claude.is_symlink(), "CLAUDE.md must exist")
        if os.name == "posix":
            self.assertTrue(claude.is_symlink(), "CLAUDE.md must be a symlink to AGENTS.md")
            self.assertEqual(os.readlink(claude), "AGENTS.md")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
