from __future__ import annotations

import fnmatch
import hashlib
import os
import subprocess
import tempfile
from pathlib import Path

VOLATILE_EXCLUDE_PATHSPECS: tuple[str, ...] = (
    ":(exclude).rattlebolt",
    ":(exclude).rattlebolt/**",
    ":(exclude).pytest_cache",
    ":(exclude).pytest_cache/**",
    ":(exclude)**/.pytest_cache/**",
    ":(exclude)__pycache__",
    ":(exclude)__pycache__/**",
    ":(exclude)**/__pycache__/**",
    ":(exclude)*.pyc",
    ":(exclude)*.pyo",
    ":(exclude).mypy_cache",
    ":(exclude).mypy_cache/**",
    ":(exclude).ruff_cache",
    ":(exclude).ruff_cache/**",
    ":(exclude).coverage",
)

VOLATILE_PARTS: frozenset[str] = frozenset({
    ".rattlebolt",
    ".pytest_cache",
    "__pycache__",
    ".mypy_cache",
    ".ruff_cache",
    ".git",
})

VOLATILE_SUFFIXES: tuple[str, ...] = (".pyc", ".pyo")

DEFAULT_TEST_PATTERNS: tuple[str, ...] = (
    "tests/*",
    "tests/**",
    "test/*",
    "test/**",
    "**/test_*.py",
    "test_*.py",
    "**/*_test.py",
    "*_test.py",
    "**/tests.py",
    "tests.py",
    "**/conftest.py",
    "conftest.py",
    "**/*.test.js",
    "*.test.js",
    "**/*.test.ts",
    "*.test.ts",
    "**/*.spec.js",
    "*.spec.js",
    "**/*.spec.ts",
    "*.spec.ts",
    "**/*_test.go",
    "*_test.go",
    "**/*_test.rs",
    "*_test.rs",
)


def _is_volatile(rel_posix: str) -> bool:
    parts = rel_posix.split("/")
    if any(p in VOLATILE_PARTS for p in parts):
        return True
    if rel_posix.endswith(VOLATILE_SUFFIXES) or rel_posix == ".coverage":
        return True
    return False


def _run_git(workspace: Path, args: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    return subprocess.run(
        ["git", *args],
        cwd=str(workspace),
        env=merged_env,
        capture_output=True,
        text=True,
        check=False,
    )


def ensure_git_repo(workspace: Path) -> Path:
    res = _run_git(workspace, ["rev-parse", "--show-toplevel"])
    if res.returncode != 0:
        raise RuntimeError(f"Not a git repository: {workspace} ({res.stderr.strip()})")
    return Path(res.stdout.strip()).resolve()


def staged_tree_matches(workspace: Path, expected_tree: str) -> bool:
    """Use Git's active index, including the temporary index of a partial commit."""
    result = _run_git(workspace, ["write-tree"])
    return result.returncode == 0 and result.stdout.strip() == expected_tree


def compute_git_tree_hash(workspace: Path) -> str:
    """Compute a deterministic git tree SHA-1 over the full working tree
    (tracked + modified + untracked non-ignored files), excluding `.rattlebolt/`
    and volatile runner caches (`__pycache__`, `.pytest_cache`, `*.pyc`),
    without mutating the repository's real `.git/index`."""
    root = ensure_git_repo(workspace)
    fd, tmp_index = tempfile.mkstemp(prefix="rattlebolt-idx-")
    os.close(fd)
    os.unlink(tmp_index)
    try:
        env = {"GIT_INDEX_FILE": tmp_index}
        add_res = _run_git(root, ["add", "-A", "--", ".", *VOLATILE_EXCLUDE_PATHSPECS], env=env)
        if add_res.returncode != 0:
            raise RuntimeError(f"git add failed: {add_res.stderr.strip()}")
        tree_res = _run_git(root, ["write-tree"], env=env)
        if tree_res.returncode != 0:
            raise RuntimeError(f"git write-tree failed: {tree_res.stderr.strip()}")
        return tree_res.stdout.strip()
    finally:
        if os.path.exists(tmp_index):
            os.unlink(tmp_index)


def tree_hash_to_u64_pair(tree_hash: str) -> tuple[int, int]:
    """Map a git tree hash string to a 128-bit (hi, lo) unsigned 64-bit integer pair."""
    digest = hashlib.sha256(tree_hash.encode("utf-8")).digest()
    hi = int.from_bytes(digest[0:8], "big", signed=False)
    lo = int.from_bytes(digest[8:16], "big", signed=False)
    return hi, lo


def _matches_test_pattern(rel_posix: str, patterns: tuple[str, ...]) -> bool:
    for pat in patterns:
        if fnmatch.fnmatch(rel_posix, pat):
            return True
        if "/" not in pat and fnmatch.fnmatch(rel_posix.rsplit("/", 1)[-1], pat):
            return True
    return False


def list_workspace_files(workspace: Path) -> list[str]:
    """List tracked and untracked non-ignored files in the repo, excluding volatile caches."""
    root = ensure_git_repo(workspace)
    res = _run_git(root, ["ls-files", "--cached", "--others", "--exclude-standard"])
    if res.returncode != 0:
        raise RuntimeError(f"git ls-files failed: {res.stderr.strip()}")
    files: list[str] = []
    for line in res.stdout.splitlines():
        rel = line.strip()
        if not rel or _is_volatile(rel):
            continue
        if (root / rel).is_file():
            files.append(rel)
    return sorted(set(files))


def compute_test_file_hashes(
    workspace: Path,
    patterns: tuple[str, ...] = DEFAULT_TEST_PATTERNS,
) -> dict[str, str]:
    root = ensure_git_repo(workspace)
    hashes: dict[str, str] = {}
    for rel in list_workspace_files(root):
        if _matches_test_pattern(rel, patterns):
            data = (root / rel).read_bytes()
            hashes[rel] = hashlib.sha256(data).hexdigest()
    return hashes


def collect_git_diff(workspace: Path, max_chars: int = 32000) -> str:
    root = ensure_git_repo(workspace)
    head_check = _run_git(root, ["rev-parse", "--verify", "HEAD"])
    if head_check.returncode == 0:
        diff_res = _run_git(root, ["diff", "HEAD", "--", ".", *VOLATILE_EXCLUDE_PATHSPECS])
    else:
        diff_res = _run_git(root, ["diff", "--", ".", *VOLATILE_EXCLUDE_PATHSPECS])
    text = diff_res.stdout
    if len(text) > max_chars:
        text = text[:max_chars] + "\n... [diff truncated]\n"
    return text
