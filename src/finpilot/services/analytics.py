"""Deterministic statistical forecasting, anomaly detection, and revenue leakage analytics."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from finpilot.db.models import BankStatementLine, Budget, Forecast, InvoiceRecord, TransactionRecord


def _d(val: float) -> Decimal:
    return Decimal(str(round(val, 2))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def generate_metric_forecast(
    db: Session,
    *,
    organization_id: int,
    metric_name: str = "revenue",
    horizon_months: int = 3,
    persist: bool = True,
) -> dict[str, Any]:
    """Forecast revenue, expense, or net_cash_flow with linear trend + backtest MAE.

    Refuses to fabricate forecasts when fewer than 2 historical months exist.
    """
    txs = list(
        db.scalars(
            select(TransactionRecord).where(
                TransactionRecord.organization_id == organization_id,
                TransactionRecord.is_deleted.is_(False),
                TransactionRecord.tx_type.in_(["revenue", "expense"]),
            )
        )
    )
    monthly: dict[str, float] = defaultdict(float)
    for t in txs:
        ym = t.tx_date.strftime("%Y-%m")
        amt = float(t.amount)
        if metric_name == "revenue" and t.tx_type == "revenue":
            monthly[ym] += amt
        elif metric_name == "expense" and t.tx_type == "expense":
            monthly[ym] += amt
        elif metric_name == "net_cash_flow":
            monthly[ym] += amt if t.tx_type == "revenue" else -amt

    ordered_months = sorted(monthly.keys())
    series = [monthly[m] for m in ordered_months]

    if len(series) < 2:
        return {
            "organization_id": organization_id,
            "metric_name": metric_name,
            "sufficient_data": False,
            "reason": "At least 2 historical monthly periods are required for reliable forecasting.",
            "historical_periods": len(series),
        }

    # Simple OLS linear trend y = a + b*x
    n = len(series)
    xs = list(range(n))
    mean_x = sum(xs) / n
    mean_y = sum(series) / n
    denom = sum((x - mean_x) ** 2 for x in xs) or 1.0
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, series)) / denom
    intercept = mean_y - slope * mean_x

    # One-step holdout / in-sample residual MAE & std dev for uncertainty bounds
    residuals = [abs(y - (intercept + slope * x)) for x, y in zip(xs, series)]
    mae = sum(residuals) / n
    std_err = math.sqrt(sum(r**2 for r in residuals) / max(n - 1, 1)) or (mean_y * 0.1)

    predictions: list[dict[str, Any]] = []
    for step in range(1, horizon_months + 1):
        pred = max(0.0, intercept + slope * (n - 1 + step)) if metric_name != "net_cash_flow" else (intercept + slope * (n - 1 + step))
        margin = 1.645 * std_err * math.sqrt(step)
        predictions.append(
            {
                "horizon_month": step,
                "predicted_value_usd": str(_d(pred)),
                "confidence_low_usd": str(_d(pred - margin)),
                "confidence_high_usd": str(_d(pred + margin)),
            }
        )

    if persist:
        final_pred = predictions[-1]
        db.add(
            Forecast(
                organization_id=organization_id,
                metric_name=metric_name,
                model_version="ols_trend_v1",
                horizon_months=horizon_months,
                predicted_value=Decimal(final_pred["predicted_value_usd"]),
                confidence_low=Decimal(final_pred["confidence_low_usd"]),
                confidence_high=Decimal(final_pred["confidence_high_usd"]),
                evaluation_mae=_d(mae),
                input_features_json=json.dumps(
                    {"months": ordered_months, "series": series}
                ),
            )
        )
        db.commit()

    return {
        "organization_id": organization_id,
        "metric_name": metric_name,
        "sufficient_data": True,
        "model_version": "ols_trend_v1",
        "historical_series": [
            {"month": m, "value_usd": str(_d(v))} for m, v in zip(ordered_months, series)
        ],
        "evaluation_mae_usd": str(_d(mae)),
        "predictions": predictions,
    }


def detect_anomalies_and_leakage(
    db: Session, *, organization_id: int
) -> dict[str, Any]:
    """Detect statistical transaction outliers, budget overruns, and revenue leakage."""
    txs = list(
        db.scalars(
            select(TransactionRecord).where(
                TransactionRecord.organization_id == organization_id,
                TransactionRecord.is_deleted.is_(False),
            )
        )
    )
    expenses = [float(t.amount) for t in txs if t.tx_type == "expense"]
    anomalies: list[dict[str, Any]] = []
    if len(expenses) >= 2:
        mean_exp = sum(expenses) / len(expenses)
        std_exp = math.sqrt(sum((x - mean_exp) ** 2 for x in expenses) / len(expenses)) or 1.0
        for t in txs:
            if t.tx_type == "expense":
                z = (float(t.amount) - mean_exp) / std_exp
                if z > 1.25 or t.status == "flagged":
                    anomalies.append(
                        {
                            "tx_ref": t.tx_ref,
                            "counterparty": t.counterparty,
                            "amount_usd": str(t.amount),
                            "z_score": round(z, 2),
                            "status": t.status,
                            "reason": "Flagged status or statistical expense outlier",
                        }
                    )

    # Revenue leakage: unreconciled revenue or short-paid bank settlements
    bank_lines = list(
        db.scalars(
            select(BankStatementLine).where(
                BankStatementLine.organization_id == organization_id
            )
        )
    )
    leakage_signals: list[dict[str, Any]] = []
    for t in txs:
        if t.tx_type == "revenue" and not t.reconciled:
            matching_bank = next(
                (b for b in bank_lines if b.counterparty.lower() == t.counterparty.lower()),
                None,
            )
            if matching_bank and matching_bank.amount < t.amount:
                leakage_signals.append(
                    {
                        "tx_ref": t.tx_ref,
                        "bank_ref": matching_bank.bank_ref,
                        "counterparty": t.counterparty,
                        "expected_usd": str(t.amount),
                        "received_usd": str(matching_bank.amount),
                        "leakage_usd": str(t.amount - matching_bank.amount),
                    }
                )

    # Late payment risk on overdue AR invoices
    overdue_ar = list(
        db.scalars(
            select(InvoiceRecord).where(
                InvoiceRecord.organization_id == organization_id,
                InvoiceRecord.direction == "receivable",
                InvoiceRecord.status == "overdue",
                InvoiceRecord.is_deleted.is_(False),
            )
        )
    )

    return {
        "organization_id": organization_id,
        "anomalies": anomalies,
        "revenue_leakage_signals": leakage_signals,
        "high_risk_overdue_customers": [
            {
                "invoice_number": i.invoice_number,
                "customer": i.counterparty_name,
                "amount_usd": str(i.total_amount),
                "due_date": i.due_date.isoformat(),
            }
            for i in overdue_ar
        ],
    }
