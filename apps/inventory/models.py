from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class InventoryItem(models.Model):
    """A raw ingredient or supply kept in stock (e.g. "Beef patty", "Tomato")."""

    class Unit(models.TextChoices):
        GRAM = "g", "Gram"
        KILOGRAM = "kg", "Kilogram"
        MILLILITER = "ml", "Milliliter"
        LITER = "l", "Liter"
        PIECE = "pcs", "Piece"

    name = models.CharField(max_length=100, unique=True)
    unit = models.CharField(max_length=5, choices=Unit.choices, default=Unit.PIECE)
    quantity = models.DecimalField(
        max_digits=12, decimal_places=3, default=Decimal("0"), validators=[MinValueValidator(Decimal("0"))]
    )
    reorder_level = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))],
        help_text="A low-stock alert is raised when quantity falls to or below this level.",
    )
    # 4 decimals because ingredients are often priced per gram or ml (e.g. 0.0030).
    cost_per_unit = models.DecimalField(
        max_digits=12, decimal_places=4, default=Decimal("0"), validators=[MinValueValidator(Decimal("0"))]
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            # Last line of defence: the database itself refuses negative stock.
            models.CheckConstraint(condition=models.Q(quantity__gte=0), name="inventory_quantity_non_negative"),
        ]

    @property
    def is_low_stock(self) -> bool:
        return self.quantity <= self.reorder_level

    def __str__(self) -> str:
        return f"{self.name} ({self.quantity} {self.unit})"


class StockMovement(models.Model):
    """Audit log: every change to stock is recorded, so quantities can always be explained."""

    class Reason(models.TextChoices):
        ORDER = "order", "Used by order"
        ORDER_CANCELLED = "order_cancelled", "Returned from cancelled order"
        RESTOCK = "restock", "Restock / purchase"
        ADJUSTMENT = "adjustment", "Manual adjustment"
        WASTE = "waste", "Waste / spoilage"

    item = models.ForeignKey(InventoryItem, on_delete=models.CASCADE, related_name="movements")
    change = models.DecimalField(max_digits=12, decimal_places=3, help_text="Positive adds stock, negative removes it.")
    quantity_after = models.DecimalField(max_digits=12, decimal_places=3)
    reason = models.CharField(max_length=20, choices=Reason.choices)
    order = models.ForeignKey(
        "orders.Order", on_delete=models.SET_NULL, null=True, blank=True, related_name="stock_movements"
    )
    note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        sign = "+" if self.change >= 0 else ""
        return f"{self.item.name}: {sign}{self.change} ({self.get_reason_display()})"
