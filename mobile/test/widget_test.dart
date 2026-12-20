import 'package:decimal/decimal.dart';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:vyaara_customer_app/core/api_client.dart';
import 'package:vyaara_customer_app/core/app_settings_provider.dart';
import 'package:vyaara_customer_app/core/l10n.dart';
import 'package:vyaara_customer_app/core/models.dart';
import 'package:vyaara_customer_app/core/widgets.dart';
import 'package:vyaara_customer_app/features/quotations/quotation_detail_screen.dart';
import 'package:vyaara_customer_app/main.dart';

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
    FlutterSecureStorage.setMockInitialValues({});
  });

  test('InvoiceModel parses monetary values via Decimal without floating point drift', () {
    final inv = InvoiceModel.fromJson({
      'id': 'inv-1',
      'invoice_number': 'INV-000001',
      'invoice_type': 'CUSTOMER_INVOICE',
      'currency_code': 'INR',
      'subtotal': '70000.00',
      'tax_total': '3600.00',
      'grand_total': '73600.00',
      'paid_amount': '40000.00',
      'status': 'PARTIALLY_PAID',
      'issue_date': '2026-12-19',
      'due_date': '2027-01-03',
    });

    expect(inv.grandTotal, Decimal.parse('73600.00'));
    expect(inv.paidAmount, Decimal.parse('40000.00'));
    expect(inv.balance, Decimal.parse('33600.00'));
  });

  test('QuotationModel extracts active version items and confirmation flag', () {
    final quote = QuotationModel.fromJson({
      'id': 'q-1',
      'quotation_number': 'QT-000001',
      'incoterm': 'CIF',
      'currency_code': 'INR',
      'freight_subtotal': '83655.00',
      'origin_subtotal': '20900.00',
      'destination_subtotal': '0.00',
      'other_subtotal': '8800.00',
      'tax_total': '5346.00',
      'grand_total': '118701.00',
      'completeness_status': 'CONTAINS_ESTIMATES',
      'offer_status': 'SENT',
      'is_confirmed_offer': false,
      'valid_until': '2027-01-10',
      'current_version': 2,
      'included_services': ['Ocean Freight'],
      'excluded_services': ['Destination THC'],
      'items': [
        {
          'version_no': 1,
          'charge_code': 'OLD',
          'description': 'Stale v1',
          'category': 'FREIGHT',
          'inclusion_status': 'INCLUDED',
          'source_reference': 'OLD',
          'sell_amount': '100.00',
          'tax_amount': '0.00',
          'total_amount': '100.00',
        },
        {
          'version_no': 2,
          'charge_code': 'OFT',
          'description': 'Ocean Freight',
          'category': 'FREIGHT',
          'inclusion_status': 'ESTIMATED',
          'source_reference': 'MAEU-Q4',
          'sell_amount': '83655.00',
          'tax_amount': '0.00',
          'total_amount': '83655.00',
        },
      ],
    });

    expect(quote.isConfirmedOffer, isFalse);
    expect(quote.items.length, 1);
    expect(quote.items.first.chargeCode, 'OFT');
    expect(quote.items.first.inclusionStatus, 'ESTIMATED');
  });

  testWidgets('App supports Day/Night theme toggle and English, Hindi, Gujarati switching with persistence',
      (tester) async {
    await tester.pumpWidget(const VyaaraCustomerApp());
    await tester.pumpAndSettle();

    expect(find.text('Vyaara Exporter Portal'), findsOneWidget);
    expect(find.text('Sign In'), findsOneWidget);

    // Day Mode by default
    final initialContext = tester.element(find.byType(Scaffold));
    expect(Theme.of(initialContext).brightness, Brightness.light);

    // Toggle to Night Mode
    await tester.tap(find.byKey(const Key('theme_toggle_button')));
    await tester.pumpAndSettle();
    final darkContext = tester.element(find.byType(Scaffold));
    expect(Theme.of(darkContext).brightness, Brightness.dark);

    // Switch to Hindi
    final hiChip = find.text('हिन्दी');
    await tester.ensureVisible(hiChip);
    await tester.tap(hiChip);
    await tester.pumpAndSettle();
    expect(find.text('व्यारा एक्सपोर्टर पोर्टल'), findsOneWidget);
    expect(find.text('साइन इन करें'), findsOneWidget);

    // Switch to Gujarati
    final guChip = find.text('ગુજરાતી');
    await tester.ensureVisible(guChip);
    await tester.tap(guChip);
    await tester.pumpAndSettle();
    expect(find.text('વ્યારા એક્સપોર્ટર પોર્ટલ'), findsOneWidget);
    expect(find.text('સાઇન ઇન કરો'), findsOneWidget);

    // Verify persistence in SharedPreferences
    final prefs = await SharedPreferences.getInstance();
    expect(prefs.getString('vyaara_theme_mode'), 'dark');
    expect(prefs.getString('vyaara_locale_code'), 'gu');
  });

  testWidgets('App restores persisted Night Mode and Hindi preference on launch', (tester) async {
    SharedPreferences.setMockInitialValues({
      'vyaara_theme_mode': 'dark',
      'vyaara_locale_code': 'hi',
    });

    await tester.pumpWidget(const VyaaraCustomerApp());
    await tester.pumpAndSettle();

    expect(find.text('व्यारा एक्सपोर्टर पोर्टल'), findsOneWidget);
    final ctx = tester.element(find.byType(Scaffold));
    expect(Theme.of(ctx).brightness, Brightness.dark);
  });

  testWidgets('QuotationDetailScreen displays provisional notice in English and Gujarati', (tester) async {
    final quote = QuotationModel(
      id: 'q-1',
      quotationNumber: 'QT-000001',
      incoterm: 'CIF',
      currencyCode: 'INR',
      freightSubtotal: Decimal.parse('83655.00'),
      originSubtotal: Decimal.parse('20900.00'),
      destinationSubtotal: Decimal.zero,
      otherSubtotal: Decimal.parse('8800.00'),
      taxTotal: Decimal.parse('5346.00'),
      grandTotal: Decimal.parse('118701.00'),
      completenessStatus: 'CONTAINS_ESTIMATES',
      offerStatus: 'SENT',
      isConfirmedOffer: false,
      validUntil: '2027-01-10',
      currentVersion: 1,
      includedServices: ['Ocean Freight'],
      excludedServices: ['Destination THC'],
      items: [
        QuotationItemModel(
          chargeCode: 'OFT',
          description: 'Ocean Freight',
          category: 'FREIGHT',
          inclusionStatus: 'ESTIMATED',
          sourceReference: 'MAEU-Q4',
          sellAmount: Decimal.parse('83655.00'),
          taxAmount: Decimal.zero,
          totalAmount: Decimal.parse('83655.00'),
        ),
      ],
    );

    final settings = AppSettingsProvider();
    await tester.pumpWidget(
      MultiProvider(
        providers: [
          Provider<ApiClient>(create: (_) => ApiClient()),
          ChangeNotifierProvider<AppSettingsProvider>.value(value: settings),
        ],
        child: Consumer<AppSettingsProvider>(
          builder: (context, s, _) => MaterialApp(
            locale: s.locale,
            supportedLocales: AppLocalizations.supportedLocales,
            localizationsDelegates: AppLocalizations.localizationsDelegates,
            home: QuotationDetailScreen(quotation: quote),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.textContaining('PROVISIONAL NOTICE'), findsOneWidget);
    expect(find.text('Accept Quotation'), findsOneWidget);

    await settings.setLocaleCode('gu');
    await tester.pumpAndSettle();
    expect(find.textContaining('અસ્થાયી સૂચના'), findsOneWidget);
    expect(find.text('ક્વોટેશન સ્વીકારો'), findsOneWidget);
    expect(find.text('સુધારાની વિનંતી કરો'), findsOneWidget);
  });

  test('InvoiceModel parses GST breakup and PaymentProofModel parses UTR remittance record', () {
    final inv = InvoiceModel.fromJson({
      'id': 'inv-gst-1',
      'invoice_number': 'INV-000010',
      'invoice_type': 'CUSTOMER_INVOICE',
      'currency_code': 'INR',
      'tax_regime': 'INTRA_STATE_CGST_SGST',
      'cgst_total': '900.00',
      'sgst_total': '900.00',
      'igst_total': '0.00',
      'subtotal': '10000.00',
      'tax_total': '1800.00',
      'grand_total': '11800.00',
      'paid_amount': '0.00',
      'status': 'ISSUED',
      'issue_date': '2026-12-20',
      'due_date': '2027-01-04',
    });

    expect(inv.taxRegime, 'INTRA_STATE_CGST_SGST');
    expect(inv.cgstTotal, Decimal.parse('900.00'));
    expect(inv.sgstTotal, Decimal.parse('900.00'));
    expect(inv.igstTotal, Decimal.zero);

    final proof = PaymentProofModel.fromJson({
      'id': 'prf-1',
      'invoice_id': 'inv-gst-1',
      'utr_reference': 'HDFC20261220UTR',
      'payment_method': 'NEFT',
      'amount': '11800.00',
      'currency_code': 'INR',
      'payment_date': '2026-12-20',
      'receipt_file_name': 'advice.pdf',
      'status': 'PENDING_VERIFICATION',
    });
    expect(proof.amount, Decimal.parse('11800.00'));
    expect(proof.status, 'PENDING_VERIFICATION');
    expect(proof.receiptFileName, 'advice.pdf');
  });

  testWidgets('SearchFilterBar filters and localizes across English, Hindi, and Gujarati', (tester) async {
    String searchVal = '';
    String selectedStatus = 'ALL';
    final settings = AppSettingsProvider();

    await tester.pumpWidget(
      ChangeNotifierProvider<AppSettingsProvider>.value(
        value: settings,
        child: Consumer<AppSettingsProvider>(
          builder: (context, s, _) => MaterialApp(
            locale: s.locale,
            supportedLocales: AppLocalizations.supportedLocales,
            localizationsDelegates: AppLocalizations.localizationsDelegates,
            home: Scaffold(
              body: StatefulBuilder(
                builder: (context, setLocalState) => SearchFilterBar(
                  searchQuery: searchVal,
                  onSearchChanged: (v) => setLocalState(() => searchVal = v),
                  selectedStatus: selectedStatus,
                  statusOptions: const ['ISSUED', 'PAID'],
                  onStatusChanged: (v) => setLocalState(() => selectedStatus = v),
                ),
              ),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.enterText(find.byKey(const Key('search_filter_input')), 'INV-10');
    expect(searchVal, 'INV-10');

    await tester.tap(find.text('PAID'));
    await tester.pumpAndSettle();
    expect(selectedStatus, 'PAID');

    await settings.setLocaleCode('hi');
    await tester.pumpAndSettle();
    expect(find.text('सभी'), findsOneWidget);
    expect(find.text('भुगतान पूर्ण'), findsOneWidget);

    await settings.setLocaleCode('gu');
    await tester.pumpAndSettle();
    expect(find.text('બધું'), findsOneWidget);
    expect(find.text('ચૂકતે'), findsOneWidget);
  });
}
