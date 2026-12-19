"""Multi-tenant deterministic seed dataset for FinPilot AI."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from finpilot.db.models import (
    Account,
    BankAccount,
    BankStatementLine,
    Budget,
    Customer,
    FinancialMemoryRecord,
    FinancialPeriod,
    InvoiceItem,
    InvoiceRecord,
    Organization,
    Permission,
    Role,
    RolePermission,
    TransactionRecord,
    User,
    Vendor,
    Workflow,
)
from finpilot.security.auth import ALL_PERMISSIONS, ROLE_PERMISSIONS, hash_password


def seed_sample_data(db: Session) -> None:
    """Populate roles, permissions, multi-tenant orgs, users, and financial data if empty."""
    existing_org = db.scalar(select(Organization.id).limit(1))
    if existing_org is not None:
        return

    # 1. Roles & Permissions
    perm_map: dict[str, Permission] = {}
    for code in ALL_PERMISSIONS:
        perm = Permission(code=code, description=f"Permission: {code}")
        db.add(perm)
        perm_map[code] = perm
    db.flush()

    role_map: dict[str, Role] = {}
    for role_name, perm_codes in ROLE_PERMISSIONS.items():
        role = Role(name=role_name, description=f"FinPilot role: {role_name}")
        db.add(role)
        db.flush()
        role_map[role_name] = role
        for code in perm_codes:
            db.add(RolePermission(role_id=role.id, permission_id=perm_map[code].id))

    # 2. Two Organizations (Org 1 primary demo, Org 2 isolated second tenant)
    org1 = Organization(
        org_code="finpilot-demo",
        name="FinPilot Demo Corp",
        default_currency="USD",
        tax_id="29AABCU9603R1ZM",
    )
    org2 = Organization(
        org_code="acme-isolated",
        name="Acme Isolated Holdings",
        default_currency="INR",
        tax_id="27AABCA1234F1Z5",
    )
    db.add_all([org1, org2])
    db.flush()

    # 3. Demo Users
    db.add_all(
        [
            User(
                organization_id=org1.id,
                role_id=role_map["cfo"].id,
                email="cfo@finpilot.demo",
                full_name="Aarav Mehta (CFO)",
                password_hash=hash_password("FinPilotDemo!2026"),
            ),
            User(
                organization_id=org1.id,
                role_id=role_map["viewer"].id,
                email="viewer@finpilot.demo",
                full_name="Read Only Viewer",
                password_hash=hash_password("ViewerPass!2026"),
            ),
            User(
                organization_id=org2.id,
                role_id=role_map["cfo"].id,
                email="cfo@acme-isolated.demo",
                full_name="Tenant Two CFO",
                password_hash=hash_password("TenantTwo!2026"),
            ),
        ]
    )

    # 4. Financial Periods & Chart of Accounts for Org 1
    db.add(
        FinancialPeriod(
            organization_id=org1.id,
            period_code="2026-Q4",
            start_date=date(2026, 10, 1),
            end_date=date(2026, 12, 31),
            status="open",
        )
    )
    acct_cash = Account(
        organization_id=org1.id,
        account_code="1000",
        name="Cash & Equivalents",
        account_type="asset",
        currency="USD",
    )
    acct_rev = Account(
        organization_id=org1.id,
        account_code="4000",
        name="SaaS & Consulting Revenue",
        account_type="revenue",
        currency="USD",
    )
    acct_exp = Account(
        organization_id=org1.id,
        account_code="5000",
        name="Operating Expenses",
        account_type="expense",
        currency="USD",
    )
    db.add_all([acct_cash, acct_rev, acct_exp])
    db.flush()

    # 5. Vendors & Customers
    v_apex = Vendor(
        organization_id=org1.id,
        name="Apex Media Group",
        tax_id="29APEXM1234A1Z1",
        email="billing@apexmedia.example",
        payment_terms_days=30,
        risk_rating="medium",
    )
    v_gcp = Vendor(
        organization_id=org1.id,
        name="Google Cloud",
        tax_id="29GOOGC9999B1Z2",
        email="cloud-billing@google.example",
        payment_terms_days=30,
        risk_rating="low",
    )
    c_acme = Customer(
        organization_id=org1.id,
        name="Acme Corp",
        tax_id="27ACMEC1111C1Z3",
        email="ap@acmecorp.example",
        credit_limit=Decimal("100000.00"),
        credit_risk_score="low",
    )
    c_northstar = Customer(
        organization_id=org1.id,
        name="Northstar Retail",
        tax_id="27NORTH2222D1Z4",
        email="finance@northstar.example",
        credit_limit=Decimal("50000.00"),
        credit_risk_score="medium",
    )
    db.add_all([v_apex, v_gcp, c_acme, c_northstar])
    db.flush()

    bank_acct = BankAccount(
        organization_id=org1.id,
        account_name="Mercury Operating",
        bank_name="Mercury Bank",
        masked_number="****4821",
        currency="USD",
        current_balance=Decimal("185000.00"),
    )
    db.add(bank_acct)
    db.flush()

    # 6. Transactions (Org 1: matches deterministic test totals)
    transactions = [
        TransactionRecord(
            organization_id=org1.id,
            account_id=acct_rev.id,
            bank_account_id=bank_acct.id,
            tx_ref="TX-1001",
            tx_date=date(2026, 10, 5),
            tx_type="revenue",
            category="saas_subscription",
            counterparty="Acme Corp",
            description="Enterprise annual subscription Q4",
            amount=Decimal("45000.00"),
            tax_amount=Decimal("4050.00"),
            status="posted",
            reconciled=True,
            bank_ref="BNK-9001",
        ),
        TransactionRecord(
            organization_id=org1.id,
            account_id=acct_rev.id,
            bank_account_id=bank_acct.id,
            tx_ref="TX-1002",
            tx_date=date(2026, 10, 12),
            tx_type="revenue",
            category="consulting",
            counterparty="Northstar Retail",
            description="Implementation milestone 2",
            amount=Decimal("28000.00"),
            tax_amount=Decimal("2520.00"),
            status="posted",
            reconciled=True,
            bank_ref="BNK-9002",
        ),
        TransactionRecord(
            organization_id=org1.id,
            account_id=acct_exp.id,
            bank_account_id=bank_acct.id,
            tx_ref="TX-1003",
            tx_date=date(2026, 10, 18),
            tx_type="expense",
            category="cloud_infrastructure",
            counterparty="Google Cloud",
            description="GCP compute & BigQuery Oct",
            amount=Decimal("6200.00"),
            tax_amount=Decimal("0.00"),
            status="posted",
            reconciled=True,
            bank_ref="BNK-9003",
        ),
        TransactionRecord(
            organization_id=org1.id,
            account_id=acct_exp.id,
            bank_account_id=bank_acct.id,
            tx_ref="TX-1004",
            tx_date=date(2026, 11, 2),
            tx_type="expense",
            category="payroll",
            counterparty="Gusto Payroll",
            description="November engineering payroll",
            amount=Decimal("24500.00"),
            tax_amount=Decimal("3675.00"),
            status="posted",
            reconciled=True,
            bank_ref="BNK-9004",
        ),
        TransactionRecord(
            organization_id=org1.id,
            account_id=acct_rev.id,
            bank_account_id=bank_acct.id,
            tx_ref="TX-1005",
            tx_date=date(2026, 11, 14),
            tx_type="revenue",
            category="saas_subscription",
            counterparty="BlueWave Logistics",
            description="Enterprise monthly tier",
            amount=Decimal("32000.00"),
            tax_amount=Decimal("2880.00"),
            status="posted",
            reconciled=False,
            bank_ref=None,
        ),
        TransactionRecord(
            organization_id=org1.id,
            account_id=acct_exp.id,
            bank_account_id=bank_acct.id,
            tx_ref="TX-1006",
            tx_date=date(2026, 11, 20),
            tx_type="expense",
            category="marketing",
            counterparty="Apex Media Group",
            description="DevFest sponsorship & digital ads",
            amount=Decimal("9800.00"),
            tax_amount=Decimal("882.00"),
            status="flagged",
            reconciled=False,
            bank_ref=None,
        ),
        TransactionRecord(
            organization_id=org1.id,
            account_id=acct_cash.id,
            bank_account_id=bank_acct.id,
            tx_ref="TX-1007",
            tx_date=date(2026, 12, 1),
            tx_type="asset",
            category="cash_and_equivalents",
            counterparty="Mercury Bank",
            description="Operating cash reserve",
            amount=Decimal("185000.00"),
            tax_amount=Decimal("0.00"),
            status="posted",
            reconciled=True,
            bank_ref=None,
        ),
        TransactionRecord(
            organization_id=org1.id,
            tx_ref="TX-1008",
            tx_date=date(2026, 12, 3),
            tx_type="liability",
            category="short_term_debt",
            counterparty="Venture Credit Line",
            description="Revolving credit balance",
            amount=Decimal("35000.00"),
            tax_amount=Decimal("0.00"),
            status="posted",
            reconciled=True,
            bank_ref=None,
        ),
        # Org 2 isolated transaction (must NEVER leak to Org 1)
        TransactionRecord(
            organization_id=org2.id,
            tx_ref="TX-ORG2-999",
            tx_date=date(2026, 12, 5),
            tx_type="revenue",
            category="consulting",
            counterparty="Secret Org2 Client",
            description="Confidential Org 2 retainer",
            amount=Decimal("999000.00"),
            tax_amount=Decimal("0.00"),
            currency="INR",
            status="posted",
            reconciled=True,
            bank_ref=None,
        ),
    ]
    db.add_all(transactions)
    db.flush()

    # 7. Invoices + Items
    inv1 = InvoiceRecord(
        organization_id=org1.id,
        vendor_id=v_apex.id,
        invoice_number="INV-2026-001",
        direction="payable",
        counterparty_name="Apex Media Group",
        counterparty_tax_id=v_apex.tax_id,
        issue_date=date(2026, 11, 15),
        due_date=date(2026, 12, 15),
        subtotal=Decimal("9000.00"),
        tax_rate_pct=Decimal("8.89"),
        tax_amount=Decimal("800.00"),
        total_amount=Decimal("9800.00"),
        status="open",
        fingerprint="apex_media_group|9800.00",
    )
    inv1_dup = InvoiceRecord(
        organization_id=org1.id,
        vendor_id=v_apex.id,
        invoice_number="INV-2026-001-DUP",
        direction="payable",
        counterparty_name="Apex Media Group",
        counterparty_tax_id=v_apex.tax_id,
        issue_date=date(2026, 11, 16),
        due_date=date(2026, 12, 15),
        subtotal=Decimal("9000.00"),
        tax_rate_pct=Decimal("8.89"),
        tax_amount=Decimal("800.00"),
        total_amount=Decimal("9800.00"),
        status="disputed",
        fingerprint="apex_media_group|9800.00",
    )
    inv2 = InvoiceRecord(
        organization_id=org1.id,
        vendor_id=v_gcp.id,
        invoice_number="INV-2026-002",
        direction="payable",
        counterparty_name="Google Cloud",
        counterparty_tax_id=v_gcp.tax_id,
        issue_date=date(2026, 11, 1),
        due_date=date(2026, 11, 30),
        subtotal=Decimal("6200.00"),
        tax_rate_pct=Decimal("0.00"),
        tax_amount=Decimal("0.00"),
        total_amount=Decimal("6200.00"),
        paid_amount=Decimal("6200.00"),
        status="paid",
        fingerprint="google_cloud|6200.00",
    )
    ar1 = InvoiceRecord(
        organization_id=org1.id,
        customer_id=c_acme.id,
        invoice_number="AR-2026-101",
        direction="receivable",
        counterparty_name="Acme Corp",
        counterparty_tax_id=c_acme.tax_id,
        issue_date=date(2026, 10, 1),
        due_date=date(2026, 10, 31),
        subtotal=Decimal("41000.00"),
        tax_rate_pct=Decimal("9.76"),
        tax_amount=Decimal("4000.00"),
        total_amount=Decimal("45000.00"),
        paid_amount=Decimal("45000.00"),
        status="paid",
        fingerprint="acme_corp|45000.00",
    )
    ar2 = InvoiceRecord(
        organization_id=org1.id,
        customer_id=c_northstar.id,
        invoice_number="AR-2026-102",
        direction="receivable",
        counterparty_name="Northstar Retail",
        counterparty_tax_id=c_northstar.tax_id,
        issue_date=date(2026, 11, 10),
        due_date=date(2026, 12, 10),
        subtotal=Decimal("20000.00"),
        tax_rate_pct=Decimal("9.00"),
        tax_amount=Decimal("1800.00"),
        total_amount=Decimal("21800.00"),
        status="overdue",
        fingerprint="northstar_retail|21800.00",
    )
    db.add_all([inv1, inv1_dup, inv2, ar1, ar2])
    db.flush()

    db.add(
        InvoiceItem(
            invoice_id=inv1.id,
            description="DevFest Sponsorship Package",
            quantity=Decimal("1.00"),
            unit_price=Decimal("9000.00"),
            tax_amount=Decimal("800.00"),
            line_total=Decimal("9800.00"),
        )
    )

    # 8. Bank Statement Lines
    db.add_all(
        [
            BankStatementLine(
                organization_id=org1.id,
                bank_account_id=bank_acct.id,
                bank_ref="BNK-9001",
                posted_date=date(2026, 10, 6),
                counterparty="Acme Corp",
                amount=Decimal("45000.00"),
                memo="ACH ACME CORP Q4",
                matched_tx_ref="TX-1001",
            ),
            BankStatementLine(
                organization_id=org1.id,
                bank_account_id=bank_acct.id,
                bank_ref="BNK-9002",
                posted_date=date(2026, 10, 13),
                counterparty="Northstar Retail",
                amount=Decimal("28000.00"),
                memo="WIRE NORTHSTAR",
                matched_tx_ref="TX-1002",
            ),
            BankStatementLine(
                organization_id=org1.id,
                bank_account_id=bank_acct.id,
                bank_ref="BNK-9003",
                posted_date=date(2026, 10, 19),
                counterparty="Google Cloud",
                amount=Decimal("-6200.00"),
                memo="GCP BILLING",
                matched_tx_ref="TX-1003",
            ),
            BankStatementLine(
                organization_id=org1.id,
                bank_account_id=bank_acct.id,
                bank_ref="BNK-9004",
                posted_date=date(2026, 11, 2),
                counterparty="Gusto Payroll",
                amount=Decimal("-24500.00"),
                memo="GUSTO PAYROLL",
                matched_tx_ref="TX-1004",
            ),
            BankStatementLine(
                organization_id=org1.id,
                bank_account_id=bank_acct.id,
                bank_ref="BNK-9005",
                posted_date=date(2026, 11, 15),
                counterparty="BlueWave Logistics",
                amount=Decimal("31500.00"),
                memo="WIRE BLUEWAVE INV",
                matched_tx_ref=None,
            ),
        ]
    )

    # 9. Budgets, Workflows, Financial Memory
    db.add_all(
        [
            Budget(
                organization_id=org1.id,
                period_code="2026-Q4",
                category="cloud_infrastructure",
                allocated_amount=Decimal("8000.00"),
            ),
            Budget(
                organization_id=org1.id,
                period_code="2026-Q4",
                category="marketing",
                allocated_amount=Decimal("7500.00"),  # over budget ($9,800 actual)
            ),
            Budget(
                organization_id=org1.id,
                period_code="2026-Q4",
                category="payroll",
                allocated_amount=Decimal("30000.00"),
            ),
            Workflow(
                organization_id=org1.id,
                workflow_key="wf_month_end_close",
                name="Month-End Closing & Reconciliation",
                trigger_type="manual_or_schedule",
                agent_id="month_end_closing",
                requires_approval=True,
            ),
            Workflow(
                organization_id=org1.id,
                workflow_key="wf_duplicate_invoice_guard",
                name="Duplicate Invoice Guard",
                trigger_type="invoice_upload",
                agent_id="fraud_investigation",
                requires_approval=True,
            ),
            FinancialMemoryRecord(
                organization_id=org1.id,
                memory_key="fiscal_policy",
                topic="accounting",
                content=(
                    "FinPilot Demo Corp uses accrual accounting with USD reporting currency, "
                    "standard GST/sales tax tracking, and requires CFO approval for vendor "
                    "disbursements above $5,000."
                ),
            ),
            FinancialMemoryRecord(
                organization_id=org1.id,
                memory_key="cash_target",
                topic="treasury",
                content="Minimum operating cash buffer target is $100,000 (at least 3 months runway).",
            ),
        ]
    )
    db.commit()
