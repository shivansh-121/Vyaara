"""Document template, structured document, and version schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DocumentTemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    doc_type: str
    template_code: str
    version: int
    title: str
    issuing_authority: str
    responsible_role: str
    data_source: str
    required_fields: list[str]
    validation_rules: dict
    requires_approval: bool
    requires_signature: bool
    is_active: bool


class DocumentCreate(BaseModel):
    shipment_id: uuid.UUID
    doc_type: str = Field(
        pattern=r"^(COMMERCIAL_INVOICE|PACKING_LIST|SHIPPING_INSTRUCTIONS|SHIPPING_BILL_SUPPORT|HOUSE_BL|MASTER_BL|CERTIFICATE_OF_ORIGIN|VGM_DECLARATION|BOOKING_CONFIRMATION|CARGO_MANIFEST|INSURANCE_CERTIFICATE|E_WAY_BILL|CUSTOMS_SUPPORTING|PROOF_OF_DELIVERY)$"
    )
    document_number: str | None = Field(default=None, max_length=80)
    structured_data: dict = Field(default_factory=dict)
    customer_visible: bool = False


class DocumentVersionCreate(BaseModel):
    document_number: str | None = Field(default=None, max_length=80)
    structured_data: dict = Field(default_factory=dict)
    change_reason: str = Field(min_length=3)


class DocumentIssueRequest(BaseModel):
    document_number: str = Field(min_length=2, max_length=80)
    signed_by_name: str | None = Field(default=None, max_length=160)
    customer_visible: bool = True


class DocumentVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    document_id: uuid.UUID
    version_no: int
    file_name: str
    sha256_hash: str
    structured_data: dict
    validation_warnings: list[str]
    change_reason: str | None = None
    approved_by: uuid.UUID | None = None
    approved_at: datetime | None = None
    created_at: datetime


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    shipment_id: uuid.UUID
    doc_type: str
    document_number: str | None = None
    issuing_authority: str
    responsible_party: str
    data_source: str
    issuance_status: str
    signature_required: bool
    signed_by_name: str | None = None
    signed_at: datetime | None = None
    customer_visible: bool
    current_version: int
    created_at: datetime
    versions: list[DocumentVersionOut] = []
