from django.contrib import admin

from .models import Category, MenuItem, RecipeIngredient


class RecipeIngredientInline(admin.TabularInline):
    model = RecipeIngredient
    extra = 1
    autocomplete_fields = ("inventory_item",)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "display_order")
    list_editable = ("display_order",)
    search_fields = ("name",)


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "price", "is_available", "in_stock", "preparation_time_minutes")
    list_filter = ("category", "is_available")
    list_editable = ("price", "is_available")
    search_fields = ("name", "description")
    inlines = (RecipeIngredientInline,)

    @admin.display(boolean=True, description="In stock")
    def in_stock(self, obj):
        return obj.in_stock
