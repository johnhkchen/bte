"""Module 1A: Workflow Miner.

Scans the landscape for industries and roles where expensive manual production
processes could be collapsed into LLM-native pipelines.
"""

from bte.modules.workflow_miner.miner import MinerError, WorkflowMiner

__all__ = ["MinerError", "WorkflowMiner"]
