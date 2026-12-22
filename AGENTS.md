# RattleBolt — Agent Entry

- **Specification:** `SPEC.md`
- **Current status & verification:** `STATUS.md`
- **Primary host:** `po-master:~/rattlebolt`
- **Layer 1 (Rattle + AnTT kernel):** `kernel/logic/src/lib.rt`, `kernel/logic/specs/Lib.antt`, `kernel/cli/src/main.rt`. Rebuild with `./scripts/build_kernel.sh` (uses `~/hand-rattle/_tools/env.sh`; do not modify `~/hand-rattle`).
- **Layer 3 (Python orchestrator, MCP, hooks):** `rattlebolt/`, tests in `tests/`. Run tests with `PYTHONPATH=. pytest -v tests/` or `.venv/bin/rattlebolt doctor`.
- Commit or push only on explicit owner request.
