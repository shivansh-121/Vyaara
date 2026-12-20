import 'package:decimal/decimal.dart';

Decimal parseDecimal(dynamic raw) {
  if (raw == null) return Decimal.zero;
  return Decimal.tryParse(raw.toString()) ?? Decimal.zero;
}

class CustomerUser {
  final String id;
  final String email;
  final String fullName;
  final String? customerId;
  final List<String> roles;

  CustomerUser({
    required this.id,
    required this.email,
    required this.fullName,
    required this.customerId,
    required this.roles,
  });

  factory CustomerUser.fromJson(Map<String, dynamic> j) => CustomerUser(
        id: j['id'].toString(),
        email: j['email'].toString(),
        fullName: j['full_name'].toString(),
        customerId: j['customer_id']?.toString(),
        roles: (j['roles'] as List? ?? []).map((e) => e.toString()).toList(),
      );
}

class PortModel {
  final String id;
  final String unlocode;
  final String name;
  final String city;
  final String countryCode;

  PortModel({
    required this.id,
    required this.unlocode,
    required this.name,
    required this.city,
    required this.countryCode,
  });

  factory PortModel.fromJson(Map<String, dynamic> j) => PortModel(
        id: j['id'].toString(),
        unlocode: j['unlocode'].toString(),
        name: j['name'].toString(),
        city: j['city'].toString(),
        countryCode: j['country_code'].toString(),
      );
}

class EnquiryAttachmentModel {
  final String id;
  final String attachmentType;
  final String fileName;
  final String sha256Hash;

  EnquiryAttachmentModel({
    required this.id,
    required this.attachmentType,
    required this.fileName,
    required this.sha256Hash,
  });

  factory EnquiryAttachmentModel.fromJson(Map<String, dynamic> j) => EnquiryAttachmentModel(
        id: j['id'].toString(),
        attachmentType: j['attachment_type'].toString(),
        fileName: j['file_name'].toString(),
        sha256Hash: j['sha256_hash'].toString(),
      );
}

class EnquiryModel {
  final String id;
  final String enquiryNumber;
  final String shipperName;
  final String consigneeName;
  final String originCity;
  final String destinationCity;
  final String shipmentType;
  final String cargoDescription;
  final String? hsCode;
  final int packageCount;
  final Decimal grossWeightKg;
  final Decimal netWeightKg;
  final String? containerType;
  final int containerCount;
  final String incoterm;
  final String status;
  final List<EnquiryAttachmentModel> attachments;

  int get attachmentCount => attachments.length;

  EnquiryModel({
    required this.id,
    required this.enquiryNumber,
    required this.shipperName,
    required this.consigneeName,
    required this.originCity,
    required this.destinationCity,
    required this.shipmentType,
    required this.cargoDescription,
    this.hsCode,
    required this.packageCount,
    required this.grossWeightKg,
    required this.netWeightKg,
    this.containerType,
    required this.containerCount,
    required this.incoterm,
    required this.status,
    required this.attachments,
  });

  factory EnquiryModel.fromJson(Map<String, dynamic> j) => EnquiryModel(
        id: j['id'].toString(),
        enquiryNumber: j['enquiry_number'].toString(),
        shipperName: j['shipper_name'].toString(),
        consigneeName: j['consignee_name'].toString(),
        originCity: j['origin_city'].toString(),
        destinationCity: j['destination_city'].toString(),
        shipmentType: j['shipment_type'].toString(),
        cargoDescription: j['cargo_description'].toString(),
        hsCode: j['hs_code']?.toString(),
        packageCount: (j['package_count'] as num).toInt(),
        grossWeightKg: parseDecimal(j['gross_weight_kg']),
        netWeightKg: parseDecimal(j['net_weight_kg']),
        containerType: j['container_type']?.toString(),
        containerCount: (j['container_count'] as num).toInt(),
        incoterm: j['incoterm'].toString(),
        status: j['status'].toString(),
        attachments: (j['attachments'] as List? ?? [])
            .map((a) => EnquiryAttachmentModel.fromJson(Map<String, dynamic>.from(a)))
            .toList(),
      );
}

class QuotationItemModel {
  final String chargeCode;
  final String description;
  final String category;
  final String inclusionStatus;
  final String sourceReference;
  final Decimal sellAmount;
  final Decimal taxAmount;
  final Decimal totalAmount;

  QuotationItemModel({
    required this.chargeCode,
    required this.description,
    required this.category,
    required this.inclusionStatus,
    required this.sourceReference,
    required this.sellAmount,
    required this.taxAmount,
    required this.totalAmount,
  });

  factory QuotationItemModel.fromJson(Map<String, dynamic> j) => QuotationItemModel(
        chargeCode: j['charge_code'].toString(),
        description: j['description'].toString(),
        category: j['category'].toString(),
        inclusionStatus: j['inclusion_status'].toString(),
        sourceReference: j['source_reference'].toString(),
        sellAmount: parseDecimal(j['sell_amount']),
        taxAmount: parseDecimal(j['tax_amount']),
        totalAmount: parseDecimal(j['total_amount']),
      );
}

class QuotationModel {
  final String id;
  final String quotationNumber;
  final String incoterm;
  final String currencyCode;
  final Decimal freightSubtotal;
  final Decimal originSubtotal;
  final Decimal destinationSubtotal;
  final Decimal otherSubtotal;
  final Decimal taxTotal;
  final Decimal grandTotal;
  final String completenessStatus;
  final String offerStatus;
  final bool isConfirmedOffer;
  final String validUntil;
  final String? paymentTerms;
  final int currentVersion;
  final List<String> includedServices;
  final List<String> excludedServices;
  final List<QuotationItemModel> items;

  QuotationModel({
    required this.id,
    required this.quotationNumber,
    required this.incoterm,
    required this.currencyCode,
    required this.freightSubtotal,
    required this.originSubtotal,
    required this.destinationSubtotal,
    required this.otherSubtotal,
    required this.taxTotal,
    required this.grandTotal,
    required this.completenessStatus,
    required this.offerStatus,
    required this.isConfirmedOffer,
    required this.validUntil,
    this.paymentTerms,
    required this.currentVersion,
    required this.includedServices,
    required this.excludedServices,
    required this.items,
  });

  factory QuotationModel.fromJson(Map<String, dynamic> j) {
    final ver = (j['current_version'] as num).toInt();
    final rawItems = (j['items'] as List? ?? [])
        .where((it) => (it['version_no'] as num?)?.toInt() == ver)
        .map((it) => QuotationItemModel.fromJson(Map<String, dynamic>.from(it)))
        .toList();
    return QuotationModel(
      id: j['id'].toString(),
      quotationNumber: j['quotation_number'].toString(),
      incoterm: j['incoterm'].toString(),
      currencyCode: j['currency_code'].toString(),
      freightSubtotal: parseDecimal(j['freight_subtotal']),
      originSubtotal: parseDecimal(j['origin_subtotal']),
      destinationSubtotal: parseDecimal(j['destination_subtotal']),
      otherSubtotal: parseDecimal(j['other_subtotal']),
      taxTotal: parseDecimal(j['tax_total']),
      grandTotal: parseDecimal(j['grand_total']),
      completenessStatus: j['completeness_status'].toString(),
      offerStatus: j['offer_status'].toString(),
      isConfirmedOffer: j['is_confirmed_offer'] == true,
      validUntil: j['valid_until'].toString(),
      paymentTerms: j['payment_terms']?.toString(),
      currentVersion: ver,
      includedServices: (j['included_services'] as List? ?? []).map((e) => e.toString()).toList(),
      excludedServices: (j['excluded_services'] as List? ?? []).map((e) => e.toString()).toList(),
      items: rawItems,
    );
  }
}

class ShipmentModel {
  final String id;
  final String shipmentReference;
  final String shipperName;
  final String consigneeName;
  final String originCity;
  final String destinationCity;
  final String incoterm;
  final String? vesselName;
  final String? voyageNumber;
  final String? carrierBookingRef;
  final String? etd;
  final String? eta;
  final String status;
  final String cargoDescription;
  final int totalPackages;
  final Decimal totalGrossWeightKg;
  final List<Map<String, dynamic>> containers;
  final List<Map<String, dynamic>> milestones;

  ShipmentModel({
    required this.id,
    required this.shipmentReference,
    required this.shipperName,
    required this.consigneeName,
    required this.originCity,
    required this.destinationCity,
    required this.incoterm,
    this.vesselName,
    this.voyageNumber,
    this.carrierBookingRef,
    this.etd,
    this.eta,
    required this.status,
    required this.cargoDescription,
    required this.totalPackages,
    required this.totalGrossWeightKg,
    required this.containers,
    required this.milestones,
  });

  factory ShipmentModel.fromJson(Map<String, dynamic> j) => ShipmentModel(
        id: j['id'].toString(),
        shipmentReference: j['shipment_reference'].toString(),
        shipperName: j['shipper_name'].toString(),
        consigneeName: j['consignee_name'].toString(),
        originCity: j['origin_city'].toString(),
        destinationCity: j['destination_city'].toString(),
        incoterm: j['incoterm'].toString(),
        vesselName: j['vessel_name']?.toString(),
        voyageNumber: j['voyage_number']?.toString(),
        carrierBookingRef: j['carrier_booking_ref']?.toString(),
        etd: j['etd']?.toString(),
        eta: j['eta']?.toString(),
        status: j['status'].toString(),
        cargoDescription: j['cargo_description'].toString(),
        totalPackages: (j['total_packages'] as num).toInt(),
        totalGrossWeightKg: parseDecimal(j['total_gross_weight_kg']),
        containers: (j['containers'] as List? ?? []).map((e) => Map<String, dynamic>.from(e)).toList(),
        milestones: (j['milestones'] as List? ?? []).map((e) => Map<String, dynamic>.from(e)).toList(),
      );
}

class InvoiceModel {
  final String id;
  final String invoiceNumber;
  final String invoiceType;
  final String currencyCode;
  final String taxRegime;
  final String? lutNumber;
  final Decimal cgstTotal;
  final Decimal sgstTotal;
  final Decimal igstTotal;
  final Decimal subtotal;
  final Decimal taxTotal;
  final Decimal grandTotal;
  final Decimal paidAmount;
  final String status;
  final String issueDate;
  final String dueDate;

  InvoiceModel({
    required this.id,
    required this.invoiceNumber,
    required this.invoiceType,
    required this.currencyCode,
    this.taxRegime = 'INTER_STATE_IGST',
    this.lutNumber,
    Decimal? cgstTotal,
    Decimal? sgstTotal,
    Decimal? igstTotal,
    required this.subtotal,
    required this.taxTotal,
    required this.grandTotal,
    required this.paidAmount,
    required this.status,
    required this.issueDate,
    required this.dueDate,
  })  : cgstTotal = cgstTotal ?? Decimal.zero,
        sgstTotal = sgstTotal ?? Decimal.zero,
        igstTotal = igstTotal ?? Decimal.zero;

  Decimal get balance => grandTotal - paidAmount;

  factory InvoiceModel.fromJson(Map<String, dynamic> j) => InvoiceModel(
        id: j['id'].toString(),
        invoiceNumber: j['invoice_number'].toString(),
        invoiceType: j['invoice_type'].toString(),
        currencyCode: j['currency_code'].toString(),
        taxRegime: (j['tax_regime'] ?? 'INTER_STATE_IGST').toString(),
        lutNumber: j['lut_number']?.toString(),
        cgstTotal: parseDecimal(j['cgst_total']),
        sgstTotal: parseDecimal(j['sgst_total']),
        igstTotal: parseDecimal(j['igst_total']),
        subtotal: parseDecimal(j['subtotal']),
        taxTotal: parseDecimal(j['tax_total']),
        grandTotal: parseDecimal(j['grand_total']),
        paidAmount: parseDecimal(j['paid_amount']),
        status: j['status'].toString(),
        issueDate: j['issue_date'].toString(),
        dueDate: j['due_date'].toString(),
      );
}

class PaymentProofModel {
  final String id;
  final String invoiceId;
  final String utrReference;
  final String paymentMethod;
  final Decimal amount;
  final String currencyCode;
  final String paymentDate;
  final String? receiptFileName;
  final String status;
  final String? rejectionReason;

  PaymentProofModel({
    required this.id,
    required this.invoiceId,
    required this.utrReference,
    required this.paymentMethod,
    required this.amount,
    required this.currencyCode,
    required this.paymentDate,
    this.receiptFileName,
    required this.status,
    this.rejectionReason,
  });

  factory PaymentProofModel.fromJson(Map<String, dynamic> j) => PaymentProofModel(
        id: j['id'].toString(),
        invoiceId: j['invoice_id'].toString(),
        utrReference: j['utr_reference'].toString(),
        paymentMethod: j['payment_method'].toString(),
        amount: parseDecimal(j['amount']),
        currencyCode: j['currency_code'].toString(),
        paymentDate: j['payment_date'].toString(),
        receiptFileName: j['receipt_file_name']?.toString(),
        status: j['status'].toString(),
        rejectionReason: j['rejection_reason']?.toString(),
      );
}
