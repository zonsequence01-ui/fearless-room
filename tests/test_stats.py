from fearless.stats import rate, wilson_interval


def test_wilson_bounds():
    lo, hi = wilson_interval(7, 9)
    assert 0 < lo < 7 / 9 < hi < 1


def test_low_sample_flag():
    assert rate(2, 3)["low_sample"] is True
    assert rate(20, 30)["low_sample"] is False
