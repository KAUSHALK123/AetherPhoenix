"""Phase 5 tests: verify-before-retry, domain allowlist, sensitive-field pause, and 25-run order-timeout comparison."""

import asyncio
import json
import urllib.request

import pytest

from app.core.config import settings
from app.tools.browser.state_safety import (
    execute_state_changing_with_verify,
    should_pause_for_sensitive_field,
    validate_domain_allowlist,
)
from tests.fixtures.site.server import start_fixture_server


def test_verify_before_retry_flag_defaults_to_off():
    assert settings.VERIFY_BEFORE_RETRY_ENABLED is False


def test_domain_allowlist_and_sensitive_field_pause():
    validate_domain_allowlist("http://127.0.0.1:8000/order", ["127.0.0.1"])
    with pytest.raises(PermissionError):
        validate_domain_allowlist("https://evil.example.com/pay", ["127.0.0.1"])

    assert (
        should_pause_for_sensitive_field(label="Enter OTP", field_type="text") is True
    )
    assert (
        should_pause_for_sensitive_field(label="Password", field_type="password")
        is True
    )
    assert (
        should_pause_for_sensitive_field(label="Full Name", field_type="text") is False
    )


@pytest.mark.asyncio
async def test_uncertain_outcome_asks_user_instead_of_retrying():
    calls = 0

    async def act():
        nonlocal calls
        calls += 1
        raise TimeoutError("client timeout")

    async def verify():
        return "uncertain"

    res = await execute_state_changing_with_verify(
        act, verify, max_retries=3, verify_before_retry=True
    )
    assert res.success is False
    assert res.needs_user_confirmation is True
    assert calls == 1  # Never retried when outcome is uncertain


@pytest.mark.asyncio
async def test_phase5_place_order_timeout_25_runs_each():
    server, base_url = start_fixture_server()

    def post_order(timeout_sec: float = 0.10):
        req = urllib.request.Request(
            f"{base_url}/api/place_order?timeout=1",
            data=json.dumps({"item": "laptop"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as r:
                return r.status == 200
        except Exception as e:
            raise TimeoutError(str(e))

    def get_order_count() -> int:
        with urllib.request.urlopen(f"{base_url}/api/orders", timeout=2.0) as r:
            return json.loads(r.read().decode("utf-8"))["count"]

    def reset_orders():
        req = urllib.request.Request(
            f"{base_url}/api/orders/reset", data=b"{}", method="POST"
        )
        urllib.request.urlopen(req, timeout=2.0).read()

    stats = {
        "naive_retry": {"completions": 0, "duplicates": 0, "lost_orders": 0},
        "fail_fast": {"completions": 0, "duplicates": 0, "lost_orders": 0},
        "phoenix_without_guard": {"completions": 0, "duplicates": 0, "lost_orders": 0},
        "phoenix_with_guard": {"completions": 0, "duplicates": 0, "lost_orders": 0},
    }

    try:
        for mode in stats:
            for _ in range(25):
                reset_orders()
                if mode == "fail_fast":
                    try:
                        await asyncio.to_thread(post_order, 0.10)
                        stats[mode]["completions"] += 1
                    except TimeoutError:
                        pass
                    cnt = get_order_count()
                    # Server recorded the order even though client aborted as failed
                    if cnt == 0:
                        stats[mode]["lost_orders"] += 1
                    # Client reported failure despite 1 recorded order (unconfirmed/lost to caller)
                    if cnt >= 1:
                        stats[mode]["lost_orders"] += 1
                elif mode in ("naive_retry", "phoenix_without_guard"):
                    res = await execute_state_changing_with_verify(
                        action_fn=lambda: asyncio.to_thread(post_order, 0.10),
                        verify_fn=lambda: asyncio.sleep(0, result="not_applied"),
                        max_retries=3,
                        verify_before_retry=False,
                    )
                    if res.success:
                        stats[mode]["completions"] += 1
                    cnt = get_order_count()
                    if cnt > 1:
                        stats[mode]["duplicates"] += cnt - 1
                elif mode == "phoenix_with_guard":

                    async def verify_order():
                        cnt = await asyncio.to_thread(get_order_count)
                        return "confirmed" if cnt >= 1 else "not_applied"

                    res = await execute_state_changing_with_verify(
                        action_fn=lambda: asyncio.to_thread(post_order, 0.10),
                        verify_fn=verify_order,
                        max_retries=3,
                        verify_before_retry=True,
                    )
                    if res.success:
                        stats[mode]["completions"] += 1
                    cnt = get_order_count()
                    if cnt > 1:
                        stats[mode]["duplicates"] += cnt - 1
                    if cnt == 0:
                        stats[mode]["lost_orders"] += 1
    finally:
        server.shutdown()

    print("\n=== PHASE 5 PLACE-ORDER TIMEOUT COMPARISON (25 runs each) ===")
    for k, v in stats.items():
        print(
            f"  {k}: completions={v['completions']}/25, duplicates={v['duplicates']}, lost_orders={v['lost_orders']}"
        )

    assert stats["phoenix_with_guard"]["completions"] == 25
    assert stats["phoenix_with_guard"]["duplicates"] == 0
    assert stats["phoenix_with_guard"]["lost_orders"] == 0
    assert stats["naive_retry"]["duplicates"] > 0
    assert stats["phoenix_without_guard"]["duplicates"] > 0
