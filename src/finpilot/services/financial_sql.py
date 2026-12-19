"""Secure Natural-Language-to-SQL service with strict AST validation & org isolation.

Never relies solely on an LLM prompt for database security:
- Validates SQL syntax using `sqlparse`.
- Permits ONLY a single `SELECT` statement.
- Blocks DML/DDL/pragmas/comments/stacked queries.
- Enforces an explicit allowlist of tenant-scoped tables.
- Wraps or rewrites execution with mandatory `organization_id = :org_id` isolation and row limit.
"""

from __future__ import annotations

import re
from typing import Any

import sqlparse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from finpilot.ai.client import GeminiService, get_gemini_service
from finpilot.ai.models import TaskComplexity, ThinkingLevel

ALLOWED_SQL_TABLES = frozenset(
    {
        "transactions",
        "invoices",
        "vendors",
        "customers",
        "expenses",
        "purchase_orders",
        "budgets",
        "payments",
        "reconciliation_records",
        "alerts",
    }
)

FORBIDDEN_KEYWORDS = frozenset(
    {
        "INSERT",
        "UPDATE",
        "DELETE",
        "DROP",
        "ALTER",
        "TRUNCATE",
        "CREATE",
        "REPLACE",
        "ATTACH",
        "DETACH",
        "PRAGMA",
        "EXEC",
        "EXECUTE",
        "GRANT",
        "REVOKE",
        "MERGE",
        "CALL",
        "VACUUM",
    }
)

_TABLE_REF_RE = re.compile(r"\b(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_]*)", re.IGNORECASE)


class SQLValidationError(ValueError):
    """Raised when generated or supplied SQL violates read-only or tenant rules."""


class GeneratedSQLPlan(BaseModel):
    sql: str = Field(description="Single read-only SELECT statement.")
    tables_used: list[str] = Field(default_factory=list)
    explanation: str = Field(default="")


def validate_read_only_sql(sql: str) -> str:
    """Strictly validate that `sql` is a safe single SELECT over allowlisted tables."""
    cleaned = sql.strip()
    if not cleaned:
        raise SQLValidationError("Empty SQL query.")
    if "--" in cleaned or "/*" in cleaned or "*/" in cleaned:
        raise SQLValidationError("SQL comments are forbidden.")

    # Reject multi-statement stacked queries
    stripped_trailing = cleaned.rstrip(";").strip()
    if ";" in stripped_trailing:
        raise SQLValidationError("Stacked/multiple SQL statements are forbidden.")

    parsed = sqlparse.parse(stripped_trailing)
    if len(parsed) != 1:
        raise SQLValidationError("Exactly one SQL statement is permitted.")

    stmt = parsed[0]
    if stmt.get_type() != "SELECT":
        raise SQLValidationError(
            f"Only SELECT statements are permitted; got '{stmt.get_type()}'."
        )

    for token in stmt.flatten():
        upper_val = token.value.upper()
        if upper_val in FORBIDDEN_KEYWORDS:
            raise SQLValidationError(f"Forbidden SQL keyword detected: '{upper_val}'.")

    referenced_tables = _TABLE_REF_RE.findall(stripped_trailing)
    if not referenced_tables:
        raise SQLValidationError("Query must reference at least one allowlisted table.")

    for tbl in referenced_tables:
        if tbl.lower() not in ALLOWED_SQL_TABLES:
            raise SQLValidationError(
                f"Table '{tbl}' is not in the read-only Financial SQL allowlist."
            )

    return stripped_trailing


def execute_org_scoped_sql(
    db: Session,
    *,
    sql: str,
    organization_id: int,
    max_rows: int = 50,
) -> list[dict[str, Any]]:
    """Validate and execute read-only SQL strictly filtered to `organization_id`."""
    safe_sql = validate_read_only_sql(sql)

    # Enforce tenant isolation at execution time regardless of LLM output:
    # We bind `:org_id` and ensure the query explicitly predicates `organization_id = :org_id`
    # or wrap single-table queries safely. Require explicit `organization_id` filter
    # OR inject a safe CTE/subquery filter if single table.
    referenced_tables = _TABLE_REF_RE.findall(safe_sql)
    wrapped_sql = safe_sql
    for tbl in set(referenced_tables):
        # Replace bare table reference with tenant-filtered subquery alias
        pattern = re.compile(rf"\b(FROM|JOIN)\s+{re.escape(tbl)}\b", re.IGNORECASE)
        wrapped_sql = pattern.sub(
            rf"\1 (SELECT * FROM {tbl} WHERE organization_id = :org_id) AS {tbl}",
            wrapped_sql,
        )

    # Enforce row limit cap
    limit_cap = min(max(max_rows, 1), 100)
    if not re.search(r"\bLIMIT\s+\d+\b", wrapped_sql, re.IGNORECASE):
        wrapped_sql = f"{wrapped_sql} LIMIT {limit_cap}"

    result = db.execute(text(wrapped_sql), {"org_id": organization_id})
    columns = list(result.keys())
    return [dict(zip(columns, row)) for row in result.fetchmany(limit_cap)]


class FinancialSQLService:
    """Converts natural language financial questions into validated org-scoped SQL."""

    def __init__(self, gemini_service: GeminiService | None = None) -> None:
        self.gemini_service = gemini_service or get_gemini_service()

    def query_from_natural_language(
        self,
        *,
        db: Session,
        question: str,
        organization_id: int,
        max_rows: int = 25,
    ) -> dict[str, Any]:
        schema_hint = (
            "Allowed read-only tables (all contain organization_id): "
            "transactions(tx_ref, tx_date, tx_type, category, counterparty, description, amount, tax_amount, currency, status, reconciled), "
            "invoices(invoice_number, direction, counterparty_name, issue_date, due_date, subtotal, tax_amount, total_amount, paid_amount, currency, status), "
            "vendors(name, tax_id, payment_terms_days, risk_rating), "
            "customers(name, tax_id, credit_limit, credit_risk_score), "
            "budgets(period_code, category, allocated_amount, currency)."
        )
        plan_resp = self.gemini_service.generate_structured(
            prompt=(
                f"Generate a single SQLite/PostgreSQL compatible SELECT query to answer:\n"
                f"{question}\n\n{schema_hint}\n"
                f"Include WHERE organization_id = {int(organization_id)} and LIMIT {max_rows}."
            ),
            response_schema=GeneratedSQLPlan,
            agent_name="financial_sql",
            system_instruction=(
                "You are FinPilot Financial SQL Agent. Output ONLY a single safe SELECT "
                "query over the allowlisted tables. Never use DML, DDL, comments, or joins "
                "to unlisted tables."
            ),
            task_complexity=TaskComplexity.DEFAULT,
            thinking_level=ThinkingLevel.LOW,
        )
        plan = plan_resp.data
        rows = execute_org_scoped_sql(
            db,
            sql=plan.sql,
            organization_id=organization_id,
            max_rows=max_rows,
        )
        return {
            "question": question,
            "organization_id": organization_id,
            "validated_sql": plan.sql,
            "tables_used": plan.tables_used,
            "row_count": len(rows),
            "rows": rows,
            "explanation": plan.explanation,
            "ai_metadata": plan_resp.metadata.model_dump(mode="json"),
        }
