import django_filters
from django.conf import settings
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import IsStaffMember, ReadOnlyOrManager

from .models import Reservation, Table
from .serializers import (
    AvailabilityQuerySerializer,
    ReservationSerializer,
    ReservationStatusSerializer,
    TableSerializer,
)
from .services import available_tables


class TableViewSet(viewsets.ModelViewSet):
    """Restaurant tables. Anyone can view them and check availability; managers edit them."""

    queryset = Table.objects.all()
    serializer_class = TableSerializer
    permission_classes = [ReadOnlyOrManager]
    filterset_fields = ("location", "is_active")
    ordering_fields = ("number", "capacity")

    @extend_schema(
        parameters=[
            OpenApiParameter("reserved_for", str, description="ISO date-time, e.g. 2026-12-24T19:30:00Z", required=True),
            OpenApiParameter("party_size", int, required=True),
            OpenApiParameter("duration_minutes", int, required=False),
        ],
        responses=TableSerializer(many=True),
    )
    @action(detail=False, methods=["get"], permission_classes=[AllowAny])
    def availability(self, request):
        """Tables that are free for a party at a given time, smallest suitable table first."""
        query = AvailabilityQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        data = query.validated_data
        tables = available_tables(
            data["reserved_for"],
            data["party_size"],
            data.get("duration_minutes", settings.RESERVATION_DURATION_MINUTES),
        )
        return Response(TableSerializer(tables, many=True).data)


class ReservationFilter(django_filters.FilterSet):
    date = django_filters.DateFilter(field_name="reserved_for", lookup_expr="date")

    class Meta:
        model = Reservation
        fields = ("status", "table", "date")


class ReservationViewSet(
    mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    """Table reservations. Customers manage their own; staff see and manage all of them."""

    serializer_class = ReservationSerializer
    permission_classes = [IsAuthenticated]
    filterset_class = ReservationFilter
    ordering_fields = ("reserved_for", "created_at")

    def get_queryset(self):
        qs = Reservation.objects.select_related("table", "customer")
        if getattr(self, "swagger_fake_view", False):  # schema generation has no logged-in user
            return qs.none()
        user = self.request.user
        return qs if user.is_staff_member else qs.filter(customer=user)

    def _move_to(self, reservation, new_status):
        if not reservation.can_transition_to(new_status):
            raise ValidationError(
                {"status": f"Cannot change a {reservation.get_status_display().lower()} reservation to {new_status}."}
            )
        reservation.status = new_status
        reservation.save(update_fields=["status"])
        return Response(ReservationSerializer(reservation, context={"request": self.request}).data)

    @extend_schema(request=None, responses=ReservationSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """Cancel a reservation. Customers can cancel their own; staff can cancel any."""
        return self._move_to(self.get_object(), Reservation.Status.CANCELLED)

    @extend_schema(request=ReservationStatusSerializer, responses=ReservationSerializer)
    @action(detail=True, methods=["post"], permission_classes=[IsStaffMember])
    def status(self, request, pk=None):
        """Staff: confirm, seat, complete or mark a reservation as no-show."""
        data = ReservationStatusSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        return self._move_to(self.get_object(), data.validated_data["status"])
