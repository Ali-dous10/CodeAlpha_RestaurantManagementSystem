import django_filters
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import IsStaffMember

from .models import Order
from .serializers import OrderCreateSerializer, OrderSerializer, OrderStatusSerializer
from .services import change_status, place_order


class OrderFilter(django_filters.FilterSet):
    date = django_filters.DateFilter(field_name="created_at", lookup_expr="date")

    class Meta:
        model = Order
        fields = ("status", "order_type", "table", "date")


class OrderViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Orders. Staff place dine-in orders and run the kitchen flow; customers order takeaway or delivery."""

    permission_classes = [IsAuthenticated]
    filterset_class = OrderFilter
    ordering_fields = ("created_at", "total_amount")

    def get_queryset(self):
        qs = Order.objects.select_related("table", "customer", "created_by").prefetch_related("items__menu_item")
        if getattr(self, "swagger_fake_view", False):  # schema generation has no logged-in user
            return qs.none()
        user = self.request.user
        return qs if user.is_staff_member else qs.filter(customer=user)

    def get_serializer_class(self):
        return OrderCreateSerializer if self.action == "create" else OrderSerializer

    @extend_schema(
        request=OrderCreateSerializer,
        responses={201: inline_serializer("OrderCreated", {
            "order": OrderSerializer(), "low_stock_alerts": serializers.ListField(child=serializers.CharField()),
        })},
    )
    def create(self, request, *args, **kwargs):
        """Place an order. Ingredients are deducted from stock immediately; the order is refused if any are short."""
        data = OrderCreateSerializer(data=request.data, context={"request": request})
        data.is_valid(raise_exception=True)
        order, alerts = place_order(created_by=request.user, **data.validated_data)
        return Response(
            {"order": OrderSerializer(order).data, "low_stock_alerts": alerts}, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=OrderStatusSerializer, responses=OrderSerializer)
    @action(detail=True, methods=["post"], url_path="status", permission_classes=[IsStaffMember])
    def set_status(self, request, pk=None):
        """Staff: move the order along (pending → preparing → ready → served → completed)."""
        data = OrderStatusSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        order = change_status(self.get_object(), data.validated_data["status"], user=request.user)
        return Response(OrderSerializer(order).data)

    @extend_schema(request=None, responses=OrderSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """Cancel an order and return its ingredients to stock.

        Customers can cancel their own order only while it is still pending.
        """
        order = self.get_object()
        if not request.user.is_staff_member and order.status != Order.Status.PENDING:
            raise PermissionDenied("The kitchen has started this order; please ask a member of staff.")
        order = change_status(order, Order.Status.CANCELLED, user=request.user)
        return Response(OrderSerializer(order).data)
