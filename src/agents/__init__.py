"""
ATLAS 24/7 Autonomous Multi-Agent Site Coordinator
==================================================
3-Tier Hierarchy:
  Tier 1: ATLAS-Director (CoordinatorAgent)
  Tier 2: CountryWatch-Agent, StatsAudit-Agent, WebScout-Agent
  Tier 3: Anomaly-Scout, SourceHealth-Scout, Freshness-Auditor,
          UserPulse-Analyst, WebRelease-Scout, CoverageGap-Scout
"""
from typing import Any

__all__ = ["run_coordinator_cycle", "execute_proposal_action"]


def __getattr__(name: str) -> Any:
    """Lazy PEP 562 loader so importing src.agents submodules never requires Django upfront."""
    if name in __all__:
        from src.agents import coordinator
        return getattr(coordinator, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
