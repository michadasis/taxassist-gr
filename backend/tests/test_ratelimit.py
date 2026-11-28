from app.ratelimit import RateLimiter


def test_allows_up_to_the_limit_then_blocks():
    limiter = RateLimiter(per_minute=2)
    assert limiter.allow("a", now=0)
    assert limiter.allow("a", now=1)
    assert not limiter.allow("a", now=2)


def test_each_client_has_its_own_count():
    limiter = RateLimiter(per_minute=1)
    assert limiter.allow("a", now=0)
    assert limiter.allow("b", now=0)


def test_old_requests_leave_the_window():
    limiter = RateLimiter(per_minute=1)
    assert limiter.allow("a", now=0)
    assert not limiter.allow("a", now=30)
    assert limiter.allow("a", now=60)


def test_zero_means_no_limit():
    limiter = RateLimiter(per_minute=0)
    assert all(limiter.allow("a", now=0) for _ in range(100))
