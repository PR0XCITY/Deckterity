from deckterity.ratelimit import (
    DEFAULT_BUCKETS,
    BucketSpec,
    RateConfig,
    SessionLimiter,
    TokenBucket,
    Verdict,
)
from tests.conftest import FakeClock


def test_spec_rates() -> None:
    assert DEFAULT_BUCKETS["deck"] == BucketSpec(20, 40)
    assert DEFAULT_BUCKETS["motion"].rate == 150
    assert DEFAULT_BUCKETS["click"].rate == 10
    assert DEFAULT_BUCKETS["text"].rate == 5


def test_bucket_burst_and_refill() -> None:
    b = TokenBucket(BucketSpec(rate=2, burst=3), 0.0)
    assert [b.take(0.0) for _ in range(4)] == [True, True, True, False]
    assert not b.take(0.4)
    assert b.take(0.5)
    assert b.take(10.0)
    assert [b.take(10.0) for _ in range(3)] == [True, True, False]


def test_deck_bucket_allows_burst_of_40() -> None:
    c = FakeClock()
    lm = SessionLimiter(ck=c)
    vs = [lm.check("deck") for _ in range(41)]
    assert vs[:40] == [Verdict.OK] * 40
    assert vs[40] is Verdict.LIMITED


def test_buckets_are_independent() -> None:
    c = FakeClock()
    lm = SessionLimiter(ck=c)
    for _ in range(5):
        lm.check("text")
    assert lm.check("text") is Verdict.LIMITED
    assert lm.check("click") is Verdict.OK
    assert lm.check("motion") is Verdict.OK


def test_continuous_overload_closes_after_3s() -> None:
    c = FakeClock()
    lm = SessionLimiter(ck=c)
    vs = []
    for _ in range(400):
        vs.append(lm.check("text"))
        c.t += 0.01
    assert Verdict.CLOSE in vs
    first = vs.index(Verdict.CLOSE)
    assert 0.01 * first >= 3.0
    assert Verdict.OK in vs[:first]


def test_calm_period_resets_overload() -> None:
    c = FakeClock()
    lm = SessionLimiter(RateConfig(close_after_s=3.0, calm_s=1.0), ck=c)
    for _ in range(2):
        for _ in range(30):
            lm.check("text")
            c.t += 0.05
        c.t += 2.0
        assert lm.check("text") is Verdict.OK
    for _ in range(10):
        assert lm.check("text") is not Verdict.CLOSE
        c.t += 0.05
