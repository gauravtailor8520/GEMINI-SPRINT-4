"""Tests for all 33 specialist agents and FastAPI endpoints."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from finpilot.agents.catalog import build_agent_catalog
from finpilot.ai.client import GeminiService
from finpilot.api.main import create_app
from finpilot.config import Settings

EXPECTED_AGENTS = {
    "ai_cfo",
    "ai_financial_analyst",
    "ai_financial_controller",
    "ai_business_strategy",
    "ai_accountant",
    "ai_journal_entry",
    "month_end_closing",
    "document_intelligence",
    "financial_sql",
    "reconciliation",
    "transaction_investigator",
    "revenue_leakage",
    "fraud_investigation",
    "continuous_audit",
    "vendor_risk",
    "customer_credit_risk",
    "treasury",
    "cash_shortage_prediction",
    "working_capital",
    "payment_planning",
    "accounts_payable",
    "accounts_receivable",
    "collections",
    "expense_intelligence",
    "procurement_intelligence",
    "tax_intelligence",
    "compliance",
    "budgeting",
    "scenario_simulation",
    "financial_forecasting",
    "ai_finance_copilot",
    "financial_reporting",
    "workflow_automation",
}


class _SequentialSDKClient:
    def __init__(self, payloads: list[str]) -> None:
        self._payloads = list(payloads)
        self.interactions = self

    def create(self, **_: Any) -> Any:
        text = self._payloads.pop(0) if self._payloads else "{}"
        return SimpleNamespace(
            id="int_api_1",
            output_text=text,
            steps=[],
            usage=SimpleNamespace(
                total_input_tokens=50,
                total_output_tokens=20,
                total_thought_tokens=5,
                total_cached_tokens=0,
                total_tool_use_tokens=0,
                total_tokens=75,
            ),
        )


def test_all_agents_registered_and_share_central_service() -> None:
    svc = GeminiService(
        settings=Settings(GEMINI_API_KEY="test-key"),
        sdk_client=_SequentialSDKClient([]),
    )
    catalog = build_agent_catalog(gemini_service=svc)

    assert set(catalog.keys()) == EXPECTED_AGENTS
    assert len(catalog) == 33
    for agent in catalog.values():
        assert agent.gemini_service is svc
        assert agent.system_instruction
        assert agent.input_schema is not None
        assert agent.output_schema is not None


def test_fastapi_endpoints_copilot_and_finance(tmp_path) -> None:
    route_json = json.dumps(
        {"agent_id": "ai_cfo", "reasoning": "Executive profitability question."}
    )
    insight_json = json.dumps(
        {
            "headline": "Strong Q4 Profitability",
            "summary": "Revenue reached $105,000.00 with $64,500.00 net profit.",
            "key_metrics": {"revenue_usd": "105000.00", "net_profit_usd": "64500.00"},
            "findings": ["Net margin is 61.43%."],
            "recommendations": ["Resolve BlueWave short-pay discrepancy."],
            "confidence": "high",
        }
    )
    svc = GeminiService(
        settings=Settings(GEMINI_API_KEY="test-key", DATABASE_URL=f"sqlite:///{tmp_path / 'app.db'}"),
        sdk_client=_SequentialSDKClient([route_json, insight_json]),
    )
    # Force isolated test DB for create_app lifespan
    import finpilot.db.database as db_mod
    db_mod._engine = db_mod.create_db_engine(f"sqlite:///{tmp_path / 'app.db'}")
    db_mod._SessionLocal = None

    app = create_app(gemini_service=svc, seed_demo_data=True)

    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["agent_count"] == 33

        agents = client.get("/agents")
        assert agents.status_code == 200
        assert agents.json()["count"] == 33

        summary = client.get("/finance/summary")
        assert summary.status_code == 200
        assert summary.json()["revenue_usd"] == "105000.00"

        reconcile = client.get("/finance/reconcile")
        assert reconcile.status_code == 200
        assert reconcile.json()["matched_count"] == 4

        duplicates = client.get("/finance/duplicates")
        assert duplicates.status_code == 200
        assert duplicates.json()["duplicate_groups_found"] == 1

        copilot = client.post(
            "/copilot/ask",
            json={"query": "Give me a CFO summary of Q4 profitability."},
        )
        assert copilot.status_code == 200
        body = copilot.json()
        assert body["routed_to"]["agent_id"] == "ai_cfo"
        assert body["output"]["headline"] == "Strong Q4 Profitability"
