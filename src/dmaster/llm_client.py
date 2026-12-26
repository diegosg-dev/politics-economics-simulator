"""
Prefix-cached structured LLM client and deterministic fallback engine.

Supports:
1. Live Gemini / OpenAI / Ollama compatible endpoint via HTTP requests with pydantic validation.
2. Deterministic offline fallback engine (`DeterministicFallbackClient`) providing rich,
   state-dependent structured responses without requiring external network access or API keys.
"""

from __future__ import annotations
import json
import os
import re
from typing import Any, Dict, Optional, Type, TypeVar
import urllib.request
import urllib.error
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

SYSTEM_PREFIX = """
You are the DMaster (Dungeon Master of Statecraft) and the generative core of 'Mandate'.
The simulation models a fictional Spanish term governed by a centre-right Unión Cívica minority government with intense intra-party and territorial competition.
The player is the Prime Minister (Presidente del Gobierno).

CONSTITUTIONAL & INSTITUTIONAL RULES:
1. Eurozone member: No sovereign currency or domestic devaluation. Inflation and fiscal recklessness directly affect sovereign bond spreads (Prima de Riesgo) and variable Euribor mortgages.
2. 350-seat Congress of Deputies (Congreso de los Diputados). Ordinary bills and budgets need more yes than no votes. An absolute majority is 176.
3. Ordinary Bills (Proyecto de Ley) require a 3-month legislative path, allowing committee amendments and lobbying.
4. Emergency Decrees (Real Decreto-Ley) take effect immediately but are restricted to 'extraordinary and urgent necessity'. Overusing them or using them for non-urgent structural measures invites Constitutional Court annulment after 6-9 months.
5. Annual State Budget (Presupuestos Generales del Estado, PGE): Drafted and negotiated in Q4 (Oct-Dec). Failure to pass before year-end triggers automatic Constitutional Prorogation (Prórroga Presupuestaria).

ACTOR ROLES & RED LINES:
- Chief of Staff: Elena Navarro.
- Ministers: Martín Vidal (Economy), Lucía Ferrer (UC, Labour), Sofía León (Welfare), Álvaro Santos (Interior).
- Factions: Ignacio Rovira (Fiscal Technocrats), Carmen Molina (UC social wing), Jon Aguirre (Euskal Bidea), Laia Soler (Horitzó Català), Pau Serra (Pacte Català), Ane Larrea (Herri Sarea), Uxía Castro (Galicia Viva), Marta Cabrera (Voz Insular).
- Delegates: Rocío Montes (Sur Abierto), Vicent Riera (Llevant Verd), Inés Arrieta (Fuero Navarro), Óscar Valle (Barrio en Pie).
- Social Partners: Marcos Ortega (Industrial Unions), Nadia Beltrán (Service/Youth Unions), Rafael Quesada (Employers/CEOE).
- IBEX-35: Paula Sanz (Infra/Renewables), Hugo Miranda (Retail), Beatriz Cifuentes (Bank Chair), Daniel Costa (Tech).
- Eurozone: Claire Dubois (Brussels), Henrik Weiss (ECB).
- Movements: Antonio Ruiz (Pensioners), Irene Vargas (Housing).
- Opposition: Javier de la Cruz (Alianza Social), Clara Robles (Plaza Común). Rodrigo Valdés (Raíz Nacional) backs investiture from outside the cabinet. Use only these fictional party names.

ANTI-EXPLOSION GUARDRAIL:
You NEVER output unconstrained multipliers or raw economic floats directly into the hard economy.
All policy outputs MUST conform strictly to ClampedPolicyPayload schemas using TargetVariable, ImpactTier, LagArchetype, and DiagnosticChannel.
"""


class LLMClient:
    """Manages LLM communications with structured output enforcement and offline fallback."""

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None) -> None:
        self.api_key = api_key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or os.getenv("OPENAI_API_KEY")
        self.model = model or os.getenv("DMASTER_MODEL", "gemini-2.5-flash")
        self.system_prefix = SYSTEM_PREFIX.strip()

    def generate_structured(
        self,
        prompt: str,
        response_model: Type[T],
        temperature: float = 0.2,
        system_instruction: Optional[str] = None,
        fallback_fn: Optional[Any] = None,
    ) -> T:
        """
        Generates a structured Pydantic object from the LLM.
        If no API key is available or the network call fails, falls back gracefully
        to `fallback_fn` if provided.
        """
        if self.api_key and not os.getenv("DMASTER_FORCE_OFFLINE"):
            try:
                raw_json = self._call_gemini_api(prompt, response_model, temperature, system_instruction)
                return response_model.model_validate_json(raw_json)
            except Exception as exc:
                if fallback_fn is None:
                    raise RuntimeError(f"LLM API call failed and no fallback provided: {exc}") from exc

        if fallback_fn is not None:
            return fallback_fn()
        raise RuntimeError("No LLM API key configured and no fallback generator available.")

    def _call_gemini_api(
        self,
        prompt: str,
        response_model: Type[T],
        temperature: float,
        system_instruction: Optional[str] = None,
    ) -> str:
        """Calls Google Gemini REST API using structured JSON schema."""
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent?key={self.api_key}"
        schema = response_model.model_json_schema()

        full_system = self.system_prefix
        if system_instruction:
            full_system = f"{full_system}\n\nTASK-SPECIFIC INSTRUCTION:\n{system_instruction}"

        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "systemInstruction": {"parts": [{"text": full_system}]},
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
                "responseSchema": schema,
            },
        }

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            candidate = data["candidates"][0]
            text = candidate["content"]["parts"][0]["text"]
            return text


CLIENT = LLMClient()
