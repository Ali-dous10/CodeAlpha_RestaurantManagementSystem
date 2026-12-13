from django.contrib import admin

from .models import InventoryItem, StockMovement


@admin.register(InventoryItem)
class InventoryItemAdmin(admin.ModelAdmin):
    list_display = ("name", "quantity", "unit", "reorder_level", "low_stock", "cost_per_unit", "updated_at")
    list_filter = ("unit",)
    search_fields = ("name",)

    @admin.display(boolean=True, description="Low stock")
    def low_stock(self, obj):
        return obj.is_low_stock


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("item", "change", "quantity_after", "reason", "order", "created_by", "created_at")
    list_filter = ("reason", "created_at")
    search_fields = ("item__name", "note")
    readonly_fields = [f.name for f in StockMovement._meta.fields]

    def has_add_permission(self, request):
        return False  # movements are created by the system, never by hand
