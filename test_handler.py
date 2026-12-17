# test_handler.py
import datetime
import json
import pytest

from handler import execute_action, handle_webhook


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _expected_roi(payload):
    """Calculate expected ROI dict using the same algorithm as handler."""
    sponsorship_fee = float(payload["sponsorship_fee"])
    avg_listeners = int(payload["avg_listeners"])
    cpm = float(payload["cpm"])
    conversion_rate = float(payload["conversion_rate"])
    avg_order_value = float(payload["avg_order_value"])
    tax_rate = float(payload["tax_rate"])

    revenue_listeners = avg_listeners * (cpm / 1_000)
    orders = avg_listeners * (conversion_rate / 100)
    revenue_orders = orders * avg_order_value
    gross = revenue_listeners + revenue_orders
    net = gross / (1 - tax_rate / 100) if 0 <= tax_rate < 100 else gross
    roi = ((net - sponsorship_fee) / sponsorship_fee) * 100 if sponsorship_fee else 0.0

    return {
        "sponsorship_fee": round(sponsorship_fee, 2),
        "avg_listeners": avg_listeners,
        "cpm": round(cpm, 2),
        "conversion_rate": round(conversion_rate, 2),
        "avg_order_value": round(avg_order_value, 2),
        "tax_rate": round(tax_rate, 2),
        "revenue_listeners": round(revenue_listeners, 2),
        "orders": round(orders, 2),
        "revenue_orders": round(revenue_orders, 2),
        "gross_revenue": round(gross, 2),
        "net_revenue": round(net, 2),
        "roi": round(roi, 3),
        "status": "calculated",
    }


# --------------------------------------------------------------------------- #
# Tests
# --------------------------------------------------------------------------- #
def test_calculate_roi_basic():
    payload = {
        "sponsorship_fee": 500,
        "avg_listeners": 12_000,
        "cpm": 25,
        "conversion_rate": 2.5,
        "avg_order_value": 45,
        "tax_rate": 15,
    }
    result = execute_action("calculate_roi", payload, {})
    expected = _expected_roi(payload)

    # Verify every key/value matches the expected rounded result
    assert result == expected
    # Spot‑check a few critical values
    assert result["revenue_listeners"] == 300.00
    assert result["orders"] == 300.00
    assert result["revenue_orders"] == 13_500.00
    assert result["gross_revenue"] == 13_800.00
    assert result["net_revenue"] == 16_235.29
    assert result["roi"] == 3147.059


def test_secondary_actions_edge_cases():
    # ---- save_simulation ---------------------------------------------------
    tenant = {}
    payload = {"foo": "bar", "num": 42}
    saved = execute_action("save_simulation", payload, tenant)
    assert saved["status"] == "saved"
    assert saved["simulation_id"] == 1
    assert tenant["simulations"][0] == payload

    # ---- fetch_weekly_trends (static fallback) ----------------------------
    trends = execute_action("fetch_weekly_trends", {}, tenant)
    assert trends["status"] == "static"
    today = datetime.date.today()
    week_start = today - datetime.timedelta(days=today.weekday())
    assert trends["week_start"] == week_start.isoformat()
    assert trends["average_cpm"] == 27.5
    assert trends["average_conversion_rate"] == 3.1
    assert trends["average_order_value"] == 48.0

    # ---- calculate_roi with zero sponsorship fee (division guard) -------
    zero_fee_payload = {
        "sponsorship_fee": 0,
        "avg_listeners": 0,
        "cpm": 0,
        "conversion_rate": 0,
        "avg_order_value": 0,
        "tax_rate": 0,
    }
    zero_result = execute_action("calculate_roi", zero_fee_payload, {})
    assert zero_result["roi"] == 0.0
    assert zero_result["net_revenue"] == 0.0
    assert zero_result["gross_revenue"] == 0.0


def test_handle_webhook_orders_paid():
    payload = {
        "sponsorship_fee": 250,
        "avg_listeners": 5_000,
        "cpm": 30,
        "conversion_rate": 1.2,
        "avg_order_value": 60,
        "tax_rate": 10,
    }
    response = handle_webhook("orders/paid", payload, {})
    assert response["handled"] is True
    assert response["event_type"] == "orders/paid"
    # The response should contain the ROI calculation dict fields
    for key in ("roi", "net_revenue", "gross_revenue", "status"):
        assert key in response
    # Verify ROI is positive for this realistic scenario
    assert response["roi"] > 0


def test_invalid_payload_and_unknown_action():
    # Non‑dict payload to execute_action raises ValueError
    with pytest.raises(ValueError):
        execute_action("calculate_roi", "not a dict", {})

    # Unknown action returns neutral response
    unknown = execute_action("nonexistent", {}, {})
    assert unknown["status"] == "unknown_action"
    assert unknown["action"] == "nonexistent"

    # handle_webhook with invalid payload returns handled=False and error
    bad = handle_webhook("orders/paid", "invalid", {})
    assert bad["handled"] is False
    assert "error" in bad