"""
The DMaster Layer: Unified Prefix-Cached MoE, Natural-Language Lawmaking & Generative Politics.

Exposes:
- GatingRouter & DialecticalSwarmEngine
- BatchProxyEngines (Proxy_World_Pulse, Proxy_Routine_Polity, Proxy_Collective_Psyche)
- LegislativeDraftingDesk (Natural-language bill drafting & amendment)
- MemoryRetriever & episodic_view (read-only view of the Soft Layer memory ledger)
- ConversationalDialogueEngine (Live multi-turn stakeholder dialogues & Hypocrisy Inquisitor)
"""

from .llm_client import CLIENT, LLMClient
from .swarms import DialecticalSwarmEngine, GatingRouter, SwarmEvaluation
from .proxies import BatchProxyEngines, WorldPulseOutput, RoutinePolityOutput, CollectivePsycheOutput
from .drafting import DraftedBillAnalysis, LegislativeDraftingDesk
from .memory import EpisodicMemoryNode, MemoryRetriever, episodic_view
from .dialogue import ConversationalDialogueEngine, DialogueMessage, DialogueTurnOutput, HypocrisyCheckOutput

__all__ = [
    "CLIENT",
    "LLMClient",
    "DialecticalSwarmEngine",
    "GatingRouter",
    "SwarmEvaluation",
    "BatchProxyEngines",
    "WorldPulseOutput",
    "RoutinePolityOutput",
    "CollectivePsycheOutput",
    "DraftedBillAnalysis",
    "LegislativeDraftingDesk",
    "EpisodicMemoryNode",
    "MemoryRetriever",
    "episodic_view",
    "ConversationalDialogueEngine",
    "DialogueMessage",
    "DialogueTurnOutput",
    "HypocrisyCheckOutput",
]
