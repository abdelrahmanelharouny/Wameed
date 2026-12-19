"""Production release evidence validation."""

from .gates import RELEASE_SCHEMA_VERSION, evaluate_release_readiness

__all__ = ["RELEASE_SCHEMA_VERSION", "evaluate_release_readiness"]
