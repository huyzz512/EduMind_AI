"""Offline personalized selection from caller-approved question pools."""

from .service import RecommendationService, allocate_counts

__all__ = ["RecommendationService", "allocate_counts"]
