"""LahjaFair — dialect-fair Arabic LLM evaluation platform.

Original algorithm: DHABT (Dialect-Honest Allocation under Budgeted
Testing) by Sharif Ahmed Mohammed Musaed AL-MAHMODI, with AI assistance
disclosed in the README.
"""
__version__ = "0.5.0"
from .domain import Item, DIALECTS, PUBLISHED_AVERAGE
from .scoring import score_predictions
from .dhabt import allocate, SequentialGate, AllocationInfeasibleError, GateContractError
__all__ = ["Item", "DIALECTS", "PUBLISHED_AVERAGE", "score_predictions",
           "allocate", "SequentialGate", "AllocationInfeasibleError", "GateContractError", "__version__"]
