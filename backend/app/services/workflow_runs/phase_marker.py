"""The phase marker as the run engine writes it; planners read it from ``workflow_run_contracts``."""

from __future__ import annotations

from ..workflow_run_contracts.phase_marker import RUN_PHASE_CONTRACT_KEY, is_run_phase_contract

__all__ = ["RUN_PHASE_CONTRACT_KEY", "is_run_phase_contract"]
