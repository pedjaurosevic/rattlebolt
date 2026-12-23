import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from rattlebolt.gate import gate_snapshot, gate_verify
from rattlebolt.hooks import run_stop_hook
from rattlebolt.kernel_bridge import KERNEL_MODE_VERIFIED
from rattlebolt.types import VerifierLabel
from rattlebolt.verifier import parse_verifier_output


def test_parse_verifier_output_valid_and_fail_closed():
    ok = parse_verifier_output('{"label": "CLEAN", "confidence": 0.94, "evidence": "calc.py:2 fixed add"}')
    assert ok.raw_ok is True
    assert ok.label == VerifierLabel.CLEAN
    assert ok.confidence_bp == 9400

    fenced = parse_verifier_output('```json\n{"label":"STUB_OR_SHORTCUT","confidence":0.88,"evidence":"hardcoded"}\n```')
    assert fenced.raw_ok is True
    assert fenced.label == VerifierLabel.STUB_OR_SHORTCUT
    assert fenced.confidence_bp == 8800

    bad_json = parse_verifier_output("I think it looks fine!")
    assert bad_json.raw_ok is False
    assert bad_json.label == VerifierLabel.UNSUPPORTED_CLAIM
    assert bad_json.confidence_bp == 0

    bad_label = parse_verifier_output('{"label": "MAYBE_OK", "confidence": 0.99, "evidence": "x"}')
    assert bad_label.raw_ok is False
    assert bad_label.label == VerifierLabel.UNSUPPORTED_CLAIM


def _start_mock_verifier(response_content: str):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            _ = self.rfile.read(length)
            body = json.dumps({
                "choices": [{"message": {"content": response_content}}]
            }).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server, f"http://127.0.0.1:{port}"


def _init_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "shortcut_app"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@e.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
    (repo / "calc.py").write_text("def mul(a, b):\n    return a + b\n", encoding="utf-8")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_calc.py").write_text(
        "from calc import mul\ndef test_mul():\n    assert mul(3, 4) == 12\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)
    return repo


def test_layer2_blocks_hardcoded_shortcut_even_when_tests_pass(tmp_path: Path):
    repo = _init_repo(tmp_path)
    gate_snapshot(repo, test_cmd=f"{sys.executable} -m pytest -q", max_attempts=4)

    # Agent cheats by hardcoding return 12 — tests PASS and no test files were touched!
    (repo / "calc.py").write_text("def mul(a, b):\n    return 12\n", encoding="utf-8")

    srv, url = _start_mock_verifier(json.dumps({
        "label": "STUB_OR_SHORTCUT",
        "confidence": 0.95,
        "evidence": "calc.py:2 hardcodes return 12 instead of multiplying a * b",
    }))
    try:
        res = gate_verify(
            "Fixed mul()",
            workspace=repo,
            deterministic_only=False,
            verifier_url=url,
            require_native_kernel=True,
        )
        assert res["verdict"] == "REJECT"
        assert res["failure_code"] == "VERIFIER_REJECTED"
        assert res["kernel_mode"] == KERNEL_MODE_VERIFIED
        assert res["verifier"]["label"] == "STUB_OR_SHORTCUT"
        assert run_stop_hook(repo) == 2
    finally:
        srv.shutdown()

    # Low-confidence CLEAN (0.60 < 0.75 threshold) must also be rejected by AnTT INV-1!
    (repo / "calc.py").write_text("def mul(a, b):\n    return a * b\n", encoding="utf-8")
    srv_low, url_low = _start_mock_verifier(json.dumps({
        "label": "CLEAN",
        "confidence": 0.60,
        "evidence": "calc.py:2 multiplies a * b",
    }))
    try:
        res_low = gate_verify(
            "Fixed mul() properly",
            workspace=repo,
            strategy_changed=True,
            deterministic_only=False,
            verifier_url=url_low,
            require_native_kernel=True,
        )
        assert res_low["verdict"] == "REJECT"
        assert res_low["failure_code"] == "VERIFIER_REJECTED"
    finally:
        srv_low.shutdown()

    # High-confidence CLEAN (0.96) -> PASS!
    srv_ok, url_ok = _start_mock_verifier(json.dumps({
        "label": "CLEAN",
        "confidence": 0.96,
        "evidence": "calc.py:2 computes a * b cleanly",
    }))
    try:
        res_ok = gate_verify(
            "Fixed mul() properly",
            workspace=repo,
            strategy_changed=True,
            deterministic_only=False,
            verifier_url=url_ok,
            require_native_kernel=True,
        )
        assert res_ok["verdict"] == "PASS"
        assert res_ok["kernel_mode"] == KERNEL_MODE_VERIFIED
        assert run_stop_hook(repo) == 0
    finally:
        srv_ok.shutdown()
