from django.urls import path

from .views import DailySalesView, DashboardView, LowStockView, SalesRangeView

urlpatterns = [
    path("reports/dashboard/", DashboardView.as_view(), name="report-dashboard"),
    path("reports/daily-sales/", DailySalesView.as_view(), name="report-daily-sales"),
    path("reports/sales/", SalesRangeView.as_view(), name="report-sales-range"),
    path("reports/low-stock/", LowStockView.as_view(), name="report-low-stock"),
]
