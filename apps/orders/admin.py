from django.contrib import admin

from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    fields = ("menu_item", "quantity", "unit_price", "subtotal", "notes")
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    """Orders are created through the API, which also deducts stock.

    Creating them here would skip that logic, so the admin can view orders
    and edit notes, but not add new ones.
    """

    list_display = ("id", "order_type", "table", "customer", "status", "total_amount", "created_at")
    list_filter = ("status", "order_type", "created_at")
    search_fields = ("id", "customer__username", "notes")
    date_hierarchy = "created_at"
    inlines = (OrderItemInline,)
    readonly_fields = (
        "customer", "created_by", "table", "order_type", "status",
        "total_amount", "created_at", "updated_at", "completed_at",
    )

    def has_add_permission(self, request):
        return False
