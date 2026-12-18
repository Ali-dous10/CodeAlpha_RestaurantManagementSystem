from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from apps.accounts.models import User

from .models import Reservation, Table
from .services import available_tables, overlapping_reservations


class TableSerializer(serializers.ModelSerializer):
    class Meta:
        model = Table
        fields = ("id", "number", "capacity", "location", "is_active")


class AvailabilityQuerySerializer(serializers.Serializer):
    reserved_for = serializers.DateTimeField()
    party_size = serializers.IntegerField(min_value=1)
    duration_minutes = serializers.IntegerField(
        min_value=15, max_value=Reservation.MAX_DURATION_MINUTES, required=False
    )


class ReservationSerializer(serializers.ModelSerializer):
    table = serializers.PrimaryKeyRelatedField(
        queryset=Table.objects.all(), required=False, help_text="Leave empty to get the best free table."
    )
    table_number = serializers.IntegerField(source="table.number", read_only=True)
    customer = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), required=False, help_text="Staff only: book on behalf of a customer."
    )
    customer_name = serializers.CharField(source="customer.username", read_only=True)
    ends_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Reservation
        fields = (
            "id", "table", "table_number", "customer", "customer_name", "party_size",
            "reserved_for", "duration_minutes", "ends_at", "status", "special_requests", "created_at",
        )
        read_only_fields = ("status", "created_at")

    def validate_reserved_for(self, value):
        if value <= timezone.now():
            raise serializers.ValidationError("Reservations must be in the future.")
        return value

    def validate(self, attrs):
        user = self.context["request"].user
        if "customer" in attrs and not user.is_staff_member:
            raise serializers.ValidationError({"customer": "Only staff can book for another customer."})
        table = attrs.get("table")
        if table is not None:
            if not table.is_active:
                raise serializers.ValidationError({"table": "This table is not available for booking."})
            if attrs["party_size"] > table.capacity:
                raise serializers.ValidationError(
                    {"party_size": f"Table {table.number} seats at most {table.capacity} people."}
                )
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        request = self.context["request"]
        validated_data.setdefault("customer", request.user)
        start = validated_data["reserved_for"]
        duration = validated_data.setdefault("duration_minutes", settings.RESERVATION_DURATION_MINUTES)

        table = validated_data.get("table")
        if table is None:
            free = available_tables(start, validated_data["party_size"], duration)
            if not free:
                raise serializers.ValidationError({"detail": "No table is free for this party at that time."})
            table = free[0]
        # Lock the table row so two simultaneous bookings cannot both pass the check below.
        table = Table.objects.select_for_update().get(pk=table.pk)
        if overlapping_reservations(table, start, duration):
            raise serializers.ValidationError({"table": f"Table {table.number} is already booked at that time."})
        validated_data["table"] = table
        return super().create(validated_data)


class ReservationStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Reservation.Status.choices)
