from django.db import transaction
from rest_framework import serializers

from .models import Category, MenuItem, RecipeIngredient


class CategorySerializer(serializers.ModelSerializer):
    item_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Category
        fields = ("id", "name", "description", "display_order", "item_count")


class RecipeIngredientSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="inventory_item.name", read_only=True)
    unit = serializers.CharField(source="inventory_item.unit", read_only=True)

    class Meta:
        model = RecipeIngredient
        fields = ("inventory_item", "name", "quantity", "unit")


class MenuItemSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    in_stock = serializers.BooleanField(read_only=True)
    recipe = RecipeIngredientSerializer(many=True, required=False)

    class Meta:
        model = MenuItem
        fields = (
            "id", "name", "description", "category", "category_name", "price",
            "is_available", "in_stock", "preparation_time_minutes", "recipe",
            "created_at", "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")

    def validate_recipe(self, value):
        ids = [line["inventory_item"].pk for line in value]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("Each ingredient can appear only once in a recipe.")
        return value

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Recipes are internal (they reveal costs and suppliers): hide them from customers.
        request = self.context.get("request")
        if not (request and request.user.is_authenticated and request.user.is_staff_member):
            data.pop("recipe", None)
        return data

    @transaction.atomic
    def create(self, validated_data):
        recipe = validated_data.pop("recipe", [])
        item = MenuItem.objects.create(**validated_data)
        self._save_recipe(item, recipe)
        return item

    @transaction.atomic
    def update(self, instance, validated_data):
        recipe = validated_data.pop("recipe", None)
        instance = super().update(instance, validated_data)
        if recipe is not None:  # only replace the recipe when one is sent
            instance.recipe.all().delete()
            self._save_recipe(instance, recipe)
        return instance

    @staticmethod
    def _save_recipe(item, recipe):
        RecipeIngredient.objects.bulk_create(RecipeIngredient(menu_item=item, **line) for line in recipe)
