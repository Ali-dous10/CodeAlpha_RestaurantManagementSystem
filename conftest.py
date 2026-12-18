"""Shared pytest fixtures."""

from decimal import Decimal

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.inventory.models import InventoryItem
from apps.menu.models import Category, MenuItem, RecipeIngredient


@pytest.fixture(autouse=True)
def _clear_cache():
    # Throttle counters live in the cache; start every test fresh.
    cache.clear()


def _make_user(username, role):
    return User.objects.create_user(username=username, password="Str0ng-pass!", role=role)


@pytest.fixture
def customer(db):
    return _make_user("cust", User.Role.CUSTOMER)


@pytest.fixture
def staff(db):
    return _make_user("waiter", User.Role.STAFF)


@pytest.fixture
def manager(db):
    return _make_user("boss", User.Role.MANAGER)


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def as_user(api):
    """`as_user(user)` returns an API client logged in as that user."""

    def _login(user):
        api.force_authenticate(user)
        return api

    return _login


@pytest.fixture
def beef(db):
    return InventoryItem.objects.create(name="Beef", unit="pcs", quantity=Decimal("10"), reorder_level=Decimal("3"))


@pytest.fixture
def bun(db):
    return InventoryItem.objects.create(name="Bun", unit="pcs", quantity=Decimal("10"), reorder_level=Decimal("3"))


@pytest.fixture
def mains(db):
    return Category.objects.create(name="Mains")


@pytest.fixture
def burger(mains, beef, bun):
    item = MenuItem.objects.create(category=mains, name="Burger", price=Decimal("9.90"))
    RecipeIngredient.objects.create(menu_item=item, inventory_item=beef, quantity=Decimal("1"))
    RecipeIngredient.objects.create(menu_item=item, inventory_item=bun, quantity=Decimal("1"))
    return item


@pytest.fixture
def table(db):
    from apps.tables.models import Table

    return Table.objects.create(number=1, capacity=4)


@pytest.fixture
def big_table(db):
    from apps.tables.models import Table

    return Table.objects.create(number=2, capacity=8)
