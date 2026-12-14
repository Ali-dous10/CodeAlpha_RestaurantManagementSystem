from rest_framework.routers import DefaultRouter

from .views import InventoryItemViewSet, StockMovementViewSet

router = DefaultRouter()
# Registered first so "movements" is not mistaken for an item id.
router.register("inventory/movements", StockMovementViewSet, basename="stock-movement")
router.register("inventory", InventoryItemViewSet, basename="inventory")

urlpatterns = router.urls
