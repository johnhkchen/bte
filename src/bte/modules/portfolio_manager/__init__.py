"""Module 4A: Portfolio Manager.

Weekly cold assessment of every active experiment. The dispassionate advisor.
"""

from bte.modules.portfolio_manager.analysis import (
    compute_portfolio_health,
    compute_resource_allocation,
)
from bte.modules.portfolio_manager.recommendations import (
    classify_all_active,
    classify_experiment,
)
from bte.modules.portfolio_manager.review import (
    generate_review,
    list_decisions,
    record_decision,
)

__all__ = [
    "classify_all_active",
    "classify_experiment",
    "compute_portfolio_health",
    "compute_resource_allocation",
    "generate_review",
    "list_decisions",
    "record_decision",
]
