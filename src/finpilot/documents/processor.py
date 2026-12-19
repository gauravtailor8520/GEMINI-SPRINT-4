"""Document Intelligence service supporting PDF, PNG/JPG, XLSX, and CSV."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from finpilot.agents.base import AgentExecutionResult
from finpilot.agents.catalog import build_agent_catalog
from finpilot.agents.schemas import ExtractedDocumentData
from finpilot.ai.client import GeminiService, get_gemini_service
from finpilot.ai.models import DocumentPart
from finpilot.config import Settings, get_settings
from finpilot.db.models import DocumentRecord
from finpilot.security.auth import record_audit_log
from finpilot.tools.registry import UserContext

ALLOWED_MIME_TYPES = {
    "application/pdf": "document",
    "image/png": "image",
    "image/jpeg": "image",
    "image/webp": "image",
    "text/plain": "document",
    "text/csv": "document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "document",
}


class DocumentProcessor:
    """Processes financial documents securely with duplicate checks and human verification."""

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        gemini_service: Optional[GeminiService] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.gemini_service = gemini_service or get_gemini_service()
        self._doc_agent = build_agent_catalog(
            gemini_service=self.gemini_service
        )["document_intelligence"]

    @staticmethod
    def _spreadsheet_to_text(mime_type: str, content_bytes: bytes) -> Optional[str]:
        if mime_type == "text/csv":
            reader = csv.reader(io.StringIO(content_bytes.decode("utf-8", errors="replace")))
            rows = [", ".join(r) for r in list(reader)[:200]]
            return "\n".join(rows)
        if mime_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":
            wb = load_workbook(io.BytesIO(content_bytes), read_only=True, data_only=True)
            lines: list[str] = []
            for sheet in wb.sheetnames[:3]:
                ws = wb[sheet]
                lines.append(f"[Sheet: {sheet}]")
                for row in ws.iter_rows(max_row=100, values_only=True):
                    lines.append(", ".join("" if c is None else str(c) for c in row))
            return "\n".join(lines)
        return None

    def process_upload(
        self,
        *,
        db: Session,
        filename: str,
        mime_type: str,
        content_bytes: bytes,
        document_type: str = "invoice",
        instructions: str = "Extract structured financial fields accurately.",
        user_ctx: Optional[UserContext] = None,
    ) -> tuple[DocumentRecord, AgentExecutionResult]:
        """Validate, hash, store, and extract structured financial fields via Gemini."""
        if mime_type not in ALLOWED_MIME_TYPES:
            raise ValueError(
                f"Unsupported document MIME type '{mime_type}'. "
                f"Supported: {sorted(ALLOWED_MIME_TYPES)}"
            )
        if not content_bytes:
            raise ValueError("Uploaded document is empty.")

        caller = user_ctx or UserContext()
        org_id = caller.organization_id
        file_hash = hashlib.sha256(content_bytes).hexdigest()

        dup_doc = db.scalar(
            select(DocumentRecord).where(
                DocumentRecord.organization_id == org_id,
                DocumentRecord.file_hash == file_hash,
                DocumentRecord.is_deleted.is_(False),
            )
        )

        storage_dir: Path = self.settings.document_storage_dir
        storage_dir.mkdir(parents=True, exist_ok=True)
        doc_id = f"DOC-{uuid.uuid4().hex[:10].upper()}"
        safe_name = Path(filename).name.replace("..", "_")
        target_path = storage_dir / f"{doc_id}_{safe_name}"
        target_path.write_bytes(content_bytes)

        spreadsheet_text = self._spreadsheet_to_text(mime_type, content_bytes)
        if spreadsheet_text is not None:
            safe_table = spreadsheet_text[:6500]
            result = self._doc_agent.run(
                payload={
                    "document_type": document_type,
                    "instructions": f"{instructions[:1000]}\n\nParsed Tabular Content:\n{safe_table}",
                },
                db=db,
                user_ctx=caller,
            )
        else:
            part_kind = ALLOWED_MIME_TYPES[mime_type]
            part = DocumentPart(
                kind=part_kind,  # type: ignore[arg-type]
                mime_type=mime_type,
                data_bytes=content_bytes,
                file_path=str(target_path),
            )
            result = self._doc_agent.run(
                payload={"document_type": document_type, "instructions": instructions},
                db=db,
                user_ctx=caller,
                documents=[part],
            )

        if isinstance(result.output, ExtractedDocumentData):
            if dup_doc is not None and "Duplicate file hash detected" not in result.output.risk_flags:
                result.output.risk_flags.append(
                    f"Duplicate file hash detected (matches {dup_doc.document_id})"
                )
            extracted_json = result.output.model_dump_json()
            confidence = Decimal("92.00") if not result.output.risk_flags else Decimal("78.00")
        else:
            extracted_json = json.dumps({"raw": str(result.output)})
            confidence = Decimal("70.00")

        record = DocumentRecord(
            organization_id=org_id,
            uploaded_by_user_id=int(caller.user_id) if caller.user_id.isdigit() else None,
            document_id=doc_id,
            filename=safe_name,
            document_type=document_type,
            mime_type=mime_type,
            file_hash=file_hash,
            storage_path=str(target_path),
            extracted_json=extracted_json,
            confidence_score=confidence,
            verification_status="pending_verification",
        )
        db.add(record)
        db.commit()
        record_audit_log(
            db,
            organization_id=org_id,
            user_id=int(caller.user_id) if caller.user_id.isdigit() else None,
            action="document.uploaded",
            resource_type="document",
            resource_id=doc_id,
            details={"filename": safe_name, "duplicate_of": dup_doc.document_id if dup_doc else None},
        )
        return record, result


def build_document_preview_payload(doc: DocumentRecord) -> dict[str, Any]:
    """Build a structured dynamic preview payload for PDF, Image, CSV, XLSX, or Text."""
    file_path = Path(doc.storage_path)
    if not file_path.exists():
        raise FileNotFoundError(f"Stored file for '{doc.document_id}' is missing on disk.")

    base: dict[str, Any] = {
        "document_id": doc.document_id,
        "filename": doc.filename,
        "mime_type": doc.mime_type,
        "document_type": doc.document_type,
        "file_size_bytes": file_path.stat().st_size,
        "file_url": f"/api/v1/documents/{doc.document_id}/file",
    }

    if doc.mime_type == "text/csv":
        raw_text = file_path.read_text(encoding="utf-8", errors="replace")
        rows = list(csv.reader(io.StringIO(raw_text)))
        headers = rows[0] if rows else []
        data_rows = rows[1:251] if len(rows) > 1 else []
        base["preview_kind"] = "spreadsheet"
        base["sheets"] = [
            {
                "name": "CSV Data",
                "headers": headers,
                "rows": data_rows,
                "total_rows": max(0, len(rows) - 1),
                "truncated": len(rows) - 1 > 250,
            }
        ]
        return base

    if doc.mime_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":
        wb = load_workbook(io.BytesIO(file_path.read_bytes()), read_only=True, data_only=True)
        sheets: list[dict[str, Any]] = []
        for sheet_name in wb.sheetnames[:10]:
            ws = wb[sheet_name]
            all_rows = [
                ["" if cell is None else str(cell) for cell in row]
                for row in ws.iter_rows(max_row=251, values_only=True)
            ]
            # Trim trailing empty rows
            while all_rows and all(c == "" for c in all_rows[-1]):
                all_rows.pop()
            headers = all_rows[0] if all_rows else []
            data_rows = all_rows[1:251] if len(all_rows) > 1 else []
            sheets.append(
                {
                    "name": sheet_name,
                    "headers": headers,
                    "rows": data_rows,
                    "total_rows": len(data_rows),
                    "truncated": len(all_rows) > 250,
                }
            )
        base["preview_kind"] = "spreadsheet"
        base["sheets"] = sheets
        return base

    if doc.mime_type.startswith("image/"):
        base["preview_kind"] = "image"
        return base

    if doc.mime_type == "application/pdf":
        base["preview_kind"] = "pdf"
        return base

    base["preview_kind"] = "text"
    base["text_content"] = file_path.read_text(encoding="utf-8", errors="replace")[:20000]
    return base
