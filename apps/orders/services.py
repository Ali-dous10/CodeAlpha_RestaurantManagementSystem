"""Order processing: placing orders and moving them through their lifecycle.

Stock is deducted when an order is placed (the kitchen starts using
ingredients right away) and returned if the order is cancelled.
"""

import logging
from collections import defaultdict
from decimal import Decimal

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.inventory.models import InventoryItem, StockMovement
from apps.inventory.services import adjust_stock, consume_stock
from apps.menu.models import MenuItem

from .models import Order, OrderItem

logger = logging.getLogger(__name__)


@transaction.atomic
def place_order(*, created_by, items, customer=None, table=None, order_type=Order.OrderType.DINE_IN, notes=""):
    """Create an order, deduct the ingredients it needs, and compute its total.

    `items` is a list of {"menu_item": MenuItem, "quantity": int, "notes": str}.
    Everything happens in one transaction: if any ingredient is short,
    nothing is saved and nothing is deducted.
    Returns (order, low_stock_alerts).
    """
    if order_type == Order.OrderType.DINE_IN and table is None:
        raise ValidationError({"table": "A table is required for dine-in orders."})
    if table is not None and not table.is_active:
        raise ValidationError({"table": f"Table {table.number} is not in service."})

    menu_ids = [line["menu_item"].pk for line in items]
    dishes = {
        d.pk: d for d in MenuItem.objects.filter(pk__in=menu_ids).prefetch_related("recipe")
    }
    unavailable = [d.name for d in dishes.values() if not d.is_available]
    if unavailable:
        raise ValidationError({"items": f"Not on the menu right now: {', '.join(sorted(unavailable))}."})

    order = Order.objects.create(
        customer=customer, created_by=created_by, table=table, order_type=order_type, notes=notes
    )

    needs: dict[int, Decimal] = defaultdict(Decimal)
    lines = []
    for line in items:
        dish = dishes[line["menu_item"].pk]
        lines.append(
            OrderItem(order=order, menu_item=dish, quantity=line["quantity"], unit_price=dish.price,
                      notes=line.get("notes", ""))
        )
        for ingredient_id, amount in dish.required_stock(line["quantity"]).items():
            needs[ingredient_id] += amount
    OrderItem.objects.bulk_create(lines)

    consume_stock(dict(needs), user=created_by, order=order)

    order.recalculate_total()
    order.save(update_fields=["total_amount"])

    alerts = list(
        InventoryItem.objects.filter(pk__in=needs, quantity__lte=F("reorder_level")).values_list("name", flat=True)
    )
    if alerts:
        logger.warning("Low stock after order #%s: %s", order.pk, ", ".join(alerts))
    return order, alerts


@transaction.atomic
def change_status(order, new_status, *, user):
    """Move an order to a new status, enforcing the allowed lifecycle."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if not order.can_transition_to(new_status):
        raise ValidationError(
            {"status": f"Cannot change an order from '{order.status}' to '{new_status}'."}
        )
    if new_status == Order.Status.CANCELLED:
        _return_stock(order, user)
    order.status = new_status
    if new_status == Order.Status.COMPLETED:
        order.completed_at = timezone.now()
    order.save(update_fields=["status", "completed_at", "updated_at"])
    return order


def _return_stock(order, user):
    """Put back exactly what this order took, using the audit log as the source of truth."""
    for movement in order.stock_movements.filter(reason=StockMovement.Reason.ORDER):
        adjust_stock(
            movement.item_id, -movement.change, StockMovement.Reason.ORDER_CANCELLED,
            user=user, order=order, note=f"Order #{order.pk} cancelled",
        )
