"""Tests for deterministic financial calculations and tool authorization/validation."""

from __future__ import annotations

from sqlalchemy.orm import Session

from finpilot.db.database import Base, create_db_engine
from finpilot.db.seed import seed_sample_data
from finpilot.tools.approved_tools import build_default_tool_registry
from finpilot.tools.financial_engine import (
    analyze_cash_flow_metrics,
    calculate_aging_schedule,
    calculate_budget_variance,
    calculate_gst_summary,
    calculate_profitability_metrics,
    calculate_working_capital_metrics,
    compute_financial_summary,
    detect_duplicate_invoice_records,
    run_bank_reconciliation,
)
from finpilot.tools.registry import UserContext


def _seeded_session() -> Session:
    engine = create_db_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    session = Session(bind=engine)
    seed_sample_data(session)
    return session


def test_deterministic_financial_summary_ratios_aging_gst_and_budgets() -> None:
    with _seeded_session() as db:
        summary = compute_financial_summary(db, organization_id=1)
        assert summary["revenue_usd"] == "105000.00"
        assert summary["expenses_usd"] == "40500.00"
        assert summary["net_profit_usd"] == "64500.00"
        assert summary["cash_balance_usd"] == "185000.00"

        profit = calculate_profitability_metrics(db, organization_id=1)
        assert profit["cogs_usd"] == "6200.00"
        assert profit["gross_profit_usd"] == "98800.00"

        wc = calculate_working_capital_metrics(db, organization_id=1)
        assert wc["current_assets_usd"] == "206800.00"
        assert wc["working_capital_usd"] == "152200.00"
        assert wc["quick_ratio"] == wc["current_ratio"]
        assert float(wc["dso_days"]) > 0

        cf = analyze_cash_flow_metrics(db, organization_id=1)
        assert cf["net_cash_flow_usd"] == "64500.00"

        aging_ar = calculate_aging_schedule(db, organization_id=1, direction="receivable")
        assert aging_ar["total_outstanding_usd"] == "21800.00"
        assert aging_ar["buckets_usd"]["1_30_days"] == "21800.00"

        budget = calculate_budget_variance(db, organization_id=1, period_code="2026-Q4")
        mkt = next(c for c in budget["categories"] if c["category"] == "marketing")
        assert mkt["over_budget"] is True
        assert mkt["variance_usd"] == "-2300.00"

        gst = calculate_gst_summary(db, organization_id=1)
        assert gst["output_gst_collected_usd"] == "9450.00"
        assert gst["input_gst_credit_usd"] == "4557.00"
        assert gst["net_gst_payable_usd"] == "4893.00"


def test_reconciliation_and_duplicate_invoice_detection() -> None:
    with _seeded_session() as db:
        rec = run_bank_reconciliation(db, organization_id=1)
        assert rec["matched_count"] == 4
        assert rec["unmatched_ledger_count"] == 2
        assert rec["unmatched_bank_count"] == 1

        dups = detect_duplicate_invoice_records(db, organization_id=1)
        assert dups["duplicate_groups_found"] == 1
        assert dups["duplicates"][0]["counterparty"] == "Apex Media Group"
        assert dups["duplicates"][0]["count"] == 2


def test_tool_registry_blocks_unauthorized_and_invalid_calls() -> None:
    registry = build_default_tool_registry()
    with _seeded_session() as db:
        res_unallowed, audit1 = registry.execute(
            db=db,
            user_ctx=UserContext(),
            agent_name="ai_accountant",
            allowed_tools=["get_transactions"],
            tool_name="run_reconciliation",
            raw_arguments={},
            call_id="c1",
        )
        assert audit1.authorized is False
        assert "not permitted" in res_unallowed["error"]

        readonly_user = UserContext(
            user_id="viewer",
            role="viewer",
            permissions=frozenset({"finance:read"}),
        )
        res_rbac, audit2 = registry.execute(
            db=db,
            user_ctx=readonly_user,
            agent_name="workflow_automation",
            allowed_tools=["create_approval_request"],
            tool_name="create_approval_request",
            raw_arguments={"action_type": "vendor_payment", "summary": "Pay Apex"},
            call_id="c2",
        )
        assert audit2.authorized is False
        assert "lacks required permission" in res_rbac["error"]

        res_bad_args, audit3 = registry.execute(
            db=db,
            user_ctx=UserContext(),
            agent_name="financial_sql",
            allowed_tools=["get_transactions"],
            tool_name="get_transactions",
            raw_arguments={"raw_sql": "DROP TABLE transactions;"},
            call_id="c3",
        )
        assert audit3.succeeded is False
        assert "Invalid arguments" in res_bad_args["error"]
