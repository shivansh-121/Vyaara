import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/api_client.dart';
import '../../core/l10n.dart';
import '../../core/models.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import 'create_enquiry_screen.dart';
import 'enquiry_detail_screen.dart';

class EnquiriesTab extends StatefulWidget {
  const EnquiriesTab({super.key});

  @override
  State<EnquiriesTab> createState() => _EnquiriesTabState();
}

class _EnquiriesTabState extends State<EnquiriesTab> {
  List<EnquiryModel> _items = [];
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
      final resp = await context.read<ApiClient>().dio.get('/enquiries');
      _items = (resp.data as List)
          .map((e) => EnquiryModel.fromJson(Map<String, dynamic>.from(e)))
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
    final cs = Theme.of(context).colorScheme;
    final q = _search.trim().toLowerCase();
    final filtered = _items.where((e) {
      if (_statusFilter != 'ALL' && e.status != _statusFilter) return false;
      if (q.isEmpty) return true;
      return e.enquiryNumber.toLowerCase().contains(q) ||
          e.cargoDescription.toLowerCase().contains(q) ||
          e.originCity.toLowerCase().contains(q) ||
          e.destinationCity.toLowerCase().contains(q);
    }).toList();

    return Scaffold(
      body: RefreshIndicator(
        onRefresh: _load,
        child: _loading
            ? const Center(child: CircularProgressIndicator())
            : ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  ErrorBanner(message: _error),
                  SearchFilterBar(
                    searchQuery: _search,
                    onSearchChanged: (v) => setState(() => _search = v),
                    selectedStatus: _statusFilter,
                    statusOptions: const ['SUBMITTED', 'UNDER_REVIEW', 'QUOTED'],
                    onStatusChanged: (v) => setState(() => _statusFilter = v),
                  ),
                  if (_items.isEmpty)
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(20),
                        child: Text(
                          l.tr('noEnquiriesYet'),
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
                    (e) => Card(
                      margin: const EdgeInsets.only(bottom: 10),
                      child: InkWell(
                        borderRadius: BorderRadius.circular(10),
                        onTap: () async {
                          await Navigator.push(
                            context,
                            MaterialPageRoute(
                              builder: (_) => EnquiryDetailScreen(
                                enquiryId: e.id,
                                enquiryNumber: e.enquiryNumber,
                              ),
                            ),
                          );
                          _load();
                        },
                        child: Padding(
                          padding: const EdgeInsets.all(14),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                mainAxisAlignment: MainAxisAlignment.end,
                                children: [
                                  TextButton.icon(
                                    onPressed: () async {
                                      final created = await Navigator.push<bool>(
                                        context,
                                        MaterialPageRoute(
                                          builder: (_) => CreateEnquiryScreen(
                                            initialData: {
                                              'origin_city': e.originCity,
                                              'destination_city': e.destinationCity,
                                              'cargo_description': e.cargoDescription,
                                              'shipment_type': e.shipmentType,
                                              'incoterm': e.incoterm,
                                            },
                                          ),
                                        ),
                                      );
                                      if (created == true) _load();
                                    },
                                    icon: const Icon(Icons.copy_outlined, size: 14),
                                    label: const Text('Repeat', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700)),
                                    style: TextButton.styleFrom(
                                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                                      visualDensity: VisualDensity.compact,
                                    ),
                                  ),
                                ],
                              ),
                              Row(
                                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                children: [
                                  Text(
                                    e.enquiryNumber,
                                    style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
                                  ),
                                  StatusPill(value: e.status),
                                ],
                              ),
                              const SizedBox(height: 6),
                              Text(
                                '${e.originCity} → ${e.destinationCity} (${e.shipmentType} • ${e.incoterm})',
                                style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w500),
                              ),
                              const SizedBox(height: 4),
                              Text(
                                e.cargoDescription,
                                style: TextStyle(fontSize: 12, color: AppTheme.secondaryTextColor(context)),
                              ),
                              const SizedBox(height: 6),
                              Text(
                                l.trParams('enquiryCardMeta', {
                                  'count': '${e.containerCount}',
                                  'type': e.containerType ?? '-',
                                  'gross': '${e.grossWeightKg}',
                                  'pkgs': '${e.packageCount}',
                                  'atts': '${e.attachmentCount}',
                                }),
                                style: TextStyle(fontSize: 11, color: AppTheme.mutedTextColor(context)),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
      ),
      floatingActionButton: FloatingActionButton.extended(
        backgroundColor: cs.primary,
        foregroundColor: cs.onPrimary,
        onPressed: () async {
          final created = await Navigator.push<bool>(
            context,
            MaterialPageRoute(builder: (_) => const CreateEnquiryScreen()),
          );
          if (created == true) _load();
        },
        icon: const Icon(Icons.add),
        label: Text(l.tr('newEnquiryBtn')),
      ),
    );
  }
}
