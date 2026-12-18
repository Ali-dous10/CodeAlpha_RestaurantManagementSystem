"""Read-only reporting queries. Revenue counts completed (paid) orders only."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Avg, Count, F, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.inventory.models import InventoryItem
from apps.orders.models import Order, OrderItem
from apps.tables.models import Reservation, Table


def money(value) -> str:
    """Format money like the rest of the API: a string with 2 decimals (floats lose cents)."""
    return str(Decimal(value or 0).quantize(Decimal("0.01")))


def _day_bounds(day: date):
    """Start and end of a calendar day in the restaurant's time zone."""
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(day, time.min), tz)
    return start, start + timedelta(days=1)


def daily_sales(day: date) -> dict:
    start, end = _day_bounds(day)
    completed = Order.objects.filter(status=Order.Status.COMPLETED, completed_at__gte=start, completed_at__lt=end)
    totals = completed.aggregate(revenue=Sum("total_amount"), orders=Count("id"), average=Avg("total_amount"))

    top_items = (
        OrderItem.objects.filter(order__in=completed)
        .values(name=F("menu_item__name"))
        .annotate(quantity_sold=Sum("quantity"), revenue=Sum(F("quantity") * F("unit_price")))
        .order_by("-quantity_sold", "name")[:5]
    )
    by_type = completed.values("order_type").annotate(orders=Count("id"), revenue=Sum("total_amount")).order_by("order_type")
    cancelled = Order.objects.filter(status=Order.Status.CANCELLED, updated_at__gte=start, updated_at__lt=end).count()

    return {
        "date": day.isoformat(),
        "completed_orders": totals["orders"],
        "revenue": money(totals["revenue"]),
        "average_order_value": money(totals["average"]),
        "cancelled_orders": cancelled,
        "by_order_type": [{**row, "revenue": money(row["revenue"])} for row in by_type],
        "top_items": [{**row, "revenue": money(row["revenue"])} for row in top_items],
    }


def sales_by_day(start_day: date, end_day: date) -> list[dict]:
    start, _ = _day_bounds(start_day)
    _, end = _day_bounds(end_day)
    rows = (
        Order.objects.filter(status=Order.Status.COMPLETED, completed_at__gte=start, completed_at__lt=end)
        .annotate(day=TruncDate("completed_at"))
        .values("day")
        .annotate(orders=Count("id"), revenue=Sum("total_amount"))
        .order_by("day")
    )
    found = {r["day"]: r for r in rows}
    # Include days with no sales so a chart has no gaps.
    result, day = [], start_day
    while day <= end_day:
        row = found.get(day)
        result.append({
            "date": day.isoformat(),
            "orders": row["orders"] if row else 0,
            "revenue": money(row["revenue"] if row else 0),
        })
        day += timedelta(days=1)
    return result


def low_stock() -> list[dict]:
    items = InventoryItem.objects.filter(quantity__lte=F("reorder_level")).order_by("name")
    return [
        {
            "id": i.pk, "name": i.name, "unit": i.unit, "quantity": str(i.quantity),
            "reorder_level": str(i.reorder_level),
            "suggested_order": str(max(i.reorder_level * 2 - i.quantity, Decimal("0"))),
        }
        for i in items
    ]


def dashboard() -> dict:
    """A live snapshot for the manager's screen."""
    now = timezone.now()
    today = timezone.localdate()
    active = [Order.Status.PENDING, Order.Status.PREPARING, Order.Status.READY, Order.Status.SERVED]
    open_orders = Order.objects.filter(status__in=active).values("status").annotate(count=Count("id"))
    start, end = _day_bounds(today)
    seated_now = Reservation.objects.filter(status=Reservation.Status.SEATED).count()
    today_res = Reservation.objects.filter(reserved_for__gte=start, reserved_for__lt=end).exclude(
        status__in=[Reservation.Status.CANCELLED]
    )
    sales = daily_sales(today)
    return {
        "generated_at": now,
        "revenue_today": sales["revenue"],
        "completed_orders_today": sales["completed_orders"],
        "open_orders": {row["status"]: row["count"] for row in open_orders},
        "reservations_today": today_res.count(),
        "tables_in_service": Table.objects.filter(is_active=True).count(),
        "tables_occupied_now": seated_now,
        "low_stock_items": len(low_stock()),
    }
