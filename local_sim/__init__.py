"""Public JSON-based local finite-element simulation backend."""

from .config import get_capabilities, resolve_case
from .pipeline import get_run_result, get_run_status, prepare_case, run_case, run_prepared

__all__ = ["get_capabilities", "resolve_case", "prepare_case", "run_case", "run_prepared", "get_run_status", "get_run_result"]
