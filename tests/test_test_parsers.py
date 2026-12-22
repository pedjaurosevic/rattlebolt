from rattlebolt.test_runner import parse_test_counts


def test_parse_pytest_counts():
    ran, skipped, parser = parse_test_counts("===== 5 passed, 1 skipped, 2 xfailed in 0.14s =====")
    assert parser == "pytest"
    assert ran == 5
    assert skipped == 3


def test_parse_pytest_with_failures_and_deselected():
    ran, skipped, parser = parse_test_counts("1 failed, 4 passed, 2 deselected in 0.22s")
    assert parser == "pytest"
    assert ran == 5
    assert skipped == 2


def test_parse_cargo_counts():
    out = "test result: ok. 12 passed; 0 failed; 1 ignored; 0 measured; 2 filtered out; finished in 0.01s"
    ran, skipped, parser = parse_test_counts(out)
    assert parser == "cargo"
    assert ran == 12
    assert skipped == 3


def test_parse_unittest_counts():
    out = "....s\n----------------------------------------------------------------------\nRan 5 tests in 0.001s\n\nOK (skipped=1)"
    ran, skipped, parser = parse_test_counts(out)
    assert parser == "unittest"
    assert ran == 4
    assert skipped == 1


def test_parse_jest_counts():
    out = "Test Suites: 1 passed, 1 total\nTests:       2 skipped, 6 passed, 8 total"
    ran, skipped, parser = parse_test_counts(out)
    assert parser == "jest_vitest"
    assert ran == 6
    assert skipped == 2


def test_parse_unknown_fails_closed():
    ran, skipped, parser = parse_test_counts("Everything looks totally fine!")
    assert parser == "none"
    assert ran == 0
    assert skipped == 0
