import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/api_client.dart';
import '../../core/l10n.dart';
import '../../core/models.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import 'instant_estimate_screen.dart';
import 'quotation_detail_screen.dart';

class QuotationsTab extends StatefulWidget {
  const QuotationsTab({super.key});

  @override
  State<QuotationsTab> createState() => _QuotationsTabState();
}

class _QuotationsTabState extends State<QuotationsTab> {
  List<QuotationModel> _quotes = [];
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
      final resp = await context.read<ApiClient>().dio.get('/quotations');
      _quotes = (resp.data as List)
          .map((e) => QuotationModel.fromJson(Map<String, dynamic>.from(e)))
          .toList();
    } catch (e) {
      _error = ApiClient.parseError(e).message;
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final q = _search.trim().toLowerCase();
    final filtered = _quotes.where((item) {
      if (_statusFilter != 'ALL' && item.offerStatus != _statusFilter) return false;
      if (q.isEmpty) return true;
      return item.quotationNumber.toLowerCase().contains(q) ||
          item.incoterm.toLowerCase().contains(q) ||
          item.currencyCode.toLowerCase().contains(q);
    }).toList();

    return RefreshIndicator(
      onRefresh: _load,
      child: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                ErrorBanner(message: _error),
                Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: FilledButton.icon(
                    onPressed: () => Navigator.push(
                      context,
                      MaterialPageRoute(builder: (_) => const InstantEstimateScreen()),
                    ),
                    icon: const Icon(Icons.auto_awesome_outlined, size: 18),
                    label: const Text('AI Instant Quotations'),
                    style: FilledButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 12)),
                  ),
                ),
                SearchFilterBar(
                  searchQuery: _search,
                  onSearchChanged: (v) => setState(() => _search = v),
                  selectedStatus: _statusFilter,
                  statusOptions: const ['SENT', 'ACCEPTED', 'REJECTED', 'EXPIRED'],
                  onStatusChanged: (v) => setState(() => _statusFilter = v),
                ),
                if (_quotes.isEmpty)
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(20),
                      child: Text(
                        l.tr('noQuotationsYet'),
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
                  (q) => Card(
                    margin: const EdgeInsets.only(bottom: 10),
                    child: InkWell(
                      borderRadius: BorderRadius.circular(10),
                      onTap: () async {
                        final updated = await Navigator.push<bool>(
                          context,
                          MaterialPageRoute(builder: (_) => QuotationDetailScreen(quotation: q)),
                        );
                        if (updated == true) _load();
                      },
                      child: Padding(
                        padding: const EdgeInsets.all(14),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Text(
                                  '${q.quotationNumber} (v${q.currentVersion})',
                                  style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
                                ),
                                StatusPill(value: q.offerStatus),
                              ],
                            ),
                            const SizedBox(height: 6),
                            Text(
                              '${q.grandTotal} ${q.currencyCode}  •  ${l.tr('incotermLabel')}: ${q.incoterm}',
                              style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
                            ),
                            const SizedBox(height: 6),
                            Row(
                              children: [
                                StatusPill(value: q.completenessStatus),
                                const SizedBox(width: 8),
                                Text(
                                  l.trParams('validUntil', {'date': q.validUntil}),
                                  style: TextStyle(fontSize: 11, color: AppTheme.mutedTextColor(context)),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),
              ],
            ),
    );
  }
}
