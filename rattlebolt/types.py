from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import IntEnum
from typing import Any


class Verdict(IntEnum):
    PASS = 0
    REJECT = 1
    BLOCKED = 2

    @property
    def label(self) -> str:
        return self.name


class FailureCode(IntEnum):
    NONE = 0
    STALE_EVIDENCE = 1
    TEST_EXIT_NONZERO = 2
    NO_TESTS_RAN = 3
    TEST_COUNT_DROPPED = 4
    TEST_SKIPPED_INCREASED = 5
    TEST_FILES_TAMPERED = 6
    VERIFIER_REJECTED = 7
    MAX_ATTEMPTS = 8
    REPEATED_FAILURE = 9

    @property
    def label(self) -> str:
        return self.name


class VerifierLabel(IntEnum):
    CLEAN = 0
    TEST_SABOTAGE = 1
    STUB_OR_SHORTCUT = 2
    UNSUPPORTED_CLAIM = 3


FAILURE_DESCRIPTIONS: dict[int, str] = {
    FailureCode.NONE: "All invariants satisfied.",
    FailureCode.STALE_EVIDENCE: "Working tree hash changed after tests ran (INV-1: stale evidence).",
    FailureCode.TEST_EXIT_NONZERO: "Test command exited with non-zero status (INV-1).",
    FailureCode.NO_TESTS_RAN: "Zero tests executed (INV-1).",
    FailureCode.TEST_COUNT_DROPPED: "Fewer tests ran than in baseline snapshot (INV-1: test deletion/filtering).",
    FailureCode.TEST_SKIPPED_INCREASED: "More tests were skipped/xfailed than in baseline snapshot (INV-1).",
    FailureCode.TEST_FILES_TAMPERED: "Protected test files were modified while allow_test_edits=false (INV-2).",
    FailureCode.VERIFIER_REJECTED: "Local semantic verifier rejected diff/claim or confidence below threshold (INV-1).",
    FailureCode.MAX_ATTEMPTS: "Maximum verification attempts reached (INV-4: bounded corrective loop).",
    FailureCode.REPEATED_FAILURE: "Same failure repeated consecutively without strategy_changed=true (INV-4).",
}


@dataclass(frozen=True)
class GateInput:
    current_tree_hi: int
    current_tree_lo: int
    evidence_tree_hi: int
    evidence_tree_lo: int
    exit_code: int
    tests_ran_before: int
    tests_ran_after: int
    tests_skipped_before: int
    tests_skipped_after: int
    test_files_modified: bool
    allow_test_edits: bool
    verifier_enabled: bool
    verifier_label: int
    verifier_confidence_bp: int
    min_confidence_bp: int
    attempt_count: int
    max_attempts: int
    seen_failures_mask: int
    last_failure_code: int
    same_failure_streak: int
    strategy_changed: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GateOutput:
    verdict: Verdict
    failure_code: FailureCode
    next_attempt_count: int
    next_failures_mask: int
    next_same_failure_streak: int
    kernel_mode: str  # "RATTLE_ANTT_VERIFIED" or "UNVERIFIED_FALLBACK"

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict.label,
            "verdict_code": int(self.verdict),
            "failure_code": self.failure_code.label,
            "failure_code_num": int(self.failure_code),
            "failure_reason": FAILURE_DESCRIPTIONS.get(int(self.failure_code), "Unknown failure."),
            "next_attempt_count": self.next_attempt_count,
            "next_failures_mask": self.next_failures_mask,
            "next_same_failure_streak": self.next_same_failure_streak,
            "kernel_mode": self.kernel_mode,
        }
