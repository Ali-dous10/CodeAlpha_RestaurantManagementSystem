"""Table availability rules."""

from datetime import timedelta

from .models import Reservation, Table


def overlapping_reservations(table, start, duration_minutes, exclude_id=None):
    """Active reservations on `table` whose time slot overlaps [start, start + duration).

    Two slots overlap when each one starts before the other one ends.
    The database narrows the search (no reservation lasts longer than
    MAX_DURATION_MINUTES), then the exact end time is checked in Python.
    This keeps the query portable across SQLite and PostgreSQL.
    """
    end = start + timedelta(minutes=duration_minutes)
    earliest_possible_start = start - timedelta(minutes=Reservation.MAX_DURATION_MINUTES)
    qs = Reservation.objects.filter(
        table=table,
        status__in=Reservation.ACTIVE_STATUSES,
        reserved_for__lt=end,
        reserved_for__gt=earliest_possible_start,
    )
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    return [r for r in qs if r.ends_at > start]


def available_tables(start, party_size, duration_minutes):
    """Active tables big enough for the party with no overlapping reservation, smallest first."""
    candidates = Table.objects.filter(is_active=True, capacity__gte=party_size).order_by("capacity", "number")
    return [t for t in candidates if not overlapping_reservations(t, start, duration_minutes)]
