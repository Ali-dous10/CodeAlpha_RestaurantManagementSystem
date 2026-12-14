"""Every change to stock goes through these functions.

Keeping the rules in one place means the API, the admin and the order
processing all behave the same way, and every change is written to the
StockMovement audit log.
"""

from decimal import Decimal

from django.db import transaction
from rest_framework.exceptions import ValidationError

from .models import InventoryItem, StockMovement


class InsufficientStockError(ValidationError):
    """Raised when a change would take stock below zero. Returned to the client as HTTP 400."""


@transaction.atomic
def adjust_stock(item_id, change, reason, *, user=None, order=None, note="") -> InventoryItem:
    """Add (positive `change`) or remove (negative `change`) stock for one item.

    `select_for_update` locks the row until the transaction ends, so two
    requests changing the same item at the same moment are applied one after
    the other instead of overwriting each other.
    """
    change = Decimal(change)
    item = InventoryItem.objects.select_for_update().get(pk=item_id)
    new_quantity = item.quantity + change
    if new_quantity < 0:
        raise InsufficientStockError(
            {
                "detail": f"Not enough {item.name} in stock.",
                "item": item.name,
                "available": str(item.quantity),
                "requested": str(-change),
            }
        )
    item.quantity = new_quantity
    item.save(update_fields=["quantity", "updated_at"])
    StockMovement.objects.create(
        item=item,
        change=change,
        quantity_after=new_quantity,
        reason=reason,
        order=order,
        note=note,
        created_by=user,
    )
    return item


@transaction.atomic
def consume_stock(needs: dict[int, Decimal], *, user=None, order=None) -> None:
    """Remove several items at once, all or nothing.

    Items are locked in a fixed order (by id) so two orders needing the same
    ingredients can never wait on each other forever (a deadlock).
    If any one item is short, the whole transaction is rolled back.
    """
    shortages = []
    items = {i.pk: i for i in InventoryItem.objects.select_for_update().filter(pk__in=needs).order_by("pk")}
    for item_id, amount in needs.items():
        item = items[item_id]
        if item.quantity < amount:
            shortages.append({"item": item.name, "available": str(item.quantity), "required": str(amount)})
    if shortages:
        raise InsufficientStockError({"detail": "Not enough stock to prepare this order.", "shortages": shortages})
    for item_id in sorted(needs):
        adjust_stock(item_id, -needs[item_id], StockMovement.Reason.ORDER, user=user, order=order)
