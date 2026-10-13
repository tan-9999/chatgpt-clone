from datetime import timedelta

from django.db.models import Avg, Count, F, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import UsageRecord


def _round(value):
    return None if value is None else round(value)


class UsageSummaryView(APIView):
    """GET /usage/summary/?days=30 : the signed-in user's OWN usage."""

    def get(self, request):
        try:
            days = min(max(int(request.query_params.get("days", 30)), 1), 365)
        except ValueError:
            days = 30

        since = timezone.now() - timedelta(days=days)
        qs = UsageRecord.objects.filter(user=request.user, created_at__gte=since)
        total_tokens = Sum(F("prompt_tokens") + F("completion_tokens"))

        t = qs.aggregate(
            requests=Count("id"),
            prompt=Sum("prompt_tokens"),
            completion=Sum("completion_tokens"),
            latency=Avg("latency_ms"),
            ttft=Avg("ttft_ms"),
        )
        by_day = (
            qs.annotate(date=TruncDate("created_at"))
            .values("date")
            .annotate(requests=Count("id"), total_tokens=total_tokens)
            .order_by("date")
        )
        by_model = (
            qs.values("model__slug")
            .annotate(requests=Count("id"), total_tokens=total_tokens, latency=Avg("latency_ms"), ttft=Avg("ttft_ms"))
            .order_by("-requests")
        )

        prompt, completion = t["prompt"] or 0, t["completion"] or 0
        return Response({
            "days": days,
            "totals": {
                "requests": t["requests"],
                "prompt_tokens": prompt,
                "completion_tokens": completion,
                "total_tokens": prompt + completion,
                "avg_latency_ms": _round(t["latency"]),
                "avg_ttft_ms": _round(t["ttft"]),
            },
            "by_day": [
                {"date": d["date"].isoformat(), "requests": d["requests"], "total_tokens": d["total_tokens"] or 0}
                for d in by_day
            ],
            "by_model": [
                {
                    "model": m["model__slug"] or "(deleted model)",
                    "requests": m["requests"],
                    "total_tokens": m["total_tokens"] or 0,
                    "avg_latency_ms": _round(m["latency"]),
                    "avg_ttft_ms": _round(m["ttft"]),
                }
                for m in by_model
            ],
        })