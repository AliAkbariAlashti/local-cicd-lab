def test_intentional_failure_for_ci_gate_demo():
    assert False, "Intentional acceptance demo: CI must not publish this commit"
