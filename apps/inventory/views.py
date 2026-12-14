import django_filters
from django.db import transaction
from django.db.models import F
from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import IsManager, IsStaffMember, StaffReadManagerWrite

from .models import InventoryItem, StockMovement
from .serializers import AdjustSerializer, InventoryItemSerializer, RestockSerializer, StockMovementSerializer
from .services import adjust_stock


class InventoryFilter(django_filters.FilterSet):
    low_stock = django_filters.BooleanFilter(method="filter_low_stock", label="Low stock only")

    class Meta:
        model = InventoryItem
        fields = ("unit",)

    def filter_low_stock(self, queryset, name, value):
        condition = {"quantity__lte": F("reorder_level")}
        return queryset.filter(**condition) if value else queryset.exclude(**condition)


class InventoryItemViewSet(viewsets.ModelViewSet):
    """Ingredients and supplies. Staff can view; managers can create, edit and restock."""

    queryset = InventoryItem.objects.all()
    serializer_class = InventoryItemSerializer
    permission_classes = [StaffReadManagerWrite]
    filterset_class = InventoryFilter
    search_fields = ("name",)
    ordering_fields = ("name", "quantity", "updated_at")

    @transaction.atomic
    def perform_create(self, serializer):
        initial = serializer.validated_data.pop("quantity", 0)
        item = serializer.save(quantity=0)
        if initial:
            adjust_stock(item.pk, initial, StockMovement.Reason.RESTOCK, user=self.request.user, note="Initial stock")
            item.refresh_from_db()

    @extend_schema(request=RestockSerializer, responses=InventoryItemSerializer)
    @action(detail=True, methods=["post"], permission_classes=[IsManager])
    def restock(self, request, pk=None):
        """Add stock after a delivery."""
        data = RestockSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        item = adjust_stock(
            self.get_object().pk,
            data.validated_data["quantity"],
            StockMovement.Reason.RESTOCK,
            user=request.user,
            note=data.validated_data.get("note", ""),
        )
        return Response(InventoryItemSerializer(item).data)

    @extend_schema(request=AdjustSerializer, responses=InventoryItemSerializer)
    @action(detail=True, methods=["post"], permission_classes=[IsManager])
    def adjust(self, request, pk=None):
        """Correct stock after a count, or record waste."""
        data = AdjustSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        item = adjust_stock(
            self.get_object().pk,
            data.validated_data["change"],
            data.validated_data["reason"],
            user=request.user,
            note=data.validated_data.get("note", ""),
        )
        return Response(InventoryItemSerializer(item).data)


class StockMovementViewSet(viewsets.ReadOnlyModelViewSet):
    """The stock audit log: who changed what, when and why."""

    queryset = StockMovement.objects.select_related("item", "created_by")
    serializer_class = StockMovementSerializer
    permission_classes = [IsStaffMember]
    filterset_fields = ("item", "reason", "order")
    ordering_fields = ("created_at",)
