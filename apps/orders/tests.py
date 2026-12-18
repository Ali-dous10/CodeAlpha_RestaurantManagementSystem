from decimal import Decimal

import pytest

from apps.inventory.models import StockMovement
from apps.orders.models import Order

pytestmark = pytest.mark.django_db


def order(client, items, **extra):
    return client.post("/api/orders/", {"items": items, **extra}, format="json")


def test_placing_order_deducts_stock_and_totals(as_user, staff, table, burger, beef, bun):
    res = order(as_user(staff), [{"menu_item": burger.pk, "quantity": 3}], table=table.pk)
    assert res.status_code == 201, res.data
    assert Decimal(res.data["order"]["total_amount"]) == Decimal("29.70")
    beef.refresh_from_db()
    bun.refresh_from_db()
    assert beef.quantity == Decimal("7")
    assert bun.quantity == Decimal("7")
    assert StockMovement.objects.filter(reason=StockMovement.Reason.ORDER).count() == 2


def test_order_refused_when_stock_short_and_nothing_saved(as_user, staff, table, burger, beef):
    res = order(as_user(staff), [{"menu_item": burger.pk, "quantity": 11}], table=table.pk)
    assert res.status_code == 400
    assert res.data["shortages"][0]["item"] in {"Beef", "Bun"}
    assert not Order.objects.exists()  # the whole transaction was rolled back
    beef.refresh_from_db()
    assert beef.quantity == Decimal("10")


def test_price_is_frozen_at_order_time(as_user, staff, table, burger):
    oid = order(as_user(staff), [{"menu_item": burger.pk, "quantity": 1}], table=table.pk).data["order"]["id"]
    burger.price = Decimal("50")
    burger.save()
    assert Order.objects.get(pk=oid).items.get().unit_price == Decimal("9.90")


def test_repeated_dish_lines_are_merged(as_user, staff, table, burger):
    items = [{"menu_item": burger.pk, "quantity": 1}, {"menu_item": burger.pk, "quantity": 2}]
    res = order(as_user(staff), items, table=table.pk)
    assert [(i["name"], i["quantity"]) for i in res.data["order"]["items"]] == [("Burger", 3)]


def test_low_stock_alert_returned(as_user, staff, table, burger):
    res = order(as_user(staff), [{"menu_item": burger.pk, "quantity": 7}], table=table.pk)  # 10 → 3 = reorder level
    assert set(res.data["low_stock_alerts"]) == {"Beef", "Bun"}


def test_unavailable_dish_refused(as_user, staff, table, burger):
    burger.is_available = False
    burger.save()
    assert order(as_user(staff), [{"menu_item": burger.pk, "quantity": 1}], table=table.pk).status_code == 400


def test_dine_in_needs_a_table(as_user, staff, burger):
    assert order(as_user(staff), [{"menu_item": burger.pk, "quantity": 1}]).status_code == 400


def test_customer_orders_takeaway_for_themselves(as_user, customer, burger):
    res = order(as_user(customer), [{"menu_item": burger.pk, "quantity": 1}], order_type="takeaway")
    assert res.status_code == 201
    assert res.data["order"]["customer"] == customer.pk


def test_customer_cannot_order_dine_in(as_user, customer, table, burger):
    res = order(as_user(customer), [{"menu_item": burger.pk, "quantity": 1}], table=table.pk)
    assert res.status_code == 400


def test_status_lifecycle(as_user, staff, table, burger):
    client = as_user(staff)
    oid = order(client, [{"menu_item": burger.pk, "quantity": 1}], table=table.pk).data["order"]["id"]
    assert client.post(f"/api/orders/{oid}/status/", {"status": "completed"}).status_code == 400  # can't skip steps
    for step in ("preparing", "ready", "served", "completed"):
        assert client.post(f"/api/orders/{oid}/status/", {"status": step}).status_code == 200, step
    assert Order.objects.get(pk=oid).completed_at is not None


def test_cancel_returns_stock(as_user, staff, table, burger, beef):
    client = as_user(staff)
    oid = order(client, [{"menu_item": burger.pk, "quantity": 4}], table=table.pk).data["order"]["id"]
    assert client.post(f"/api/orders/{oid}/cancel/").status_code == 200
    beef.refresh_from_db()
    assert beef.quantity == Decimal("10")
    assert StockMovement.objects.filter(reason=StockMovement.Reason.ORDER_CANCELLED).count() == 2


def test_customer_cannot_cancel_once_kitchen_started(as_user, customer, staff, burger):
    oid = order(as_user(customer), [{"menu_item": burger.pk, "quantity": 1}], order_type="takeaway").data["order"]["id"]
    as_user(staff).post(f"/api/orders/{oid}/status/", {"status": "preparing"})
    assert as_user(customer).post(f"/api/orders/{oid}/cancel/").status_code == 403


def test_customers_only_see_their_orders(as_user, customer, staff, table, burger):
    order(as_user(staff), [{"menu_item": burger.pk, "quantity": 1}], table=table.pk)
    order(as_user(customer), [{"menu_item": burger.pk, "quantity": 1}], order_type="takeaway")
    assert as_user(customer).get("/api/orders/").data["count"] == 1
    assert as_user(staff).get("/api/orders/").data["count"] == 2
