"""Spatial network matching and QA reporting."""

from .spatial_matcher import match_sensors_to_links, MatchingResult

__all__ = ["match_sensors_to_links", "MatchingResult"]
