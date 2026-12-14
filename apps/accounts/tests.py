import pytest

from apps.accounts.models import User

pytestmark = pytest.mark.django_db


def test_register_always_creates_customer(api):
    res = api.post(
        "/api/auth/register/",
        {"username": "newbie", "email": "n@x.io", "password": "Very-str0ng-pass", "role": "manager"},
    )
    assert res.status_code == 201
    assert User.objects.get(username="newbie").role == User.Role.CUSTOMER  # "role" was ignored


def test_register_rejects_weak_password(api):
    res = api.post("/api/auth/register/", {"username": "weak", "email": "w@x.io", "password": "123"})
    assert res.status_code == 400
    assert "password" in str(res.data).lower()


def test_register_rejects_duplicate_email(api, customer):
    customer.email = "taken@x.io"
    customer.save()
    res = api.post("/api/auth/register/", {"username": "other", "email": "TAKEN@x.io", "password": "Very-str0ng-pass"})
    assert res.status_code == 400


def test_login_returns_tokens_that_work(api, customer):
    res = api.post("/api/auth/login/", {"username": "cust", "password": "Str0ng-pass!"})
    assert res.status_code == 200
    assert {"access", "refresh"} <= res.data.keys()

    api.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")
    me = api.get("/api/auth/me/")
    assert me.status_code == 200
    assert me.data["username"] == "cust"


def test_me_requires_login(api):
    assert api.get("/api/auth/me/").status_code == 401


def test_user_cannot_change_own_role(as_user, customer):
    res = as_user(customer).patch("/api/auth/me/", {"role": "admin"})
    assert res.status_code == 200
    customer.refresh_from_db()
    assert customer.role == User.Role.CUSTOMER


def test_only_managers_manage_users(as_user, staff, manager):
    assert as_user(staff).get("/api/users/").status_code == 403
    assert as_user(manager).get("/api/users/").status_code == 200


def test_manager_cannot_grant_admin(as_user, manager):
    res = as_user(manager).post(
        "/api/users/", {"username": "sneaky", "password": "Very-str0ng-pass", "role": "admin"}
    )
    assert res.status_code == 400


def test_login_is_rate_limited(api, customer):
    # 10 attempts per minute are allowed; the 11th is refused, which slows down password guessing.
    for _ in range(10):
        api.post("/api/auth/login/", {"username": "cust", "password": "wrong"})
    assert api.post("/api/auth/login/", {"username": "cust", "password": "wrong"}).status_code == 429
