"""Fill the database with realistic demo data.

Usage:  python manage.py seed_data
Safe to run more than once: existing records are reused, not duplicated.
"""

import random
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.inventory.models import InventoryItem
from apps.menu.models import Category, MenuItem, RecipeIngredient
from apps.tables.models import Table

DEMO_PASSWORD = "Demo@12345"

USERS = [
    # username, role, is_superuser
    ("admin", User.Role.ADMIN, True),
    ("manager", User.Role.MANAGER, False),
    ("waiter", User.Role.STAFF, False),
    ("customer", User.Role.CUSTOMER, False),
]

# name: (unit, quantity, reorder_level, cost_per_unit)
INVENTORY = {
    "Beef patty": ("pcs", 40, 10, "1.80"),
    "Chicken breast": ("g", 8000, 1500, "0.01"),
    "Burger bun": ("pcs", 50, 12, "0.30"),
    "Cheddar slice": ("pcs", 60, 15, "0.20"),
    "Lettuce": ("g", 3000, 500, "0.004"),
    "Tomato": ("g", 4000, 600, "0.003"),
    "Potato": ("g", 15000, 3000, "0.002"),
    "Pasta": ("g", 6000, 1000, "0.003"),
    "Cream": ("ml", 4000, 800, "0.004"),
    "Parmesan": ("g", 1500, 300, "0.02"),
    "Rice": ("g", 10000, 2000, "0.002"),
    "Orange": ("pcs", 60, 15, "0.25"),
    "Coffee beans": ("g", 2000, 400, "0.02"),
    "Milk": ("ml", 8000, 1500, "0.001"),
    "Chocolate": ("g", 1500, 300, "0.015"),
}

CATEGORIES = ["Starters", "Main Courses", "Desserts", "Drinks"]

# name: (category, price, prep minutes, description, {ingredient: quantity per portion})
MENU = {
    "French Fries": ("Starters", "3.50", 8, "Crispy golden fries.", {"Potato": 250}),
    "Garden Salad": ("Starters", "4.50", 5, "Fresh lettuce and tomato.", {"Lettuce": 120, "Tomato": 100}),
    "Classic Burger": (
        "Main Courses", "9.90", 15, "Beef patty, cheddar, lettuce and tomato.",
        {"Beef patty": 1, "Burger bun": 1, "Cheddar slice": 1, "Lettuce": 30, "Tomato": 40},
    ),
    "Double Cheeseburger": (
        "Main Courses", "12.90", 18, "Two beef patties, double cheddar.",
        {"Beef patty": 2, "Burger bun": 1, "Cheddar slice": 2},
    ),
    "Grilled Chicken & Rice": (
        "Main Courses", "11.50", 20, "Grilled chicken breast on rice.",
        {"Chicken breast": 220, "Rice": 180, "Tomato": 50},
    ),
    "Creamy Alfredo Pasta": (
        "Main Courses", "10.90", 15, "Pasta in parmesan cream sauce.",
        {"Pasta": 160, "Cream": 120, "Parmesan": 30},
    ),
    "Chocolate Lava Cake": ("Desserts", "5.90", 12, "Warm cake with a molten centre.", {"Chocolate": 80, "Milk": 50}),
    "Fresh Orange Juice": ("Drinks", "3.20", 3, "Squeezed to order.", {"Orange": 3}),
    "Cappuccino": ("Drinks", "2.80", 4, "Espresso with steamed milk.", {"Coffee beans": 18, "Milk": 150}),
}

# number: (capacity, location)
TABLES = {
    1: (2, Table.Location.INDOOR),
    2: (2, Table.Location.INDOOR),
    3: (4, Table.Location.INDOOR),
    4: (4, Table.Location.INDOOR),
    5: (6, Table.Location.INDOOR),
    6: (4, Table.Location.OUTDOOR),
    7: (4, Table.Location.TERRACE),
    8: (10, Table.Location.PRIVATE),
}


class Command(BaseCommand):
    help = "Seed the database with demo users, inventory, menu and tables."

    def add_arguments(self, parser):
        parser.add_argument(
            "--with-orders", action="store_true", help="Also create a week of completed orders, for the reports."
        )

    @transaction.atomic
    def handle(self, *args, **options):
        for username, role, is_superuser in USERS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    "role": role,
                    "email": f"{username}@restaurant.local",
                    "is_superuser": is_superuser,
                    "is_staff": role in (User.Role.ADMIN, User.Role.MANAGER),
                },
            )
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save()

        stock = {}
        for name, (unit, qty, reorder, cost) in INVENTORY.items():
            stock[name], _ = InventoryItem.objects.get_or_create(
                name=name,
                defaults={
                    "unit": unit,
                    "quantity": Decimal(qty),
                    "reorder_level": Decimal(reorder),
                    "cost_per_unit": Decimal(cost),
                },
            )

        categories = {}
        for order, name in enumerate(CATEGORIES):
            categories[name], _ = Category.objects.get_or_create(name=name, defaults={"display_order": order})

        for name, (category, price, prep, description, recipe) in MENU.items():
            item, _ = MenuItem.objects.get_or_create(
                name=name,
                defaults={
                    "category": categories[category],
                    "price": Decimal(price),
                    "preparation_time_minutes": prep,
                    "description": description,
                },
            )
            for ingredient, amount in recipe.items():
                RecipeIngredient.objects.get_or_create(
                    menu_item=item, inventory_item=stock[ingredient], defaults={"quantity": Decimal(amount)}
                )

        for number, (capacity, location) in TABLES.items():
            Table.objects.get_or_create(number=number, defaults={"capacity": capacity, "location": location})

        if options["with_orders"]:
            self._create_order_history()

        self.stdout.write(self.style.SUCCESS("Demo data ready."))
        self.stdout.write(f"Log in with any of: {', '.join(u[0] for u in USERS)} / password: {DEMO_PASSWORD}")

    def _create_order_history(self):
        """A week of orders placed through the real order service, so stock is deducted too."""
        from apps.inventory.services import adjust_stock
        from apps.inventory.models import StockMovement
        from apps.orders.models import Order
        from apps.orders.services import change_status, place_order

        if Order.objects.exists():
            self.stdout.write("Orders already exist; skipping order history.")
            return

        rng = random.Random(42)  # same "random" data on every machine
        waiter = User.objects.get(username="waiter")
        manager = User.objects.get(username="manager")
        dishes = list(MenuItem.objects.all())
        tables = list(Table.objects.all())
        now = timezone.now()

        # Make sure the kitchen has enough for a busy week.
        for item in InventoryItem.objects.all():
            adjust_stock(item.pk, item.quantity * 4, StockMovement.Reason.RESTOCK, user=manager, note="Weekly delivery")

        for days_ago in range(6, -1, -1):
            for _ in range(rng.randint(6, 12)):
                lines = [{"menu_item": d, "quantity": rng.randint(1, 3)} for d in rng.sample(dishes, rng.randint(1, 3))]
                order_type = rng.choice([Order.OrderType.DINE_IN] * 3 + [Order.OrderType.TAKEAWAY])
                order, _ = place_order(
                    created_by=waiter, items=lines, order_type=order_type,
                    table=rng.choice(tables) if order_type == Order.OrderType.DINE_IN else None,
                )
                if days_ago == 0 and rng.random() < 0.3:
                    continue  # leave some of today's orders open for the dashboard
                for step in ("preparing", "ready", "completed"):
                    change_status(order, step, user=waiter)
                when = now - timedelta(days=days_ago, hours=rng.randint(0, 8))
                Order.objects.filter(pk=order.pk).update(created_at=when, completed_at=when)
        self.stdout.write(f"Created {Order.objects.count()} orders over the last 7 days.")
