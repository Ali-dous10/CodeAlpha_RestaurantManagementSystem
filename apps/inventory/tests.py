from decimal import Decimal

import pytest

from apps.inventory.models import InventoryItem, StockMovement
from apps.inventory.services import InsufficientStockError, consume_stock

pytestmark = pytest.mark.django_db


def test_customers_cannot_see_inventory(as_user, customer, beef):
    assert as_user(customer).get("/api/inventory/").status_code == 403


def test_staff_can_view_but_not_restock(as_user, staff, beef):
    client = as_user(staff)
    assert client.get("/api/inventory/").status_code == 200
    assert client.post(f"/api/inventory/{beef.pk}/restock/", {"quantity": "5"}).status_code == 403


def test_restock_adds_stock_and_logs_movement(as_user, manager, beef):
    res = as_user(manager).post(f"/api/inventory/{beef.pk}/restock/", {"quantity": "5", "note": "Delivery"})
    assert res.status_code == 200
    assert Decimal(res.data["quantity"]) == Decimal("15")
    movement = StockMovement.objects.get(item=beef)
    assert movement.change == Decimal("5")
    assert movement.reason == StockMovement.Reason.RESTOCK
    assert movement.created_by == manager


def test_adjust_cannot_go_below_zero(as_user, manager, beef):
    res = as_user(manager).post(f"/api/inventory/{beef.pk}/adjust/", {"change": "-50", "reason": "waste"})
    assert res.status_code == 400
    beef.refresh_from_db()
    assert beef.quantity == Decimal("10")  # unchanged
    assert not StockMovement.objects.exists()


def test_quantity_cannot_be_edited_directly(as_user, manager, beef):
    res = as_user(manager).patch(f"/api/inventory/{beef.pk}/", {"quantity": "999"})
    assert res.status_code == 200
    beef.refresh_from_db()
    assert beef.quantity == Decimal("10")


def test_creating_item_logs_initial_stock(as_user, manager):
    res = as_user(manager).post("/api/inventory/", {"name": "Salt", "unit": "g", "quantity": "500"})
    assert res.status_code == 201
    salt = InventoryItem.objects.get(name="Salt")
    assert salt.quantity == Decimal("500")
    assert salt.movements.get().reason == StockMovement.Reason.RESTOCK


def test_low_stock_filter(as_user, staff, beef, bun):
    bun.quantity = Decimal("2")
    bun.save()
    res = as_user(staff).get("/api/inventory/?low_stock=true")
    assert [row["name"] for row in res.data["results"]] == ["Bun"]


def test_consume_stock_is_all_or_nothing(beef, bun):
    with pytest.raises(InsufficientStockError):
        consume_stock({beef.pk: Decimal("2"), bun.pk: Decimal("99")})
    beef.refresh_from_db()
    assert beef.quantity == Decimal("10")  # beef was not taken even though there was enough
