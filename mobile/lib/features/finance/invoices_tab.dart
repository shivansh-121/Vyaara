import 'package:decimal/decimal.dart';
import 'package:dio/dio.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/api_client.dart';
import '../../core/file_downloader.dart';
import '../../core/l10n.dart';
import '../../core/models.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

class InvoicesTab extends StatefulWidget {
  const InvoicesTab({super.key});

  @override
  State<InvoicesTab> createState() => _InvoicesTabState();
}

class _InvoicesTabState extends State<InvoicesTab> {
  List<InvoiceModel> _invoices = [];
  List<PaymentProofModel> _proofs = [];
  bool _loading = true;
  String? _error;
  String _search = '';
  String _statusFilter = 'ALL';

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final api = context.read<ApiClient>();
      final results = await Future.wait([
        api.dio.get('/finance/invoices'),
        api.dio.get('/finance/payment-proofs'),
      ]);
      _invoices = (results[0].data as List)
          .map((e) => InvoiceModel.fromJson(Map<String, dynamic>.from(e)))
          .toList();
      _proofs = (results[1].data as List)
          .map((e) => PaymentProofModel.fromJson(Map<String, dynamic>.from(e)))
          .toList();
    } catch (e) {
      _error = ApiClient.parseError(e).message;
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openSubmitProofDialog(InvoiceModel inv) async {
    final l = context.l10n;
    final api = context.read<ApiClient>();
    final utrCtrl = TextEditingController();
    final amountCtrl = TextEditingController(text: inv.balance.toStringAsFixed(2));
    final today = DateTime.now().toIso8601String().split('T').first;
    final dateCtrl = TextEditingController(text: today);
    final notesCtrl = TextEditingController();
    String method = 'NEFT';
    PlatformFile? receiptFile;
    bool submitting = false;
    String? dialogError;

    final submitted = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: Text('${l.tr('submitPaymentProof')} • ${inv.invoiceNumber}'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (dialogError != null) ...[
                  Text(
                    dialogError!,
                    style: TextStyle(color: Theme.of(ctx).colorScheme.error, fontSize: 12),
                  ),
                  const SizedBox(height: 8),
                ],
                TextField(
                  controller: utrCtrl,
                  decoration: InputDecoration(labelText: l.tr('utrReference')),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  initialValue: method,
                  decoration: InputDecoration(labelText: l.tr('paymentMethod')),
                  items: const ['NEFT', 'RTGS', 'IMPS', 'SWIFT_WIRE', 'UPI', 'CHEQUE', 'OTHER']
                      .map((m) => DropdownMenuItem(value: m, child: Text(m)))
                      .toList(),
                  onChanged: (v) => setDialogState(() => method = v ?? 'NEFT'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: amountCtrl,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: InputDecoration(labelText: l.tr('amountLabel')),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: dateCtrl,
                  decoration: InputDecoration(labelText: l.tr('paymentDate')),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: notesCtrl,
                  decoration: InputDecoration(labelText: l.tr('notesOptional')),
                ),
                const SizedBox(height: 12),
                OutlinedButton.icon(
                  onPressed: submitting
                      ? null
                      : () async {
                          final picked = await FilePicker.platform.pickFiles(withData: true);
                          if (picked != null && picked.files.isNotEmpty) {
                            setDialogState(() => receiptFile = picked.files.first);
                          }
                        },
                  icon: const Icon(Icons.attach_file, size: 18),
                  label: Text(
                    receiptFile == null
                        ? l.tr('attachReceiptOptional')
                        : l.trParams('receiptSelected', {'file': receiptFile!.name}),
                  ),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: submitting ? null : () => Navigator.pop(ctx, false),
              child: Text(l.tr('cancel')),
            ),
            FilledButton(
              onPressed: submitting
                  ? null
                  : () async {
                      if (utrCtrl.text.trim().length < 3) {
                        setDialogState(() => dialogError = l.tr('required'));
                        return;
                      }
                      setDialogState(() {
                        submitting = true;
                        dialogError = null;
                      });
                      try {
                        final map = <String, dynamic>{
                          'utr_reference': utrCtrl.text.trim(),
                          'payment_method': method,
                          'amount': amountCtrl.text.trim(),
                          'payment_date': dateCtrl.text.trim(),
                          if (notesCtrl.text.trim().isNotEmpty) 'notes': notesCtrl.text.trim(),
                        };
                        if (receiptFile != null) {
                          if (receiptFile!.bytes != null) {
                            map['file'] = MultipartFile.fromBytes(
                              receiptFile!.bytes!,
                              filename: receiptFile!.name,
                            );
                          } else if (receiptFile!.path != null) {
                            map['file'] = await MultipartFile.fromFile(
                              receiptFile!.path!,
                              filename: receiptFile!.name,
                            );
                          }
                        }
                        await api.dio.post(
                          '/finance/invoices/${inv.id}/payment-proof',
                          data: FormData.fromMap(map),
                        );
                        if (ctx.mounted) Navigator.pop(ctx, true);
                      } catch (e) {
                        setDialogState(() {
                          submitting = false;
                          dialogError = ApiClient.parseError(e).message;
                        });
                      }
                    },
              child: Text(l.tr('save')),
            ),
          ],
        ),
      ),
    );

    utrCtrl.dispose();
    amountCtrl.dispose();
    dateCtrl.dispose();
    notesCtrl.dispose();

    if (submitted == true && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(l.tr('proofSubmittedNotice'))),
      );
      _load();
    }
  }

  @override
  Widget build(BuildContext context) {
    final api = context.read<ApiClient>();
    final l = context.l10n;
    final totalOpen = _invoices
        .where((i) => i.invoiceType != 'CREDIT_NOTE')
        .fold<Decimal>(Decimal.zero, (acc, inv) => acc + inv.balance);

    final q = _search.trim().toLowerCase();
    final filtered = _invoices.where((inv) {
      if (_statusFilter != 'ALL' && inv.status != _statusFilter) return false;
      if (q.isEmpty) return true;
      return inv.invoiceNumber.toLowerCase().contains(q) ||
          inv.invoiceType.toLowerCase().contains(q) ||
          inv.currencyCode.toLowerCase().contains(q);
    }).toList();

    return RefreshIndicator(
      onRefresh: _load,
      child: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                ErrorBanner(message: _error),
                Card(
                  margin: const EdgeInsets.only(bottom: 12),
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          l.tr('totalOpenBalance'),
                          style: TextStyle(fontSize: 12, color: AppTheme.mutedTextColor(context)),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          totalOpen.toStringAsFixed(2),
                          style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800),
                        ),
                      ],
                    ),
                  ),
                ),
                SearchFilterBar(
                  searchQuery: _search,
                  onSearchChanged: (v) => setState(() => _search = v),
                  selectedStatus: _statusFilter,
                  statusOptions: const ['ISSUED', 'PARTIALLY_PAID', 'PAID'],
                  onStatusChanged: (v) => setState(() => _statusFilter = v),
                ),
                if (_invoices.isEmpty)
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(20),
                      child: Text(
                        l.tr('noInvoicesYet'),
                        style: TextStyle(fontSize: 13, color: AppTheme.mutedTextColor(context)),
                      ),
                    ),
                  )
                else if (filtered.isEmpty)
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(20),
                      child: Text(
                        l.tr('noMatchingRecords'),
                        style: TextStyle(fontSize: 13, color: AppTheme.mutedTextColor(context)),
                      ),
                    ),
                  ),
                ...filtered.map(
                  (inv) {
                    final canSubmitProof = inv.status != 'PAID' &&
                        inv.status != 'DRAFT' &&
                        inv.status != 'CANCELLED' &&
                        inv.invoiceType != 'CREDIT_NOTE' &&
                        inv.balance > Decimal.zero;

                    return Card(
                      margin: const EdgeInsets.only(bottom: 10),
                      child: Padding(
                        padding: const EdgeInsets.all(14),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Expanded(
                                  child: Text(
                                    inv.invoiceNumber,
                                    style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
                                  ),
                                ),
                                StatusPill(value: inv.status),
                              ],
                            ),
                            const SizedBox(height: 6),
                            Text(
                              '${inv.invoiceType.replaceAll('_', ' ')} • ${l.tr('dueLabel')}: ${inv.dueDate}',
                              style: const TextStyle(fontSize: 12),
                            ),
                            const SizedBox(height: 2),
                            Text(
                              l.trParams('invoiceAmountsRow', {
                                'total': '${inv.grandTotal}',
                                'currency': inv.currencyCode,
                                'paid': '${inv.paidAmount}',
                                'balance': '${inv.balance}',
                              }),
                              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
                            ),
                            const SizedBox(height: 4),
                            Text(
                              inv.taxRegime == 'EXPORT_LUT_ZERO_RATED'
                                  ? l.trParams('lutExportLabel', {'lut': inv.lutNumber ?? 'LUT'})
                                  : l.trParams('taxBreakupRow', {
                                      'regime': inv.taxRegime.replaceAll('_', ' '),
                                      'cgst': '${inv.cgstTotal}',
                                      'sgst': '${inv.sgstTotal}',
                                      'igst': '${inv.igstTotal}',
                                    }),
                              style: TextStyle(fontSize: 11, color: AppTheme.mutedTextColor(context)),
                            ),
                            const SizedBox(height: 8),
                            Wrap(
                              spacing: 8,
                              runSpacing: 6,
                              children: [
                                OutlinedButton.icon(
                                  onPressed: () async {
                                    final messenger = ScaffoldMessenger.of(context);
                                    try {
                                      final msg = await downloadAndOpenPdf(
                                        api,
                                        '/finance/invoices/${inv.id}/pdf',
                                        '${inv.invoiceNumber}.pdf',
                                      );
                                      messenger.showSnackBar(SnackBar(content: Text(msg)));
                                    } catch (e) {
                                      if (mounted) setState(() => _error = ApiClient.parseError(e).message);
                                    }
                                  },
                                  icon: const Icon(Icons.picture_as_pdf_outlined, size: 16),
                                  label: const Text('PDF', style: TextStyle(fontSize: 12)),
                                ),
                                OutlinedButton.icon(
                                  onPressed: () async {
                                    try {
                                      await sharePdfFile(
                                        api,
                                        '/finance/invoices/${inv.id}/pdf',
                                        '${inv.invoiceNumber}.pdf',
                                        subject: inv.invoiceNumber,
                                      );
                                    } catch (e) {
                                      if (mounted) setState(() => _error = ApiClient.parseError(e).message);
                                    }
                                  },
                                  icon: const Icon(Icons.share_outlined, size: 16),
                                  label: Text(l.tr('sharePdf'), style: const TextStyle(fontSize: 12)),
                                ),
                                if (canSubmitProof)
                                  FilledButton.icon(
                                    onPressed: () => _openSubmitProofDialog(inv),
                                    icon: const Icon(Icons.receipt_long_outlined, size: 16),
                                    label: Text(l.tr('submitPaymentProof'), style: const TextStyle(fontSize: 12)),
                                  ),
                              ],
                            ),
                          ],
                        ),
                      ),
                    );
                  },
                ),
                if (_proofs.isNotEmpty) ...[
                  const SizedBox(height: 16),
                  Text(
                    l.tr('paymentProofsTitle'),
                    style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
                  ),
                  const SizedBox(height: 8),
                  ..._proofs.map(
                    (p) => Card(
                      margin: const EdgeInsets.only(bottom: 8),
                      child: ListTile(
                        dense: true,
                        title: Text(
                          'UTR: ${p.utrReference} (${p.paymentMethod})',
                          style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
                        ),
                        subtitle: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              '${p.amount} ${p.currencyCode} • ${p.paymentDate}${p.receiptFileName != null ? ' • ${p.receiptFileName}' : ''}',
                              style: const TextStyle(fontSize: 11),
                            ),
                            if (p.rejectionReason != null && p.rejectionReason!.isNotEmpty)
                              Text(
                                p.rejectionReason!,
                                style: TextStyle(fontSize: 11, color: Theme.of(context).colorScheme.error),
                              ),
                          ],
                        ),
                        trailing: StatusPill(value: p.status),
                      ),
                    ),
                  ),
                ],
              ],
            ),
    );
  }
}
