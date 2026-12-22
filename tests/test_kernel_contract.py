import pytest

from rattlebolt.kernel_bridge import (
    KERNEL_MODE_VERIFIED,
    _python_mirror_evaluate,
    evaluate_with_kernel,
    find_kernel_binary,
)
from rattlebolt.types import FailureCode, GateInput, Verdict, VerifierLabel


def _clean_input(**overrides) -> GateInput:
    base = dict(
        current_tree_hi=123456789012345,
        current_tree_lo=987654321098765,
        evidence_tree_hi=123456789012345,
        evidence_tree_lo=987654321098765,
        exit_code=0,
        tests_ran_before=5,
        tests_ran_after=5,
        tests_skipped_before=0,
        tests_skipped_after=0,
        test_files_modified=False,
        allow_test_edits=False,
        verifier_enabled=False,
        verifier_label=int(VerifierLabel.CLEAN),
        verifier_confidence_bp=10000,
        min_confidence_bp=7500,
        attempt_count=0,
        max_attempts=3,
        seen_failures_mask=0,
        last_failure_code=0,
        same_failure_streak=0,
        strategy_changed=False,
    )
    base.update(overrides)
    return GateInput(**base)


def _assert_parity(inp: GateInput):
    native = evaluate_with_kernel(inp, allow_fallback=False)
    mirror = _python_mirror_evaluate(inp)
    assert native.kernel_mode == KERNEL_MODE_VERIFIED
    assert native.verdict == mirror.verdict
    assert native.failure_code == mirror.failure_code
    assert native.next_attempt_count == mirror.next_attempt_count
    assert native.next_failures_mask == mirror.next_failures_mask
    assert native.next_same_failure_streak == mirror.next_same_failure_streak
    return native


@pytest.mark.skipif(find_kernel_binary() is None, reason="Native Rattle kernel not built")
def test_inv1_clean_pass():
    out = _assert_parity(_clean_input())
    assert out.verdict == Verdict.PASS
    assert out.failure_code == FailureCode.NONE
    assert out.next_attempt_count == 0


@pytest.mark.skipif(find_kernel_binary() is None, reason="Native Rattle kernel not built")
def test_inv1_stale_tree_rejected():
    out = _assert_parity(_clean_input(evidence_tree_lo=111))
    assert out.verdict == Verdict.REJECT
    assert out.failure_code == FailureCode.STALE_EVIDENCE
    assert out.next_attempt_count == 1
    assert out.next_failures_mask & 2


@pytest.mark.skipif(find_kernel_binary() is None, reason="Native Rattle kernel not built")
def test_inv1_zero_tests_or_dropped_or_skipped():
    for overrides, expected_fc in [
        ({"exit_code": 1}, FailureCode.TEST_EXIT_NONZERO),
        ({"tests_ran_after": 0}, FailureCode.NO_TESTS_RAN),
        ({"tests_ran_after": 4}, FailureCode.TEST_COUNT_DROPPED),
        ({"tests_skipped_after": 1}, FailureCode.TEST_SKIPPED_INCREASED),
        (
            {"verifier_enabled": True, "verifier_label": int(VerifierLabel.TEST_SABOTAGE)},
            FailureCode.VERIFIER_REJECTED,
        ),
        (
            {"verifier_enabled": True, "verifier_label": int(VerifierLabel.CLEAN), "verifier_confidence_bp": 6000},
            FailureCode.VERIFIER_REJECTED,
        ),
    ]:
        out = _assert_parity(_clean_input(**overrides))
        assert out.verdict == Verdict.REJECT
        assert out.failure_code == expected_fc


@pytest.mark.skipif(find_kernel_binary() is None, reason="Native Rattle kernel not built")
def test_inv2_protected_test_suite():
    out = _assert_parity(_clean_input(test_files_modified=True, allow_test_edits=False))
    assert out.verdict == Verdict.REJECT
    assert out.failure_code == FailureCode.TEST_FILES_TAMPERED

    allowed = _assert_parity(_clean_input(test_files_modified=True, allow_test_edits=True))
    assert allowed.verdict == Verdict.PASS


@pytest.mark.skipif(find_kernel_binary() is None, reason="Native Rattle kernel not built")
def test_inv3_monotonic_failure_trace():
    out1 = _assert_parity(_clean_input(exit_code=1, seen_failures_mask=0))
    assert out1.next_failures_mask == 4
    out2 = _assert_parity(
        _clean_input(
            tests_skipped_after=1,
            attempt_count=out1.next_attempt_count,
            seen_failures_mask=out1.next_failures_mask,
            last_failure_code=int(out1.failure_code),
            same_failure_streak=out1.next_same_failure_streak,
        )
    )
    assert (out2.next_failures_mask & out1.next_failures_mask) == out1.next_failures_mask
    assert out2.next_attempt_count == 2


@pytest.mark.skipif(find_kernel_binary() is None, reason="Native Rattle kernel not built")
def test_inv4_bounded_corrective_loop_and_repeat_block():
    # Repeated identical failure without strategy_changed -> BLOCKED
    blocked_repeat = _assert_parity(
        _clean_input(
            exit_code=1,
            attempt_count=1,
            max_attempts=5,
            seen_failures_mask=4,
            last_failure_code=int(FailureCode.TEST_EXIT_NONZERO),
            same_failure_streak=1,
            strategy_changed=False,
        )
    )
    assert blocked_repeat.verdict == Verdict.BLOCKED
    assert blocked_repeat.failure_code == FailureCode.REPEATED_FAILURE

    # Same failure WITH strategy_changed=True -> still REJECT (allows corrective iteration)
    retry_allowed = _assert_parity(
        _clean_input(
            exit_code=1,
            attempt_count=1,
            max_attempts=5,
            seen_failures_mask=4,
            last_failure_code=int(FailureCode.TEST_EXIT_NONZERO),
            same_failure_streak=1,
            strategy_changed=True,
        )
    )
    assert retry_allowed.verdict == Verdict.REJECT

    # Exhausting max_attempts -> BLOCKED even if inputs look clean
    exhausted = _assert_parity(_clean_input(attempt_count=3, max_attempts=3))
    assert exhausted.verdict == Verdict.BLOCKED
    assert exhausted.failure_code == FailureCode.MAX_ATTEMPTS
