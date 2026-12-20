"""production_extensions: Indian GST split, payment proofs, LCL consolidations, container detention, device tokens.

Revision ID: 9b2c4e6f1a10
Revises: 03a28d32dc2b
Create Date: 2026-12-20 01:45:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = "9b2c4e6f1a10"
down_revision = "03a28d32dc2b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "consolidation_groups",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("consolidation_ref", sa.String(length=48), nullable=False),
        sa.Column("mbl_number", sa.String(length=64), nullable=True),
        sa.Column("carrier_id", sa.Uuid(), nullable=True),
        sa.Column("pol_id", sa.Uuid(), nullable=False),
        sa.Column("pod_id", sa.Uuid(), nullable=False),
        sa.Column("container_number", sa.String(length=32), nullable=True),
        sa.Column("container_type", sa.String(length=24), nullable=False, server_default="40HC"),
        sa.Column("vessel_name", sa.String(length=160), nullable=True),
        sa.Column("voyage_number", sa.String(length=64), nullable=True),
        sa.Column("etd", sa.DateTime(timezone=True), nullable=True),
        sa.Column("eta", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total_master_cost_inr", sa.Numeric(precision=18, scale=2), nullable=False, server_default="0.00"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="PLANNING"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["carrier_id"], ["carriers.id"], name=op.f("fk_consolidation_groups_carrier_id_carriers"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name=op.f("fk_consolidation_groups_created_by_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["pod_id"], ["ports.id"], name=op.f("fk_consolidation_groups_pod_id_ports"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["pol_id"], ["ports.id"], name=op.f("fk_consolidation_groups_pol_id_ports"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_consolidation_groups")),
        sa.UniqueConstraint("consolidation_ref", name=op.f("uq_consolidation_groups_consolidation_ref")),
    )
    op.create_index(op.f("ix_consolidation_groups_status"), "consolidation_groups", ["status"], unique=False)

    op.create_table(
        "payment_proofs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("submitted_by", sa.Uuid(), nullable=False),
        sa.Column("utr_reference", sa.String(length=120), nullable=False),
        sa.Column("payment_method", sa.String(length=40), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("currency_code", sa.String(length=3), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("receipt_object_key", sa.String(length=512), nullable=True),
        sa.Column("receipt_file_name", sa.String(length=255), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING_VERIFICATION"),
        sa.Column("verified_by", sa.Uuid(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["currency_code"], ["currencies.code"], name=op.f("fk_payment_proofs_currency_code_currencies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], name=op.f("fk_payment_proofs_customer_id_customers"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], name=op.f("fk_payment_proofs_invoice_id_invoices"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"], name=op.f("fk_payment_proofs_submitted_by_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["verified_by"], ["users.id"], name=op.f("fk_payment_proofs_verified_by_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_proofs")),
    )
    op.create_index(op.f("ix_payment_proofs_customer_id"), "payment_proofs", ["customer_id"], unique=False)
    op.create_index(op.f("ix_payment_proofs_invoice_id"), "payment_proofs", ["invoice_id"], unique=False)
    op.create_index(op.f("ix_payment_proofs_status"), "payment_proofs", ["status"], unique=False)

    op.create_table(
        "device_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("platform", sa.String(length=16), nullable=False),
        sa.Column("token", sa.String(length=512), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_device_tokens_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_device_tokens")),
        sa.UniqueConstraint("token", name=op.f("uq_device_tokens_token")),
    )
    op.create_index(op.f("ix_device_tokens_user_id"), "device_tokens", ["user_id"], unique=False)

    op.add_column("shipments", sa.Column("consolidation_group_id", sa.Uuid(), nullable=True))
    op.create_index(op.f("ix_shipments_consolidation_group_id"), "shipments", ["consolidation_group_id"], unique=False)
    op.create_foreign_key(
        op.f("fk_shipments_consolidation_group_id_consolidation_groups"),
        "shipments",
        "consolidation_groups",
        ["consolidation_group_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column("containers", sa.Column("free_days_pol", sa.Integer(), nullable=False, server_default="7"))
    op.add_column("containers", sa.Column("free_days_pod", sa.Integer(), nullable=False, server_default="7"))
    op.add_column("containers", sa.Column("gate_out_empty_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("containers", sa.Column("gate_in_pol_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("containers", sa.Column("discharged_pod_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("containers", sa.Column("empty_returned_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column("invoices", sa.Column("tax_regime", sa.String(length=32), nullable=False, server_default="INTER_STATE_IGST"))
    op.add_column("invoices", sa.Column("place_of_supply_state", sa.String(length=80), nullable=True))
    op.add_column("invoices", sa.Column("lut_number", sa.String(length=64), nullable=True))
    op.add_column("invoices", sa.Column("cgst_total", sa.Numeric(precision=18, scale=2), nullable=False, server_default="0.00"))
    op.add_column("invoices", sa.Column("sgst_total", sa.Numeric(precision=18, scale=2), nullable=False, server_default="0.00"))
    op.add_column("invoices", sa.Column("igst_total", sa.Numeric(precision=18, scale=2), nullable=False, server_default="0.00"))

    op.add_column("invoice_items", sa.Column("cgst_rate_percent", sa.Numeric(precision=6, scale=3), nullable=False, server_default="0.000"))
    op.add_column("invoice_items", sa.Column("cgst_amount", sa.Numeric(precision=18, scale=2), nullable=False, server_default="0.00"))
    op.add_column("invoice_items", sa.Column("sgst_rate_percent", sa.Numeric(precision=6, scale=3), nullable=False, server_default="0.000"))
    op.add_column("invoice_items", sa.Column("sgst_amount", sa.Numeric(precision=18, scale=2), nullable=False, server_default="0.00"))
    op.add_column("invoice_items", sa.Column("igst_rate_percent", sa.Numeric(precision=6, scale=3), nullable=False, server_default="0.000"))
    op.add_column("invoice_items", sa.Column("igst_amount", sa.Numeric(precision=18, scale=2), nullable=False, server_default="0.00"))


def downgrade() -> None:
    op.drop_column("invoice_items", "igst_amount")
    op.drop_column("invoice_items", "igst_rate_percent")
    op.drop_column("invoice_items", "sgst_amount")
    op.drop_column("invoice_items", "sgst_rate_percent")
    op.drop_column("invoice_items", "cgst_amount")
    op.drop_column("invoice_items", "cgst_rate_percent")

    op.drop_column("invoices", "igst_total")
    op.drop_column("invoices", "sgst_total")
    op.drop_column("invoices", "cgst_total")
    op.drop_column("invoices", "lut_number")
    op.drop_column("invoices", "place_of_supply_state")
    op.drop_column("invoices", "tax_regime")

    op.drop_column("containers", "empty_returned_at")
    op.drop_column("containers", "discharged_pod_at")
    op.drop_column("containers", "gate_in_pol_at")
    op.drop_column("containers", "gate_out_empty_at")
    op.drop_column("containers", "free_days_pod")
    op.drop_column("containers", "free_days_pol")

    op.drop_constraint(op.f("fk_shipments_consolidation_group_id_consolidation_groups"), "shipments", type_="foreignkey")
    op.drop_index(op.f("ix_shipments_consolidation_group_id"), table_name="shipments")
    op.drop_column("shipments", "consolidation_group_id")

    op.drop_index(op.f("ix_device_tokens_user_id"), table_name="device_tokens")
    op.drop_table("device_tokens")
    op.drop_index(op.f("ix_payment_proofs_status"), table_name="payment_proofs")
    op.drop_index(op.f("ix_payment_proofs_invoice_id"), table_name="payment_proofs")
    op.drop_index(op.f("ix_payment_proofs_customer_id"), table_name="payment_proofs")
    op.drop_table("payment_proofs")
    op.drop_index(op.f("ix_consolidation_groups_status"), table_name="consolidation_groups")
    op.drop_table("consolidation_groups")
