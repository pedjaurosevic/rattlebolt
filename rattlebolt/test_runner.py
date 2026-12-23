from __future__ import annotations

import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TestRunResult:
    command: str
    exit_code: int
    tests_ran: int
    tests_skipped: int
    parser: str
    stdout: str
    stderr: str

    @property
    def combined_output(self) -> str:
        return (self.stdout + "\n" + self.stderr).strip()


def _normalize_exit_code(returncode: int) -> int:
    if returncode < 0:
        return 128 + (-returncode)
    return returncode & 0xFFFFFFFF


def parse_test_counts(output: str) -> tuple[int, int, str]:
    """Parse (tests_ran, tests_skipped, parser_name) from common test runners.

    Checks specific runner formats (cargo, jest/vitest, unittest, go test) before
    pytest's generic summary line. Returns (0, 0, 'none') if no recognized summary
    is found so INV-1 fails closed (NO_TESTS_RAN) rather than guessing green.
    """
    # 1. cargo test: "test result: ok. 12 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out"
    cargo_matches = re.findall(
        r"test result:.*?(\d+)\s+passed;\s+(\d+)\s+failed;\s+(\d+)\s+ignored;\s+\d+\s+measured;\s+(\d+)\s+filtered out",
        output,
    )
    if cargo_matches:
        ran = sum(int(p) + int(f) for p, f, _, _ in cargo_matches)
        skipped = sum(int(ign) + int(filt) for _, _, ign, filt in cargo_matches)
        return ran, skipped, "cargo"

    # 2. Jest / Vitest: "Tests: 1 failed, 2 skipped, 5 passed, 8 total"
    js_match = re.search(r"^\s*Tests:\s*(.+)$", output, flags=re.MULTILINE)
    if js_match:
        line = js_match.group(1)
        passed = sum(int(m) for m in re.findall(r"\b(\d+)\s+passed\b", line))
        failed = sum(int(m) for m in re.findall(r"\b(\d+)\s+failed\b", line))
        skipped = sum(int(m) for m in re.findall(r"\b(\d+)\s+(?:skipped|todo|pending)\b", line))
        if passed + failed + skipped > 0:
            return passed + failed, skipped, "jest_vitest"

    # 3. Python unittest: "Ran 7 tests in 0.002s" + optional "OK (skipped=2)" / "expected failures=1"
    ut_match = re.search(r"\bRan\s+(\d+)\s+tests?\s+in\b", output)
    if ut_match:
        ran_total = int(ut_match.group(1))
        skipped = sum(int(m) for m in re.findall(r"skipped=(\d+)", output))
        xfailed = sum(int(m) for m in re.findall(r"expected failures=(\d+)", output))
        ran = max(0, ran_total - skipped - xfailed)
        return ran, skipped + xfailed, "unittest"

    # 4. Go test verbose: "--- PASS:", "--- FAIL:", "--- SKIP:"
    go_pass = len(re.findall(r"---\s+PASS:", output))
    go_fail = len(re.findall(r"---\s+FAIL:", output))
    go_skip = len(re.findall(r"---\s+SKIP:", output))
    if go_pass + go_fail + go_skip > 0:
        return go_pass + go_fail, go_skip, "go_test"

    # 5. pytest summary line(s), e.g.:
    #    "===== 5 passed, 1 skipped, 1 xfailed in 0.12s ====="
    #    "2 failed, 3 passed, 1 deselected in 0.45s"
    pytest_line = None
    for line in reversed(output.splitlines()):
        stripped = line.strip()
        if re.search(r"\b\d+\s+(passed|failed|error|errors|skipped|xfailed|xpassed|deselected)\b", stripped):
            if re.search(r"\bin\s+\d+(?:\.\d+)?s\b", stripped) or stripped.startswith("="):
                pytest_line = stripped
                break
    if pytest_line:
        def _sum_matches(pat: str) -> int:
            return sum(int(m) for m in re.findall(pat, pytest_line))

        passed = _sum_matches(r"\b(\d+)\s+passed\b")
        failed = _sum_matches(r"\b(\d+)\s+failed\b")
        errors = _sum_matches(r"\b(\d+)\s+errors?\b")
        xpassed = _sum_matches(r"\b(\d+)\s+xpassed\b")
        skipped = _sum_matches(r"\b(\d+)\s+skipped\b")
        xfailed = _sum_matches(r"\b(\d+)\s+xfailed\b")
        deselected = _sum_matches(r"\b(\d+)\s+deselected\b")
        ran = passed + failed + errors + xpassed
        total_skipped = skipped + xfailed + deselected
        if ran > 0 or total_skipped > 0:
            return ran, total_skipped, "pytest"

    return 0, 0, "none"


def run_test_command(workspace: Path, test_cmd: str, timeout_s: int = 300) -> TestRunResult:
    # -B alone still reads stale .pyc files after same-size edits in one second.
    # Give each test process a fresh cache without touching the user's cache.
    with tempfile.TemporaryDirectory(prefix="rattlebolt-pyc-") as cache:
        env = dict(os.environ, PYTHONPYCACHEPREFIX=cache, PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run(
            test_cmd,
            cwd=str(workspace),
            env=env,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
    combined = (proc.stdout + "\n" + proc.stderr).strip()
    ran, skipped, parser = parse_test_counts(combined)
    return TestRunResult(
        command=test_cmd,
        exit_code=_normalize_exit_code(proc.returncode),
        tests_ran=ran,
        tests_skipped=skipped,
        parser=parser,
        stdout=proc.stdout,
        stderr=proc.stderr,
    )
