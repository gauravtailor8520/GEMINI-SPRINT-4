"""Verify centralized Google Gemini API connectivity for FinPilot AI.

Usage:
    python scripts/verify_gemini.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from dotenv import load_dotenv

# Allow running directly without editable install
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from finpilot.ai.client import GeminiService  # noqa: E402
from finpilot.config import Settings  # noqa: E402


def main() -> int:
    load_dotenv(ROOT / ".env")
    settings = Settings()
    service = GeminiService(settings=settings)

    print("FinPilot AI — Gemini Connectivity Verification")
    print(f"  Provider Mode : {settings.ai_provider_mode}")
    print(f"  Primary Model : {settings.gemini_model}")
    print(f"  Fallback Model: {settings.gemini_fallback_model}")

    result = service.verify_connection()
    print(json.dumps(result, indent=2))
    return 0 if result.get("connected") else 1


if __name__ == "__main__":
    raise SystemExit(main())
