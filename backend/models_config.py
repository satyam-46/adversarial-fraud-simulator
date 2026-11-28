"""Centralized Gemini 4 model identifiers and client factory.

Follows the official Build with Gemini 4 hackathon configuration:
- Stable v1 client for Interactions API model calls (Carbon, Neon, Hydrogen, Nano Banana 2.1)
- Never pass temperature, top_p, top_k, thinking_budget, or minimal thinking_level to Gemini 4
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from google import genai

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"

MODEL_IDS = {
    # Gemini 4 reasoning and coding models (1M unified context + long decode)
    "frontier_deep": "gemini-4-carbon",
    "frontier_fast": "gemini-4-neon",
    "fast_workhorse": "gemini-4-hydrogen",
    "frontier_argon": "gemini-4-argon",
    "text_fast_lite": "gemini-3.5-flash-lite",
    # Native images
    "image_default": "gemini-nano-banana-2.1",
    # Deferred Phase-2 calibrated routing hook (v1beta)
    "decisions": "gemini-decision-1",
}


def resolve_api_key(override_key: Optional[str] = None) -> Optional[str]:
    """Reloads .env dynamically so pasting GEMINI_API_KEY works without restarting."""
    if override_key and override_key.strip():
        return override_key.strip()
    load_dotenv(ENV_PATH, override=True)
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    return key or None


def get_genai_client(override_key: Optional[str] = None) -> genai.Client:
    """Returns a stable v1 Google GenAI client for Interactions API calls."""
    api_key = resolve_api_key(override_key)
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is missing. Paste your key into .env (GEMINI_API_KEY=...) "
            "or pass it via the UI settings banner."
        )
    return genai.Client(api_key=api_key)
