"""Tests for Document Intelligence upload storage and Gemini extraction."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from sqlalchemy.orm import Session

from finpilot.ai.client import GeminiService
from finpilot.config import Settings
from finpilot.db.database import Base, create_db_engine
from finpilot.documents.processor import DocumentProcessor


class _DocSDKClient:
    def __init__(self, payload: str) -> None:
        self._payload = payload
        self.interactions = self

    def create(self, **_: Any) -> Any:
        return SimpleNamespace(
            id="int_doc_1",
            output_text=self._payload,
            steps=[],
            usage=SimpleNamespace(
                total_input_tokens=120,
                total_output_tokens=45,
                total_thought_tokens=0,
                total_cached_tokens=0,
                total_tool_use_tokens=0,
                total_tokens=165,
            ),
        )


def test_document_processor_saves_and_extracts_invoice(tmp_path: Path) -> None:
    extracted = json.dumps(
        {
            "document_type": "invoice",
            "vendor_or_issuer": "CloudVendor Inc",
            "document_number": "INV-998",
            "issue_date": "2026-12-01",
            "due_date": "2026-12-31",
            "currency": "USD",
            "subtotal": "1000.00",
            "tax_amount": "90.00",
            "total_amount": "1090.00",
            "line_items": [{"description": "Hosting", "amount": "1000.00"}],
            "risk_flags": [],
            "summary": "Cloud hosting invoice for December 2026.",
        }
    )
    settings = Settings(
        GEMINI_API_KEY="test-key",
        DOCUMENT_STORAGE_DIR=tmp_path / "uploads",
    )
    svc = GeminiService(settings=settings, sdk_client=_DocSDKClient(extracted))
    processor = DocumentProcessor(settings=settings, gemini_service=svc)

    engine = create_db_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    with Session(bind=engine) as db:
        record, result = processor.process_upload(
            db=db,
            filename="invoice_998.pdf",
            mime_type="application/pdf",
            content_bytes=b"%PDF-1.4 fake invoice bytes",
            document_type="invoice",
        )
        assert record.document_id.startswith("DOC-")
        assert Path(record.storage_path).exists()
        assert result.output.total_amount == "1090.00"
        assert result.output.vendor_or_issuer == "CloudVendor Inc"
