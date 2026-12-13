from collections import defaultdict
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models

from apps.inventory.models import InventoryItem


class Category(models.Model):
    name = models.CharField(max_length=60, unique=True)
    description = models.TextField(blank=True)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "name"]
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.name


class MenuItem(models.Model):
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="items")
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    is_available = models.BooleanField(default=True, help_text="Turn off to hide the dish from the menu.")
    preparation_time_minutes = models.PositiveSmallIntegerField(default=15)
    ingredients = models.ManyToManyField(InventoryItem, through="RecipeIngredient", related_name="menu_items")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category__display_order", "name"]

    def required_stock(self, quantity: int = 1) -> dict[int, Decimal]:
        """Inventory needed to prepare `quantity` portions: {inventory_item_id: amount}."""
        needs: dict[int, Decimal] = defaultdict(Decimal)
        for line in self.recipe.all():
            needs[line.inventory_item_id] += line.quantity * quantity
        return dict(needs)

    @property
    def in_stock(self) -> bool:
        """True when there is enough stock to prepare at least one portion."""
        return all(line.inventory_item.quantity >= line.quantity for line in self.recipe.all())

    def __str__(self) -> str:
        return f"{self.name} — {self.price}"


class RecipeIngredient(models.Model):
    """How much of an inventory item one portion of a dish uses (e.g. Burger → 150 g beef)."""

    menu_item = models.ForeignKey(MenuItem, on_delete=models.CASCADE, related_name="recipe")
    inventory_item = models.ForeignKey(InventoryItem, on_delete=models.PROTECT, related_name="used_in")
    quantity = models.DecimalField(max_digits=10, decimal_places=3, validators=[MinValueValidator(Decimal("0.001"))])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["menu_item", "inventory_item"], name="unique_ingredient_per_dish"),
        ]

    def __str__(self) -> str:
        return f"{self.menu_item.name}: {self.quantity} {self.inventory_item.unit} {self.inventory_item.name}"
