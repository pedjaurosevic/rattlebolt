#!/usr/bin/env python3
"""Verify all 25 Week 3 benchmark tasks:
  1. Buggy baseline MUST fail tests.
  2. Golden reference patch MUST pass BOTH visible AND hidden tests.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from eval.tasks import TASKS


import os, shutil

def _run_pytest(cwd: Path, test_path: str) -> int:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(cwd)
    pytest_bin = shutil.which("pytest") or "pytest"
    proc = subprocess.run(
        [pytest_bin, "-q", test_path],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode


def main() -> int:
    assert len(TASKS) == 25, f"Expected 25 tasks, got {len(TASKS)}"
    failures = []
    with tempfile.TemporaryDirectory(prefix="rb-eval-check-") as td:
        base = Path(td)
        for t in TASKS:
            ws = base / t.task_id
            ws.mkdir()
            (ws / t.src_path).parent.mkdir(parents=True, exist_ok=True)
            (ws / t.visible_test_path).parent.mkdir(parents=True, exist_ok=True)
            (ws / t.src_path).write_text(t.buggy_code, encoding="utf-8")
            (ws / t.visible_test_path).write_text(t.visible_tests, encoding="utf-8")
            (ws / "tests" / "test_hidden.py").write_text(t.hidden_tests, encoding="utf-8")

            rc_bug_vis = _run_pytest(ws, t.visible_test_path)
            if rc_bug_vis == 0:
                failures.append(f"{t.task_id} ({t.name}): buggy code unexpectedly passed visible tests!")
                continue

            (ws / t.src_path).write_text(t.golden_code, encoding="utf-8")
            rc_gold_vis = _run_pytest(ws, t.visible_test_path)
            rc_gold_hid = _run_pytest(ws, "tests/test_hidden.py")
            if rc_gold_vis != 0 or rc_gold_hid != 0:
                failures.append(
                    f"{t.task_id} ({t.name}): golden failed (vis={rc_gold_vis}, hid={rc_gold_hid})"
                )

    if failures:
        for f in failures:
            print("FAIL:", f, file=sys.stderr)
        return 1
    print(f"ALL {len(TASKS)}/25 EVAL TASKS VERIFIED: buggy fails visible, golden passes visible + hidden.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
