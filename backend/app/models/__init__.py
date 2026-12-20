"""Import all ORM models so SQLAlchemy metadata and Alembic see the complete schema."""

from app.models.auth import (
    PasswordResetToken,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
    UserSession,
)
from app.models.crm import Customer, CustomerContact, CustomerKycDocument
from app.models.customs import CustomsChecklist, CustomsRecord
from app.models.document import Document, DocumentTemplate, DocumentVersion
from app.models.enquiry import Enquiry, EnquiryAttachment
from app.models.finance import Expense, Invoice, InvoiceItem, Payment, PaymentProof, VendorBill
from app.models.governance import (
    AIExtraction,
    ApprovalRequest,
    AuditLog,
    DeviceToken,
    IntegrationLog,
    Notification,
    OutboxEvent,
)
from app.models.master import (
    CargoCategory,
    Carrier,
    Company,
    Country,
    Currency,
    ExchangeRate,
    HSCode,
    Port,
    Vendor,
)
from app.models.pricing import Quotation, QuotationItem, QuotationVersion, RateCard, RateComponent
from app.models.shipment import Booking, ConsolidationGroup, Container, Shipment, ShipmentMilestone

__all__ = [
    "AIExtraction",
    "ApprovalRequest",
    "AuditLog",
    "Booking",
    "CargoCategory",
    "Carrier",
    "Company",
    "ConsolidationGroup",
    "Container",
    "Country",
    "Currency",
    "Customer",
    "CustomerContact",
    "CustomerKycDocument",
    "CustomsChecklist",
    "CustomsRecord",
    "DeviceToken",
    "Document",
    "DocumentTemplate",
    "DocumentVersion",
    "Enquiry",
    "EnquiryAttachment",
    "ExchangeRate",
    "Expense",
    "HSCode",
    "IntegrationLog",
    "Invoice",
    "InvoiceItem",
    "Notification",
    "OutboxEvent",
    "PasswordResetToken",
    "Payment",
    "PaymentProof",
    "Permission",
    "Port",
    "Quotation",
    "QuotationItem",
    "QuotationVersion",
    "RateCard",
    "RateComponent",
    "Role",
    "RolePermission",
    "Shipment",
    "ShipmentMilestone",
    "User",
    "UserRole",
    "UserSession",
    "Vendor",
    "VendorBill",
]
