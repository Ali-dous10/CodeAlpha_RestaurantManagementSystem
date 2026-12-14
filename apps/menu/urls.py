from rest_framework.routers import DefaultRouter

from .views import CategoryViewSet, MenuItemViewSet

router = DefaultRouter()
router.register("menu/categories", CategoryViewSet, basename="category")
router.register("menu/items", MenuItemViewSet, basename="menu-item")

urlpatterns = router.urls
