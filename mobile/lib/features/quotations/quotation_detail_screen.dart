import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/api_client.dart';
import '../../core/file_downloader.dart';
import '../../core/l10n.dart';
import '../../core/models.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

class QuotationDetailScreen extends StatefulWidget {
  final QuotationModel quotation;
  const QuotationDetailScreen({super.key, required this.quotation});

  @override
  State<QuotationDetailScreen> createState() => _QuotationDetailScreenState();
}

class _QuotationDetailScreenState extends State<QuotationDetailScreen> {
  late QuotationModel _q;
  bool _submitting = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _q = widget.quotation;
  }

  Future<void> _decide(String decision) async {
    final l = context.l10n;
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      final resp = await context.read<ApiClient>().dio.post(
        '/quotations/${_q.id}/decision',
        data: {'decision': decision},
      );
      setState(() => _q = QuotationModel.fromJson(Map<String, dynamic>.from(resp.data)));
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(l.trParams('quoteMarkedDecision', {'decision': l.statusLabel(decision)}))),
        );
        Navigator.pop(context, true);
      }
    } catch (e) {
      setState(() => _error = ApiClient.parseError(e).message);
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<void> _requestRevision() async {
    final l = context.l10n;
    final ctrl = TextEditingController();
    final reason = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(l.tr('requestRevision')),
        content: TextField(
          controller: ctrl,
          maxLines: 3,
          decoration: InputDecoration(
            labelText: l.tr('revisionReasonPrompt'),
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: Text(l.tr('cancel'))),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, ctrl.text.trim()),
            child: Text(l.tr('save')),
          ),
        ],
      ),
    );
    ctrl.dispose();
    if (reason == null || reason.length < 3 || !mounted) return;
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      await context.read<ApiClient>().dio.post(
        '/quotations/${_q.id}/request-revision',
        data: {'reason': reason},
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(l.tr('revisionSentNotice'))),
        );
      }
    } catch (e) {
      if (mounted) setState(() => _error = ApiClient.parseError(e).message);
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final api = context.read<ApiClient>();
    final l = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return Scaffold(
      appBar: AppBar(
        title: Text(_q.quotationNumber),
        actions: [
          const AppearanceAndLanguageActions(),
          IconButton(
            icon: const Icon(Icons.share_outlined),
            tooltip: l.tr('sharePdf'),
            onPressed: () async {
              try {
                await sharePdfFile(
                  api,
                  '/quotations/${_q.id}/pdf',
                  '${_q.quotationNumber}_v${_q.currentVersion}.pdf',
                  subject: _q.quotationNumber,
                );
              } catch (e) {
                if (mounted) setState(() => _error = ApiClient.parseError(e).message);
              }
            },
          ),
          IconButton(
            icon: const Icon(Icons.picture_as_pdf_outlined),
            tooltip: l.tr('downloadQuotationPdf'),
            onPressed: () async {
              final messenger = ScaffoldMessenger.of(context);
              try {
                final msg = await downloadAndOpenPdf(
                  api,
                  '/quotations/${_q.id}/pdf',
                  '${_q.quotationNumber}_v${_q.currentVersion}.pdf',
                );
                messenger.showSnackBar(SnackBar(content: Text(msg)));
              } catch (e) {
                if (mounted) setState(() => _error = ApiClient.parseError(e).message);
              }
            },
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          ErrorBanner(message: _error),
          if (!_q.isConfirmedOffer)
            Container(
              margin: const EdgeInsets.only(bottom: 12),
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: isDark ? const Color(0xFF451A03) : const Color(0xFFFFFBEB),
                border: Border.all(color: isDark ? const Color(0xFFB45309) : const Color(0xFFFDE68A)),
                borderRadius: BorderRadius.circular(8),
              ),
              child: Text(
                l.trParams('provisionalNotice', {'status': l.statusLabel(_q.completenessStatus)}),
                style: TextStyle(
                  fontSize: 12,
                  color: isDark ? const Color(0xFFFCD34D) : const Color(0xFF92400E),
                  fontWeight: FontWeight.w500,
                ),
              ),
            ),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(
                        l.trParams('totalWithCurrency', {'currency': _q.currencyCode}),
                        style: TextStyle(fontSize: 12, color: AppTheme.mutedTextColor(context)),
                      ),
                      StatusPill(value: _q.offerStatus),
                    ],
                  ),
                  const SizedBox(height: 4),
                  Text(
                    '${_q.grandTotal} ${_q.currencyCode}',
                    style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    l.trParams('incotermValidRow', {'incoterm': _q.incoterm, 'date': _q.validUntil}),
                    style: const TextStyle(fontSize: 12),
                  ),
                  if (_q.paymentTerms != null)
                    Text('${l.tr('paymentTermsLabel')}: ${_q.paymentTerms}', style: const TextStyle(fontSize: 12)),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          Text(l.tr('chargeBreakdown'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14)),
          const SizedBox(height: 8),
          ..._q.items.map(
            (item) => Card(
              margin: const EdgeInsets.only(bottom: 8),
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Expanded(
                          child: Text(
                            '${item.chargeCode} — ${item.description}',
                            style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
                          ),
                        ),
                        StatusPill(value: item.inclusionStatus),
                      ],
                    ),
                    const SizedBox(height: 4),
                    Text(
                      l.trParams('sellTaxTotalRow', {
                        'sell': '${item.sellAmount}',
                        'tax': '${item.taxAmount}',
                        'total': '${item.totalAmount}',
                        'currency': _q.currencyCode,
                      }),
                      style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
                    ),
                    Text(
                      '${l.tr('sourceLabel')}: ${item.sourceReference}',
                      style: TextStyle(fontSize: 11, color: AppTheme.mutedTextColor(context)),
                    ),
                  ],
                ),
              ),
            ),
          ),
          const SizedBox(height: 10),
          if (_q.excludedServices.isNotEmpty)
            Card(
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(l.tr('excludedServices'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
                    const SizedBox(height: 6),
                    ..._q.excludedServices.map((s) => Text('• $s', style: const TextStyle(fontSize: 12))),
                  ],
                ),
              ),
            ),
          if (_q.offerStatus == 'SENT') ...[
            const SizedBox(height: 16),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton(
                    onPressed: _submitting ? null : () => _decide('REJECTED'),
                    child: Text(l.tr('decline')),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: FilledButton(
                    onPressed: _submitting ? null : () => _decide('ACCEPTED'),
                    child: Text(l.tr('acceptQuotation')),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            SizedBox(
              width: double.infinity,
              child: TextButton.icon(
                onPressed: _submitting ? null : _requestRevision,
                icon: const Icon(Icons.edit_note_outlined, size: 18),
                label: Text(l.tr('requestRevision')),
              ),
            ),
          ],
        ],
      ),
    );
  }
}
