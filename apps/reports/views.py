from datetime import timedelta

from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsManager

from . import services


class DateQuery(serializers.Serializer):
    date = serializers.DateField(required=False)


class RangeQuery(serializers.Serializer):
    start = serializers.DateField(required=False)
    end = serializers.DateField(required=False)

    def validate(self, attrs):
        end = attrs.get("end") or timezone.localdate()
        start = attrs.get("start") or end - timedelta(days=6)
        if start > end:
            raise serializers.ValidationError("start must be on or before end.")
        if (end - start).days > 366:
            raise serializers.ValidationError("The range cannot be longer than one year.")
        return {"start": start, "end": end}


class DailySalesView(APIView):
    """Revenue, order counts and best sellers for one day (default: today)."""

    permission_classes = [IsManager]

    @extend_schema(parameters=[OpenApiParameter("date", str, description="YYYY-MM-DD")], responses=dict)
    def get(self, request):
        query = DateQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        return Response(services.daily_sales(query.validated_data.get("date") or timezone.localdate()))


class SalesRangeView(APIView):
    """Revenue per day over a date range (default: the last 7 days)."""

    permission_classes = [IsManager]

    @extend_schema(
        parameters=[OpenApiParameter("start", str, description="YYYY-MM-DD"), OpenApiParameter("end", str, description="YYYY-MM-DD")],
        responses=dict,
    )
    def get(self, request):
        query = RangeQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        return Response(services.sales_by_day(query.validated_data["start"], query.validated_data["end"]))


class LowStockView(APIView):
    """Ingredients at or below their reorder level, with a suggested order quantity."""

    permission_classes = [IsManager]

    @extend_schema(responses=dict)
    def get(self, request):
        return Response(services.low_stock())


class DashboardView(APIView):
    """Live overview: today's revenue, open orders, reservations, table use and stock alerts."""

    permission_classes = [IsManager]

    @extend_schema(responses=dict)
    def get(self, request):
        return Response(services.dashboard())
