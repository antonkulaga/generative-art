"""Static viewer for the archive map: build a self-contained site from a graph file, serve it, capture it."""

from generative_art.navigation.viewer.build import GraphError, build_site, validate

__all__ = ["GraphError", "build_site", "validate"]
