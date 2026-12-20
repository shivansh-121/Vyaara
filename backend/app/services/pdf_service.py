"""Deterministic ReportLab PDF generation for approved templates (Quotations, Invoices, Shipment Docs)."""

import io
import logging
from decimal import Decimal
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image as RLImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.storage import StorageService
from app.models.crm import Customer
from app.models.document import Document
from app.models.finance import Invoice
from app.models.master import Company, Port
from app.models.pricing import Quotation
from app.models.shipment import Container, Shipment

logger = logging.getLogger("vyaara.pdf")


def _draw_watermark(canvas, doc_obj, watermark_text: str | None):
    if not watermark_text:
        return
    canvas.saveState()
    canvas.setFont("Helvetica-Bold", 32)
    canvas.setFillColor(colors.Color(0.85, 0.15, 0.15, alpha=0.18))
    canvas.translate(A4[0] / 2, A4[1] / 2)
    canvas.rotate(40)
    canvas.drawCentredString(0, 0, watermark_text)
    canvas.restoreState()


def _load_logo_flowable(company: Company) -> RLImage | None:
    if not company.logo_object_key:
        return None
    try:
        raw = StorageService().get_bytes(company.logo_object_key)
        with PILImage.open(io.BytesIO(raw)) as pil_img:
            width_px, height_px = pil_img.size
            if width_px <= 0 or height_px <= 0:
                return None
        max_h = 16 * mm
        max_w = 34 * mm
        ratio = min(max_w / width_px, max_h / height_px)
        return RLImage(io.BytesIO(raw), width=width_px * ratio, height=height_px * ratio)
    except Exception as exc:
        logger.debug("Skipping company logo in PDF header: %s", exc)
        return None


def _append_company_header(story: list, company: Company, styles) -> None:
    company_name = escape(company.legal_name or "[UNCONFIGURED COMPANY - SET IN SYSTEM SETTINGS]")
    details = []
    if company.registered_address:
        details.append(
            f"{company.registered_address} | GSTIN: {company.gstin or 'N/A'} | IEC: {company.iec_code or 'N/A'}"
        )
    text_block = Paragraph(
        f"<b><font size='13'>{company_name}</font></b>"
        + (f"<br/><font size='8'>{escape(' | '.join(details))}</font>" if details else ""),
        styles["Normal"],
    )
    logo = _load_logo_flowable(company)
    if logo is not None:
        hdr = Table([[logo, text_block]], colWidths=[38 * mm, 142 * mm])
        hdr.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ]
            )
        )
        story.append(hdr)
    else:
        story.append(Paragraph(f"<b>{company_name}</b>", styles["Title"]))
        if details:
            story.append(Paragraph(escape(" | ".join(details)), styles["Normal"]))


def generate_quotation_pdf(
    *,
    quotation: Quotation,
    company: Company,
    customer: Customer,
    origin_port: Port,
    dest_port: Port,
) -> bytes:
    buf = io.BytesIO()
    styles = getSampleStyleSheet()
    story = []

    watermark = None
    if quotation.is_test_data:
        watermark = "DEV TEST DATA - NOT A COMMERCIAL OFFER"
    elif not quotation.is_confirmed_offer:
        watermark = "PROVISIONAL / UNVERIFIED ESTIMATE"

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm)
    _append_company_header(story, company, styles)
    story.append(Spacer(1, 6 * mm))
    story.append(
        Paragraph(
            f"<b>FREIGHT QUOTATION: {escape(quotation.quotation_number)} (v{quotation.current_version})</b>",
            styles["Heading2"],
        )
    )
    if not quotation.is_confirmed_offer:
        story.append(
            Paragraph(
                "<font color='red'><b>NOTICE:</b> This document is NOT a confirmed all-inclusive offer "
                f"(Completeness: {escape(quotation.completeness_status)}, Status: {escape(quotation.offer_status)}).</font>",
                styles["Normal"],
            )
        )
    story.append(Spacer(1, 4 * mm))

    meta_rows = [
        ["Customer", customer.legal_name, "Customer Code", customer.customer_code],
        ["Origin Port", f"{origin_port.unlocode} - {origin_port.name}", "Destination Port", f"{dest_port.unlocode} - {dest_port.name}"],
        ["Mode / Type", f"{quotation.transport_mode} / {quotation.shipment_type}", "Incoterm", quotation.incoterm],
        ["Quote Currency", quotation.currency_code, "Valid Until", str(quotation.valid_until)],
        ["Offer Status", quotation.offer_status, "Completeness", quotation.completeness_status],
    ]
    meta_table = Table(meta_rows, colWidths=[30 * mm, 60 * mm, 32 * mm, 58 * mm])
    meta_table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),
                ("BACKGROUND", (2, 0), (2, -1), colors.whitesmoke),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 5 * mm))

    item_rows = [["Code", "Description", "Cat", "Status", "Qty", "Sell", "Tax", "Total"]]
    current_items = [i for i in quotation.items if i.version_no == quotation.current_version]
    for item in current_items:
        item_rows.append(
            [
                item.charge_code,
                item.description[:32],
                item.category[:8],
                item.inclusion_status,
                str(item.quantity),
                f"{item.sell_amount} {quotation.currency_code}",
                str(item.tax_amount),
                f"{item.total_amount}",
            ]
        )
    item_rows.append(["", "", "", "", "", "Subtotal", f"Tax: {quotation.tax_total}", f"Grand: {quotation.grand_total} {quotation.currency_code}"])

    item_table = Table(item_rows, colWidths=[16 * mm, 46 * mm, 18 * mm, 22 * mm, 14 * mm, 24 * mm, 18 * mm, 22 * mm])
    item_table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("BACKGROUND", (0, -1), (-1, -1), colors.whitesmoke),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ]
        )
    )
    story.append(item_table)
    story.append(Spacer(1, 5 * mm))

    story.append(Paragraph("<b>Included Services:</b> " + escape(", ".join(quotation.included_services) or "None"), styles["Normal"]))
    story.append(Paragraph("<b>Excluded Services:</b> " + escape(", ".join(quotation.excluded_services) or "None"), styles["Normal"]))
    story.append(Paragraph(f"<b>Payment Terms:</b> {escape(quotation.payment_terms or 'As agreed')}", styles["Normal"]))
    if quotation.conditions:
        story.append(Paragraph(f"<b>Conditions:</b> {escape(quotation.conditions)}", styles["Normal"]))

    doc.build(
        story,
        onFirstPage=lambda c, d: _draw_watermark(c, d, watermark),
        onLaterPages=lambda c, d: _draw_watermark(c, d, watermark),
    )
    return buf.getvalue()


def generate_shipment_document_pdf(
    *,
    document: Document,
    version_no: int,
    structured_data: dict,
    shipment: Shipment,
    company: Company,
    customer: Customer,
    pol: Port,
    pod: Port,
    containers: list[Container],
) -> bytes:
    buf = io.BytesIO()
    styles = getSampleStyleSheet()
    story = []

    watermark = None
    if shipment.is_test_data:
        watermark = "DEV TEST DATA - NOT OFFICIAL"
    elif document.issuance_status != "OFFICIALLY_ISSUED":
        watermark = f"{document.issuance_status} - NOT AN OFFICIAL DOCUMENT"

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm)
    _append_company_header(story, company, styles)
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph(f"<b>{escape(document.doc_type.replace('_', ' '))} — v{version_no}</b>", styles["Heading2"]))
    story.append(
        Paragraph(
            f"Issuing Authority: {escape(document.issuing_authority)} | Status: <b>{escape(document.issuance_status)}</b> | "
            f"Doc Ref: {escape(document.document_number or 'UNASSIGNED')}",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 5 * mm))

    rows = [
        ["Shipment Ref", shipment.shipment_reference, "Incoterm", shipment.incoterm],
        ["Shipper", shipment.shipper_name, "Consignee", shipment.consignee_name],
        ["Customer", customer.legal_name, "IEC / GSTIN", f"{customer.iec_code or '-'} / {customer.gstin or '-'}"],
        ["Port of Loading", f"{pol.unlocode} - {pol.name}", "Port of Discharge", f"{pod.unlocode} - {pod.name}"],
        ["Vessel / Voyage", f"{shipment.vessel_name or 'TBA'} / {shipment.voyage_number or 'TBA'}", "Booking Ref", shipment.carrier_booking_ref or "TBA"],
        ["Cargo", shipment.cargo_description[:60], "Packages / Gross Kg", f"{shipment.total_packages} / {shipment.total_gross_weight_kg} KG"],
    ]
    tbl = Table(rows, colWidths=[30 * mm, 60 * mm, 32 * mm, 58 * mm])
    tbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8)]))
    story.append(tbl)
    story.append(Spacer(1, 5 * mm))

    if containers:
        c_rows = [["Container No.", "Type", "Seal No.", "Packages", "Gross Weight (KG)", "VGM (KG)"]]
        for c in containers:
            c_rows.append(
                [
                    c.container_number,
                    c.container_type,
                    c.seal_number or "-",
                    str(c.packages_count),
                    str(c.gross_weight_kg),
                    str(c.vgm_weight_kg or "-"),
                ]
            )
        c_tbl = Table(c_rows, colWidths=[34 * mm, 22 * mm, 32 * mm, 24 * mm, 34 * mm, 34 * mm])
        c_tbl.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                ]
            )
        )
        story.append(c_tbl)
        story.append(Spacer(1, 5 * mm))

    if structured_data:
        story.append(Paragraph("<b>Document Specific Fields</b>", styles["Heading3"]))
        for k, v in structured_data.items():
            story.append(Paragraph(f"<b>{escape(str(k))}:</b> {escape(str(v))}", styles["Normal"]))

    story.append(Spacer(1, 6 * mm))
    if document.issuance_status == "OFFICIALLY_ISSUED" and document.signed_by_name:
        sig_date = document.signed_at.strftime("%Y-%m-%d %H:%M UTC") if document.signed_at else "-"
        story.append(
            Paragraph(
                f"<b>Authorized Signatory:</b> {escape(document.signed_by_name)} | "
                f"<b>Issued At:</b> {escape(sig_date)}",
                styles["Normal"],
            )
        )
    else:
        story.append(
            Paragraph(
                "<font color='grey'><b>[UNSIGNED DRAFT]</b> Requires internal approval & authorized signatory before official release.</font>",
                styles["Normal"],
            )
        )

    doc.build(
        story,
        onFirstPage=lambda c, d: _draw_watermark(c, d, watermark),
        onLaterPages=lambda c, d: _draw_watermark(c, d, watermark),
    )
    return buf.getvalue()


def generate_invoice_pdf(*, invoice: Invoice, company: Company, customer: Customer, shipment: Shipment) -> bytes:
    buf = io.BytesIO()
    styles = getSampleStyleSheet()
    story = []

    watermark = "DRAFT INVOICE - NOT ISSUED" if invoice.status == "DRAFT" else None
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm)
    _append_company_header(story, company, styles)
    story.append(Spacer(1, 3 * mm))
    story.append(
        Paragraph(
            f"<b>{escape(invoice.invoice_type.replace('_', ' '))}: {escape(invoice.invoice_number)}</b> ({escape(invoice.status)})",
            styles["Heading2"],
        )
    )
    story.append(
        Paragraph(
            escape(
                f"Customer: {customer.legal_name} | GSTIN: {customer.gstin or 'N/A'} | Shipment: {shipment.shipment_reference}"
            ),
            styles["Normal"],
        )
    )
    gst_meta = f"Tax Regime: {invoice.tax_regime.replace('_', ' ')}"
    if invoice.place_of_supply_state:
        gst_meta += f" | Place of Supply: {invoice.place_of_supply_state}"
    if invoice.lut_number:
        gst_meta += f" | LUT Ref: {invoice.lut_number}"
    story.append(
        Paragraph(
            escape(
                f"Issue Date: {invoice.issue_date} | Due Date: {invoice.due_date} | Currency: {invoice.currency_code} | FX to INR: {invoice.fx_rate_to_inr}"
            ),
            styles["Normal"],
        )
    )
    story.append(Paragraph(escape(gst_meta), styles["Normal"]))
    story.append(Spacer(1, 5 * mm))

    rows = [["Description", "SAC", "Qty", "Rate", "CGST", "SGST", "IGST", "Total"]]
    for it in invoice.items:
        rows.append(
            [
                it.description[:34],
                it.sac_code or "-",
                str(it.quantity),
                str(it.unit_price),
                f"{it.cgst_amount} ({it.cgst_rate_percent}%)",
                f"{it.sgst_amount} ({it.sgst_rate_percent}%)",
                f"{it.igst_amount} ({it.igst_rate_percent}%)",
                f"{it.line_total} {invoice.currency_code}",
            ]
        )
    balance = Decimal(invoice.grand_total) - Decimal(invoice.paid_amount)
    rows.append(["", "", "", "Subtotal", str(invoice.subtotal), "", "", ""])
    rows.append(["", "", "", "CGST Total", str(invoice.cgst_total), "SGST Total", str(invoice.sgst_total), ""])
    rows.append(["", "", "", "IGST Total", str(invoice.igst_total), "Tax Total", str(invoice.tax_total), ""])
    rows.append(["", "", "", "Grand Total", f"{invoice.grand_total} {invoice.currency_code}", "Balance", str(balance), ""])

    tbl = Table(rows, colWidths=[44 * mm, 13 * mm, 12 * mm, 20 * mm, 22 * mm, 22 * mm, 22 * mm, 25 * mm])
    tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(tbl)
    if company.bank_account_number:
        story.append(Spacer(1, 5 * mm))
        story.append(
            Paragraph(
                f"<b>Remittance Bank:</b> {escape(str(company.bank_name or '-'))} | "
                f"Beneficiary: {escape(str(company.bank_account_name or company.legal_name or '-'))} | "
                f"A/C: {escape(str(company.bank_account_number))} | IFSC: {escape(str(company.bank_ifsc or '-'))} | SWIFT: {escape(str(company.bank_swift or '-'))}",
                styles["Normal"],
            )
        )

    doc.build(
        story,
        onFirstPage=lambda c, d: _draw_watermark(c, d, watermark),
        onLaterPages=lambda c, d: _draw_watermark(c, d, watermark),
    )
    return buf.getvalue()
