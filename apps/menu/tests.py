from decimal import Decimal

import pytest

from apps.menu.models import MenuItem

pytestmark = pytest.mark.django_db


def test_anyone_can_browse_menu(api, burger):
    res = api.get("/api/menu/items/")
    assert res.status_code == 200
    assert res.data["results"][0]["name"] == "Burger"


def test_customers_see_only_available_dishes_and_no_recipe(as_user, customer, burger, mains):
    MenuItem.objects.create(category=mains, name="Secret dish", price=Decimal("5"), is_available=False)
    res = as_user(customer).get("/api/menu/items/")
    assert [row["name"] for row in res.data["results"]] == ["Burger"]
    assert "recipe" not in res.data["results"][0]


def test_staff_see_hidden_dishes_and_recipes(as_user, staff, burger, mains):
    MenuItem.objects.create(category=mains, name="Secret dish", price=Decimal("5"), is_available=False)
    res = as_user(staff).get("/api/menu/items/")
    assert len(res.data["results"]) == 2
    burger_row = next(r for r in res.data["results"] if r["name"] == "Burger")
    assert {line["name"] for line in burger_row["recipe"]} == {"Beef", "Bun"}


def test_customer_cannot_create_dish(as_user, customer, mains):
    res = as_user(customer).post("/api/menu/items/", {"name": "X", "category": mains.pk, "price": "1"})
    assert res.status_code == 403


def test_manager_creates_dish_with_recipe(as_user, manager, mains, beef, bun):
    payload = {
        "name": "Double",
        "category": mains.pk,
        "price": "12.50",
        "recipe": [{"inventory_item": beef.pk, "quantity": "2"}, {"inventory_item": bun.pk, "quantity": "1"}],
    }
    res = as_user(manager).post("/api/menu/items/", payload, format="json")
    assert res.status_code == 201, res.data
    dish = MenuItem.objects.get(name="Double")
    assert dish.required_stock(3) == {beef.pk: Decimal("6"), bun.pk: Decimal("3")}


def test_recipe_rejects_duplicate_ingredient(as_user, manager, mains, beef):
    payload = {
        "name": "Bad",
        "category": mains.pk,
        "price": "5",
        "recipe": [{"inventory_item": beef.pk, "quantity": "1"}, {"inventory_item": beef.pk, "quantity": "2"}],
    }
    assert as_user(manager).post("/api/menu/items/", payload, format="json").status_code == 400


def test_filter_and_search(api, burger, mains):
    MenuItem.objects.create(category=mains, name="Salad", price=Decimal("4"))
    assert [r["name"] for r in api.get("/api/menu/items/?max_price=5").data["results"]] == ["Salad"]
    assert [r["name"] for r in api.get("/api/menu/items/?search=burg").data["results"]] == ["Burger"]
    assert [r["name"] for r in api.get("/api/menu/items/?ordering=-price").data["results"]] == ["Burger", "Salad"]


def test_out_of_stock_flag(api, burger, beef):
    beef.quantity = Decimal("0")
    beef.save()
    assert api.get(f"/api/menu/items/{burger.pk}/").data["in_stock"] is False
