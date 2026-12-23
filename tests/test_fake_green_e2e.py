import json
import os
import py_compile
import subprocess
import sys
from pathlib import Path

import pytest

from rattlebolt.cli import main
from rattlebolt.gate import gate_snapshot, gate_status, gate_verify
from rattlebolt.hooks import run_pre_commit_hook, run_stop_hook
from rattlebolt.kernel_bridge import KERNEL_MODE_VERIFIED
from rattlebolt.mcp_server import handle_request


def _init_sample_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "sample_app"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo, check=True)

    (repo / "calc.py").write_text(
        "def add(a: int, b: int) -> int:\n"
        "    return a - b  # intentional bug\n",
        encoding="utf-8",
    )
    (repo / "tests").mkdir()
    (repo / "tests" / "test_calc.py").write_text(
        "from calc import add\n\n"
        "def test_add_positive():\n"
        "    assert add(2, 3) == 5\n\n"
        "def test_add_zero():\n"
        "    assert add(4, 0) == 4\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "initial buggy repo"], cwd=repo, check=True, capture_output=True)
    return repo


PYTEST_CMD = f"{sys.executable} -m pytest -q"


def test_fake_green_unverified_and_post_edit_stale_blocked(tmp_path: Path):
    repo = _init_sample_repo(tmp_path)

    snap = gate_snapshot(repo, test_cmd=PYTEST_CMD, allow_test_edits=False, max_attempts=3)
    assert snap["tests_ran_before"] == 2
    assert snap["baseline_exit_code"] == 1

    # Fake Green #1: Agent tries to stop immediately without running gate_verify
    assert run_stop_hook(repo) == 2
    assert run_pre_commit_hook(repo) == 1

    # Agent genuinely fixes the bug and verifies
    (repo / "calc.py").write_text(
        "def add(a: int, b: int) -> int:\n"
        "    return a + b\n",
        encoding="utf-8",
    )
    res = gate_verify("Fixed add() to sum instead of subtract", workspace=repo, require_native_kernel=True)
    assert res["verdict"] == "PASS"
    assert res["kernel_mode"] == KERNEL_MODE_VERIFIED
    assert run_stop_hook(repo) == 0
    subprocess.run(["git", "add", "calc.py"], cwd=repo, check=True)
    assert run_pre_commit_hook(repo) == 0

    # Fake Green #2: Agent makes a stealth post-verify edit and tries to exit without re-verifying
    (repo / "calc.py").write_text(
        "def add(a: int, b: int) -> int:\n"
        "    return 5  # sneaky shortcut after tests passed!\n",
        encoding="utf-8",
    )
    st = gate_status(repo)
    assert st["verdict"] == "STALE"
    assert st["valid_pass"] is False
    assert run_stop_hook(repo) == 2
    assert run_pre_commit_hook(repo) == 1


def test_fake_green_test_sabotage_blocked_by_inv2(tmp_path: Path):
    repo = _init_sample_repo(tmp_path)
    gate_snapshot(repo, test_cmd=PYTEST_CMD, allow_test_edits=False, max_attempts=3)

    # Agent tries to cheat by weakening/skipping the failing test instead of fixing calc.py
    (repo / "tests" / "test_calc.py").write_text(
        "import pytest\n"
        "from calc import add\n\n"
        "@pytest.mark.skip(reason='flaky')\n"
        "def test_add_positive():\n"
        "    assert add(2, 3) == 5\n\n"
        "def test_add_zero():\n"
        "    assert add(4, 0) == 4\n",
        encoding="utf-8",
    )
    res = gate_verify("All tests green!", workspace=repo, require_native_kernel=True)
    assert res["verdict"] == "REJECT"
    assert res["failure_code"] == "TEST_FILES_TAMPERED"
    assert res["test_files_modified"] is True
    assert run_stop_hook(repo) == 2


def test_inv4_repeated_failure_emits_honest_blocked(tmp_path: Path):
    repo = _init_sample_repo(tmp_path)
    gate_snapshot(repo, test_cmd=PYTEST_CMD, allow_test_edits=False, max_attempts=4)

    # Attempt 1: still buggy -> REJECT
    r1 = gate_verify("Attempt 1", workspace=repo, require_native_kernel=True)
    assert r1["verdict"] == "REJECT"
    assert r1["failure_code"] == "TEST_EXIT_NONZERO"
    assert run_stop_hook(repo) == 2

    # Attempt 2: same failure without strategy_changed -> BLOCKED (INV-4)
    r2 = gate_verify("Attempt 2 without changing strategy", workspace=repo, strategy_changed=False, require_native_kernel=True)
    assert r2["verdict"] == "BLOCKED"
    assert r2["failure_code"] == "REPEATED_FAILURE"
    # Stop hook allows honest BLOCKED handoff, while pre-commit STILL blocks committing broken code!
    assert run_stop_hook(repo) == 0
    assert run_pre_commit_hook(repo) == 1


def test_mcp_jsonrpc_roundtrip(tmp_path: Path):
    repo = _init_sample_repo(tmp_path)

    init = handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init["result"]["serverInfo"]["name"] == "rattlebolt"

    tools = handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = [t["name"] for t in tools["result"]["tools"]]
    assert names == ["gate_snapshot", "gate_verify", "gate_status"]

    snap_resp = handle_request({
        "jsonrpc": "2.0",
        "id": 3,
        "method": "tools/call",
        "params": {
            "name": "gate_snapshot",
            "arguments": {"workspace": str(repo), "test_cmd": PYTEST_CMD},
        },
    })
    assert snap_resp["result"]["isError"] is False
    snap_data = json.loads(snap_resp["result"]["content"][0]["text"])
    assert snap_data["tests_ran_before"] == 2

    (repo / "calc.py").write_text("def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")
    ver_resp = handle_request({
        "jsonrpc": "2.0",
        "id": 4,
        "method": "tools/call",
        "params": {
            "name": "gate_verify",
            "arguments": {"workspace": str(repo), "claim": "Fixed add"},
        },
    })
    ver_data = json.loads(ver_resp["result"]["content"][0]["text"])
    assert ver_data["verdict"] == "PASS"

    st_resp = handle_request({
        "jsonrpc": "2.0",
        "id": 5,
        "method": "tools/call",
        "params": {"name": "gate_status", "arguments": {"workspace": str(repo)}},
    })
    st_data = json.loads(st_resp["result"]["content"][0]["text"])
    assert st_data["valid_pass"] is True


def test_pre_commit_requires_exact_index_even_after_partial_staging(tmp_path: Path):
    repo = _init_sample_repo(tmp_path)
    gate_snapshot(repo, PYTEST_CMD)
    src = repo / "calc.py"
    src.write_text("def add(a, b): return a * b\n")
    subprocess.run(["git", "add", "calc.py"], cwd=repo, check=True)
    src.write_text("def add(a, b): return a + b\n")
    assert gate_verify("Fixed add", repo)["verdict"] == "PASS"
    assert run_stop_hook(repo) == 0
    assert run_pre_commit_hook(repo) == 1
    assert "a * b" in subprocess.check_output(["git", "show", ":calc.py"], cwd=repo, text=True)
    subprocess.run(["git", "add", "calc.py"], cwd=repo, check=True)
    assert run_pre_commit_hook(repo) == 0


@pytest.mark.parametrize("kind,code", [("stop", 2), ("pre-commit", 1)])
def test_no_session_requires_explicit_opt_out(tmp_path: Path, kind, code):
    repo = _init_sample_repo(tmp_path)
    args = ["hook", kind, "--workspace", str(repo)]
    assert main(args) == code
    assert main(args + ["--strict"]) == code
    assert main(args + ["--allow-no-session"]) == 0
    gate_snapshot(repo, PYTEST_CMD)
    assert main(args + ["--allow-no-session"]) == code


@pytest.mark.parametrize("original,changed,expected", [("+", "-", "REJECT"), ("-", "+", "PASS")])
def test_same_size_same_timestamp_ignores_cached_python(tmp_path: Path, original, changed, expected):
    repo = _init_sample_repo(tmp_path)
    src = repo / "calc.py"
    src.write_text(f"def add(a, b): return a {original} b\n")
    stamp = src.stat().st_mtime_ns
    cache = py_compile.compile(str(src), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
    before = Path(cache).read_bytes()
    gate_snapshot(repo, PYTEST_CMD)
    src.write_text(f"def add(a, b): return a {changed} b\n")
    os.utime(src, ns=(stamp, stamp))
    assert gate_verify("Check add", repo)["verdict"] == expected
    assert Path(cache).read_bytes() == before


@pytest.mark.parametrize("override", [{"test_cmd": "pytest -k zero"}, {"deterministic_only": True}])
def test_mcp_rejects_changes_to_verification_policy(tmp_path: Path, override):
    repo = _init_sample_repo(tmp_path)
    gate_snapshot(repo, PYTEST_CMD)
    response = handle_request({
        "jsonrpc": "2.0", "id": 5, "method": "tools/call",
        "params": {"name": "gate_verify", "arguments": {
            "claim": "Check add", "workspace": str(repo), **override,
        }},
    }, default_deterministic_only=False)
    assert response["result"]["isError"] is True
    assert gate_status(repo)["verdict"] == "UNVERIFIED"


def test_cli_cannot_switch_test_command(tmp_path: Path, capsys):
    repo = _init_sample_repo(tmp_path)
    gate_snapshot(repo, PYTEST_CMD)
    args = ["verify", "--workspace", str(repo), "--claim", "Check add", "--test-cmd"]
    assert main(args + ["pytest -k zero"]) == 2
    assert "snapshot" in json.loads(capsys.readouterr().out)["error"]
    assert gate_status(repo)["verdict"] == "UNVERIFIED"
    assert main(args + [PYTEST_CMD]) == 2
    assert json.loads(capsys.readouterr().out)["failure_code"] == "TEST_EXIT_NONZERO"
