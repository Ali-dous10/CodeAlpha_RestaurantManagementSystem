from decimal import Decimal

import pytest

pytestmark = pytest.mark.django_db


def complete_order(client, table, dish, qty):
    oid = client.post(
        "/api/orders/", {"items": [{"menu_item": dish.pk, "quantity": qty}], "table": table.pk}, format="json"
    ).data["order"]["id"]
    for step in ("preparing", "ready", "completed"):
        client.post(f"/api/orders/{oid}/status/", {"status": step})
    return oid


def test_reports_are_manager_only(as_user, staff):
    for url in ("/api/reports/dashboard/", "/api/reports/daily-sales/", "/api/reports/sales/", "/api/reports/low-stock/"):
        assert as_user(staff).get(url).status_code == 403, url


def test_daily_sales_counts_completed_orders_only(as_user, manager, table, burger):
    client = as_user(manager)
    complete_order(client, table, burger, 2)
    complete_order(client, table, burger, 1)
    # an open order is not revenue yet
    client.post("/api/orders/", {"items": [{"menu_item": burger.pk, "quantity": 1}], "table": table.pk}, format="json")

    data = client.get("/api/reports/daily-sales/").data
    assert data["completed_orders"] == 2
    assert data["revenue"] == "29.70"
    assert data["average_order_value"] == "14.85"
    assert data["top_items"][0]["name"] == "Burger"
    assert data["top_items"][0]["quantity_sold"] == 3


def test_sales_range_fills_empty_days(as_user, manager):
    data = as_user(manager).get("/api/reports/sales/", {"start": "2026-12-01", "end": "2026-12-03"}).data
    assert [d["date"] for d in data] == ["2026-12-01", "2026-12-02", "2026-12-03"]
    assert all(d["revenue"] == "0.00" for d in data)


def test_low_stock_report(as_user, manager, beef, bun):
    beef.quantity = Decimal("2")
    beef.save()
    data = as_user(manager).get("/api/reports/low-stock/").data
    assert [row["name"] for row in data] == ["Beef"]
    assert Decimal(data[0]["suggested_order"]) == Decimal("4")  # back up to twice the reorder level


def test_dashboard(as_user, manager, table, burger):
    client = as_user(manager)
    complete_order(client, table, burger, 1)
    client.post("/api/orders/", {"items": [{"menu_item": burger.pk, "quantity": 1}], "table": table.pk}, format="json")
    data = client.get("/api/reports/dashboard/").data
    assert data["revenue_today"] == "9.90"
    assert data["open_orders"] == {"pending": 1}
