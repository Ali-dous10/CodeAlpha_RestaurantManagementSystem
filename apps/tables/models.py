from datetime import timedelta

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Table(models.Model):
    class Location(models.TextChoices):
        INDOOR = "indoor", "Indoor"
        OUTDOOR = "outdoor", "Outdoor"
        TERRACE = "terrace", "Terrace"
        PRIVATE = "private", "Private room"

    number = models.PositiveSmallIntegerField(unique=True)
    capacity = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    location = models.CharField(max_length=10, choices=Location.choices, default=Location.INDOOR)
    is_active = models.BooleanField(default=True, help_text="Inactive tables cannot be reserved.")

    class Meta:
        ordering = ["number"]

    def __str__(self) -> str:
        return f"Table {self.number} ({self.capacity} seats, {self.get_location_display()})"


def default_duration() -> int:
    return settings.RESERVATION_DURATION_MINUTES


class Reservation(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        SEATED = "seated", "Seated"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        NO_SHOW = "no_show", "No-show"

    # Reservations in these states block the table; the others free it up.
    ACTIVE_STATUSES = (Status.PENDING, Status.CONFIRMED, Status.SEATED)
    MAX_DURATION_MINUTES = 8 * 60

    ALLOWED_TRANSITIONS = {
        Status.PENDING: {Status.CONFIRMED, Status.CANCELLED},
        Status.CONFIRMED: {Status.SEATED, Status.CANCELLED, Status.NO_SHOW},
        Status.SEATED: {Status.COMPLETED},
        Status.COMPLETED: set(),
        Status.CANCELLED: set(),
        Status.NO_SHOW: set(),
    }

    table = models.ForeignKey(Table, on_delete=models.PROTECT, related_name="reservations")
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reservations")
    party_size = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    reserved_for = models.DateTimeField(help_text="Start time of the reservation.")
    duration_minutes = models.PositiveSmallIntegerField(
        default=default_duration, validators=[MinValueValidator(15), MaxValueValidator(MAX_DURATION_MINUTES)]
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    special_requests = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["reserved_for"]
        indexes = [models.Index(fields=["table", "reserved_for"])]

    def can_transition_to(self, new_status: str) -> bool:
        return new_status in self.ALLOWED_TRANSITIONS.get(self.status, set())

    @property
    def ends_at(self):
        return self.reserved_for + timedelta(minutes=self.duration_minutes)

    def __str__(self) -> str:
        return f"Table {self.table.number} for {self.party_size} at {self.reserved_for:%Y-%m-%d %H:%M}"
