import django_filters
from django.db.models import Count, Prefetch, Q
from rest_framework import viewsets

from apps.accounts.permissions import ReadOnlyOrManager

from .models import Category, MenuItem, RecipeIngredient
from .serializers import CategorySerializer, MenuItemSerializer


class CategoryViewSet(viewsets.ModelViewSet):
    """Menu categories. Public to read; managers can edit."""

    serializer_class = CategorySerializer
    permission_classes = [ReadOnlyOrManager]
    search_fields = ("name",)

    def get_queryset(self):
        return Category.objects.annotate(item_count=Count("items", filter=Q(items__is_available=True)))


class MenuItemFilter(django_filters.FilterSet):
    min_price = django_filters.NumberFilter(field_name="price", lookup_expr="gte")
    max_price = django_filters.NumberFilter(field_name="price", lookup_expr="lte")

    class Meta:
        model = MenuItem
        fields = ("category", "is_available")


class MenuItemViewSet(viewsets.ModelViewSet):
    """The menu. Anyone can browse it; managers add, edit and remove dishes.

    Customers only see dishes marked available; staff see everything.
    """

    serializer_class = MenuItemSerializer
    permission_classes = [ReadOnlyOrManager]
    filterset_class = MenuItemFilter
    search_fields = ("name", "description", "category__name")
    ordering_fields = ("price", "name", "preparation_time_minutes")

    def get_queryset(self):
        # select_related / prefetch_related load related rows in a few queries
        # instead of one query per dish (the "N+1 queries" problem).
        queryset = MenuItem.objects.select_related("category").prefetch_related(
            Prefetch("recipe", queryset=RecipeIngredient.objects.select_related("inventory_item"))
        )
        user = self.request.user
        if not (user.is_authenticated and user.is_staff_member):
            queryset = queryset.filter(is_available=True)
        return queryset
