from django.contrib import admin

from .models import Reservation, Table


@admin.register(Table)
class TableAdmin(admin.ModelAdmin):
    list_display = ("number", "capacity", "location", "is_active")
    list_filter = ("location", "is_active")
    list_editable = ("is_active",)


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ("id", "table", "customer", "party_size", "reserved_for", "status")
    list_filter = ("status", "table", "reserved_for")
    search_fields = ("customer__username", "special_requests")
    date_hierarchy = "reserved_for"
