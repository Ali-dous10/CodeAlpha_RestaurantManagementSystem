from decimal import Decimal

from rest_framework import serializers

from .models import InventoryItem, StockMovement


class InventoryItemSerializer(serializers.ModelSerializer):
    is_low_stock = serializers.BooleanField(read_only=True)

    class Meta:
        model = InventoryItem
        fields = ("id", "name", "unit", "quantity", "reorder_level", "cost_per_unit", "is_low_stock", "updated_at")
        # Quantity is changed only through /restock/ and /adjust/ so that every
        # change is logged. It can be set once, when the item is created.
        read_only_fields = ("updated_at",)

    def get_fields(self):
        fields = super().get_fields()
        if self.instance is not None:
            fields["quantity"].read_only = True
        return fields


class RestockSerializer(serializers.Serializer):
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"))
    note = serializers.CharField(max_length=255, required=False, allow_blank=True)


class AdjustSerializer(serializers.Serializer):
    REASONS = (StockMovement.Reason.ADJUSTMENT, StockMovement.Reason.WASTE)

    change = serializers.DecimalField(
        max_digits=12, decimal_places=3, help_text="Positive adds stock, negative removes it."
    )
    reason = serializers.ChoiceField(choices=[(r.value, r.label) for r in REASONS])
    note = serializers.CharField(max_length=255, required=False, allow_blank=True)

    def validate_change(self, value):
        if value == 0:
            raise serializers.ValidationError("Change cannot be zero.")
        return value


class StockMovementSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source="item.name", read_only=True)
    created_by = serializers.StringRelatedField()

    class Meta:
        model = StockMovement
        fields = ("id", "item", "item_name", "change", "quantity_after", "reason", "order", "note", "created_by", "created_at")
