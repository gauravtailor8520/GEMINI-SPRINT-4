"""Live end-to-end verification across DB, Gemini API, Document-to-Ledger posting, and Analytics."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
load_dotenv(ROOT / ".env")

from fastapi.testclient import TestClient  # noqa: E402
from finpilot.ai.client import GeminiService  # noqa: E402
from finpilot.api.main import create_app  # noqa: E402
from finpilot.config import Settings  # noqa: E402
import finpilot.db.database as db_mod  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        db_url = f"sqlite:///{tmp}/diag.db"
        db_mod._engine = db_mod.create_db_engine(db_url)
        db_mod._SessionLocal = None
        settings = Settings(DATABASE_URL=db_url, DOCUMENT_STORAGE_DIR=Path(tmp) / "uploads")
        svc = GeminiService(settings=settings)
        app = create_app(gemini_service=svc, seed_demo_data=True)

        try:
            with TestClient(app) as client:
                login = client.post(
                    "/api/v1/auth/login",
                    json={"email": "cfo@finpilot.demo", "password": "FinPilotDemo!2026"},
                )
                assert login.status_code == 200, login.text
                headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

                before = client.get("/api/v1/dashboard/overview", headers=headers).json()["summary"]
                print("BEFORE Expenses:", before["expenses_usd"], "TxCount:", before["transaction_count"])

                up = client.post(
                    "/api/v1/documents/upload",
                    headers=headers,
                    files={
                        "file": (
                            "inv_test.csv",
                            b"vendor,invoice_no,date,subtotal,tax,total\nStripe Inc,INV-778,2026-12-10,2000.00,180.00,2180.00",
                            "text/csv",
                        )
                    },
                    data={"document_type": "invoice"},
                )
                assert up.status_code == 200, up.text
                doc_id = up.json()["document_id"]
                print("EXTRACTED:", json.dumps(up.json()["extracted"])[:200])

                ver = client.post(
                    f"/api/v1/documents/{doc_id}/verify",
                    headers=headers,
                    json={"approved": True, "direction": "payable", "category": "software_tools"},
                )
                assert ver.status_code == 200, ver.text
                print("POSTING:", ver.json()["posting"])

                after = client.get("/api/v1/dashboard/overview", headers=headers).json()["summary"]
                print("AFTER Expenses:", after["expenses_usd"], "TxCount:", after["transaction_count"])
                assert after["transaction_count"] == before["transaction_count"] + 1

                for name, call in [
                    ("COPILOT_CHAT", lambda: client.post("/api/v1/ai/chat", headers=headers, json={"query": "What is our net profit and cash balance?"})),
                    ("FINANCIAL_SQL", lambda: client.post("/api/v1/ai/sql", headers=headers, json={"question": "Show top 5 expenses"})),
                    ("INVESTIGATE_TX", lambda: client.post("/api/v1/transactions/TX-1006/investigate", headers=headers)),
                    ("RECONCILE_RUN", lambda: client.post("/api/v1/reconciliation/run", headers=headers)),
                    ("SIMULATE", lambda: client.post("/api/v1/analytics/simulate", headers=headers, json={"revenue_change_pct": 15, "expense_change_pct": 5, "hiring_cost_monthly_usd": 2000, "payment_delay_days": 10, "horizon_months": 3})),
                    ("REPORT_GEN", lambda: client.post("/api/v1/reports/generate", headers=headers, json={"report_type": "executive_pnl", "period_code": "2026-Q4"})),
                ]:
                    r = call()
                    print(f"{name}: status={r.status_code}")
                    assert r.status_code == 200, r.text
        finally:
            if db_mod._engine is not None:
                db_mod._engine.dispose()
                db_mod._engine = None
    print("ALL LIVE E2E FLOWS PASSED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
