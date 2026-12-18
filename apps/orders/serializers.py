from rest_framework import serializers

from apps.accounts.models import User
from apps.menu.models import MenuItem
from apps.tables.models import Table

from .models import Order, OrderItem


class OrderItemSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="menu_item.name", read_only=True)
    subtotal = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = OrderItem
        fields = ("menu_item", "name", "quantity", "unit_price", "subtotal", "notes")
        read_only_fields = ("unit_price",)


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    table_number = serializers.IntegerField(source="table.number", read_only=True, default=None)
    customer_name = serializers.CharField(source="customer.username", read_only=True, default=None)
    created_by_name = serializers.CharField(source="created_by.username", read_only=True, default=None)

    class Meta:
        model = Order
        fields = (
            "id", "order_type", "status", "table", "table_number", "customer", "customer_name",
            "created_by_name", "items", "total_amount", "notes", "created_at", "updated_at", "completed_at",
        )
        read_only_fields = fields


class OrderLineInputSerializer(serializers.Serializer):
    menu_item = serializers.PrimaryKeyRelatedField(queryset=MenuItem.objects.all())
    quantity = serializers.IntegerField(min_value=1, max_value=50)
    notes = serializers.CharField(max_length=255, required=False, allow_blank=True)


class OrderCreateSerializer(serializers.Serializer):
    order_type = serializers.ChoiceField(choices=Order.OrderType.choices, default=Order.OrderType.DINE_IN)
    table = serializers.PrimaryKeyRelatedField(queryset=Table.objects.all(), required=False, allow_null=True)
    customer = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), required=False, allow_null=True,
        help_text="Staff only. Leave empty for walk-in customers.",
    )
    items = OrderLineInputSerializer(many=True)
    notes = serializers.CharField(required=False, allow_blank=True)

    def validate_items(self, value):
        if not value:
            raise serializers.ValidationError("An order needs at least one item.")
        # Merge repeated dishes into one line ("2 burgers" + "1 burger" = "3 burgers") when notes match.
        merged = {}
        for line in value:
            key = (line["menu_item"].pk, line.get("notes", ""))
            if key in merged:
                merged[key]["quantity"] += line["quantity"]
            else:
                merged[key] = dict(line)
        return list(merged.values())

    def validate(self, attrs):
        user = self.context["request"].user
        if not user.is_staff_member:
            if attrs.get("customer") not in (None, user):
                raise serializers.ValidationError({"customer": "You can only place orders for yourself."})
            attrs["customer"] = user
            if attrs["order_type"] == Order.OrderType.DINE_IN:
                raise serializers.ValidationError(
                    {"order_type": "Dine-in orders are placed by your waiter. Choose takeaway or delivery."}
                )
        return attrs


class OrderStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Order.Status.choices)
