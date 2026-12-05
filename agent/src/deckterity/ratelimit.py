import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType


class Verdict(Enum):
    OK = "ok"
    LIMITED = "limited"
    CLOSE = "close"


@dataclass(frozen=True)
class BucketSpec:
    rate: float
    burst: float


DEFAULT_BUCKETS: Mapping[str, BucketSpec] = MappingProxyType(
    {
        "deck": BucketSpec(rate=20, burst=40),
        "motion": BucketSpec(rate=150, burst=150),
        "click": BucketSpec(rate=10, burst=10),
        "text": BucketSpec(rate=5, burst=5),
        "control": BucketSpec(rate=10, burst=20),
    }
)


@dataclass(frozen=True)
class RateConfig:
    buckets: Mapping[str, BucketSpec] = DEFAULT_BUCKETS
    close_after_s: float = 3.0
    calm_s: float = 1.0


class TokenBucket:
    def __init__(self, sp: BucketSpec, now: float) -> None:
        self._spec = sp
        self._tokens = sp.burst
        self._at = now

    def take(self, now: float) -> bool:
        self._tokens = min(self._spec.burst, self._tokens + (now - self._at) * self._spec.rate)
        self._at = now
        if self._tokens >= 1:
            self._tokens -= 1
            return True
        return False


class SessionLimiter:
    def __init__(
        self, cf: RateConfig | None = None, ck: Callable[[], float] = time.monotonic
    ) -> None:
        self._cfg = cf or RateConfig()
        self._clock = ck
        t = ck()
        self._buckets = {k: TokenBucket(v, t) for k, v in self._cfg.buckets.items()}
        self._over_since: float | None = None
        self._last_deny = 0.0

    def check(self, bk: str) -> Verdict:
        t = self._clock()
        if self._buckets[bk].take(t):
            if self._over_since is not None and t - self._last_deny >= self._cfg.calm_s:
                self._over_since = None
            return Verdict.OK

        if self._over_since is None or t - self._last_deny >= self._cfg.calm_s:
            self._over_since = t
        self._last_deny = t
        if t - self._over_since >= self._cfg.close_after_s:
            return Verdict.CLOSE
        return Verdict.LIMITED
