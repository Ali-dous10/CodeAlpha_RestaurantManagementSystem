from datetime import timedelta

import pytest
from django.utils import timezone

from apps.tables.models import Reservation

pytestmark = pytest.mark.django_db


def tomorrow_at(hour):
    return (timezone.now() + timedelta(days=1)).replace(hour=hour, minute=0, second=0, microsecond=0)


def book(client, **data):
    data.setdefault("party_size", 2)
    data["reserved_for"] = data["reserved_for"].isoformat()
    return client.post("/api/reservations/", data, format="json")


def test_customer_books_a_table(as_user, customer, table):
    res = book(as_user(customer), table=table.pk, reserved_for=tomorrow_at(19))
    assert res.status_code == 201, res.data
    assert res.data["customer"] == customer.pk
    assert res.data["status"] == "pending"


def test_double_booking_is_refused(as_user, customer, staff, table):
    assert book(as_user(customer), table=table.pk, reserved_for=tomorrow_at(19)).status_code == 201
    # 20:00 overlaps the 19:00–21:00 slot.
    res = book(as_user(staff), table=table.pk, reserved_for=tomorrow_at(20), customer=customer.pk)
    assert res.status_code == 400
    assert "already booked" in str(res.data)


def test_back_to_back_bookings_are_allowed(as_user, customer, table):
    client = as_user(customer)
    assert book(client, table=table.pk, reserved_for=tomorrow_at(18)).status_code == 201
    assert book(client, table=table.pk, reserved_for=tomorrow_at(20)).status_code == 201  # starts as the first ends


def test_cancelled_booking_frees_the_table(as_user, customer, table):
    client = as_user(customer)
    first = book(client, table=table.pk, reserved_for=tomorrow_at(19)).data
    assert client.post(f"/api/reservations/{first['id']}/cancel/").status_code == 200
    assert book(client, table=table.pk, reserved_for=tomorrow_at(19)).status_code == 201


def test_party_too_big_for_table(as_user, customer, table):
    res = book(as_user(customer), table=table.pk, reserved_for=tomorrow_at(19), party_size=6)
    assert res.status_code == 400
    assert "seats at most 4" in str(res.data)


def test_past_reservation_refused(as_user, customer, table):
    res = book(as_user(customer), table=table.pk, reserved_for=timezone.now() - timedelta(hours=1))
    assert res.status_code == 400


def test_auto_assigns_smallest_free_table(as_user, customer, table, big_table):
    client = as_user(customer)
    first = book(client, reserved_for=tomorrow_at(19), party_size=3)
    assert first.data["table"] == table.pk  # the 4-seater, not the 8-seater
    second = book(client, reserved_for=tomorrow_at(19), party_size=3)
    assert second.data["table"] == big_table.pk  # the 4-seater is now taken
    third = book(client, reserved_for=tomorrow_at(19), party_size=3)
    assert third.status_code == 400  # nothing left


def test_availability_endpoint(api, as_user, customer, table, big_table):
    book(as_user(customer), table=table.pk, reserved_for=tomorrow_at(19))
    res = api.get("/api/tables/availability/", {"reserved_for": tomorrow_at(19).isoformat(), "party_size": 2})
    assert [t["number"] for t in res.data] == [2]


def test_customers_only_see_their_own(as_user, customer, manager, table, db):
    from apps.accounts.models import User

    other = User.objects.create_user(username="other", password="x")
    Reservation.objects.create(table=table, customer=other, party_size=2, reserved_for=tomorrow_at(12))
    book(as_user(customer), table=table.pk, reserved_for=tomorrow_at(19))
    assert as_user(customer).get("/api/reservations/").data["count"] == 1
    assert as_user(manager).get("/api/reservations/").data["count"] == 2


def test_customer_cannot_book_for_someone_else(as_user, customer, staff, table):
    res = book(as_user(customer), table=table.pk, reserved_for=tomorrow_at(19), customer=staff.pk)
    assert res.status_code == 400


def test_status_flow(as_user, customer, staff, table):
    rid = book(as_user(customer), table=table.pk, reserved_for=tomorrow_at(19)).data["id"]
    client = as_user(staff)
    # cannot seat a reservation that was never confirmed
    assert client.post(f"/api/reservations/{rid}/status/", {"status": "seated"}).status_code == 400
    assert client.post(f"/api/reservations/{rid}/status/", {"status": "confirmed"}).status_code == 200
    assert client.post(f"/api/reservations/{rid}/status/", {"status": "seated"}).status_code == 200


def test_customer_cannot_change_status(as_user, customer, table):
    rid = book(as_user(customer), table=table.pk, reserved_for=tomorrow_at(19)).data["id"]
    assert as_user(customer).post(f"/api/reservations/{rid}/status/", {"status": "confirmed"}).status_code == 403
