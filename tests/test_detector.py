"""Tests for tripwire.detector."""

import pytest
from tripwire.detector import LoopDetector


def test_no_detection_below_threshold():
    d = LoopDetector(repeat_threshold=5, window_seconds=60)
    for _ in range(4):
        assert d.record_call("search", {"q": "hello"}) is None


def test_detects_loop():
    d = LoopDetector(repeat_threshold=3, window_seconds=60)
    d.record_call("search", {"q": "hello"})
    d.record_call("search", {"q": "hello"})
    result = d.record_call("search", {"q": "hello"})
    assert result == "loop"


def test_different_args_no_loop():
    d = LoopDetector(repeat_threshold=3, window_seconds=60)
    d.record_call("search", {"q": "a"})
    d.record_call("search", {"q": "b"})
    result = d.record_call("search", {"q": "c"})
    assert result is None


def test_reset_clears():
    d = LoopDetector(repeat_threshold=2, window_seconds=60)
    d.record_call("tool", "x")
    d.record_call("tool", "x")
    d.reset()
    assert d.record_call("tool", "x") is None


def test_rate_spike():
    d = LoopDetector(repeat_threshold=100, window_seconds=10, rate_spike_per_sec=5)
    for i in range(20):
        result = d.record_call(f"tool_{i}", str(i))
    # With 20 calls in <1s, rate > 5/s → should spike
    assert result == "rate_spike"


class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    c = _Clock()
    monkeypatch.setattr("tripwire.detector.time.monotonic", c)
    return c


def test_two_quick_calls_are_not_a_spike(clock):
    d = LoopDetector(repeat_threshold=100, window_seconds=10, rate_spike_per_sec=5)
    assert d.record_call("a", 1) is None
    clock.now += 0.01
    assert d.record_call("b", 2) is None


def test_spike_after_limit_exceeded_within_a_second(clock):
    d = LoopDetector(repeat_threshold=100, window_seconds=10, rate_spike_per_sec=5)
    results = []
    for i in range(6):
        results.append(d.record_call(f"t{i}", i))
        clock.now += 0.1
    assert results[:5] == [None] * 5
    assert results[5] == "rate_spike"


def test_calls_with_the_same_timestamp_count(clock):
    d = LoopDetector(repeat_threshold=100, window_seconds=10, rate_spike_per_sec=2)
    assert d.record_call("a", 1) is None
    assert d.record_call("b", 2) is None
    assert d.record_call("c", 3) == "rate_spike"


def test_steady_rate_under_limit_never_spikes(clock):
    d = LoopDetector(repeat_threshold=100, window_seconds=60, rate_spike_per_sec=5)
    for i in range(50):
        assert d.record_call(f"t{i}", i) is None
        clock.now += 0.25


def test_limit_below_one_per_second(clock):
    d = LoopDetector(repeat_threshold=100, window_seconds=60, rate_spike_per_sec=0.5)
    assert d.record_call("a", 1) is None
    clock.now += 3
    assert d.record_call("b", 2) is None
    clock.now += 0.5
    assert d.record_call("c", 3) == "rate_spike"
