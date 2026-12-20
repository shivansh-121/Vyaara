import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/api_client.dart';
import '../../core/l10n.dart';
import '../../core/models.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import 'shipment_detail_screen.dart';

class ShipmentsTab extends StatefulWidget {
  const ShipmentsTab({super.key});

  @override
  State<ShipmentsTab> createState() => _ShipmentsTabState();
}

class _ShipmentsTabState extends State<ShipmentsTab> {
  List<ShipmentModel> _shipments = [];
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
      final resp = await context.read<ApiClient>().dio.get('/shipments');
      _shipments = (resp.data as List)
          .map((e) => ShipmentModel.fromJson(Map<String, dynamic>.from(e)))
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
    final filtered = _shipments.where((s) {
      if (_statusFilter != 'ALL' && s.status != _statusFilter) return false;
      if (q.isEmpty) return true;
      return s.shipmentReference.toLowerCase().contains(q) ||
          s.originCity.toLowerCase().contains(q) ||
          s.destinationCity.toLowerCase().contains(q) ||
          (s.vesselName ?? '').toLowerCase().contains(q) ||
          (s.carrierBookingRef ?? '').toLowerCase().contains(q);
    }).toList();

    return RefreshIndicator(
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
                  statusOptions: const [
                    'BOOKED',
                    'STUFFING',
                    'CUSTOMS_IN_PROGRESS',
                    'LOADED_ON_VESSEL',
                    'IN_TRANSIT',
                    'DELIVERED',
                  ],
                  onStatusChanged: (v) => setState(() => _statusFilter = v),
                ),
                if (_shipments.isEmpty)
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(20),
                      child: Text(
                        l.tr('noShipmentsYet'),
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
                  (s) => Card(
                    margin: const EdgeInsets.only(bottom: 10),
                    child: InkWell(
                      borderRadius: BorderRadius.circular(10),
                      onTap: () {
                        Navigator.push(
                          context,
                          MaterialPageRoute(builder: (_) => ShipmentDetailScreen(shipment: s)),
                        );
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
                                  s.shipmentReference,
                                  style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
                                ),
                                StatusPill(value: s.status),
                              ],
                            ),
                            const SizedBox(height: 6),
                            Text(
                              '${s.originCity} → ${s.destinationCity} (${s.incoterm})',
                              style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w500),
                            ),
                            const SizedBox(height: 4),
                            Text(
                              l.trParams('vesselVoyageRow', {
                                'vessel': s.vesselName ?? l.tr('tba'),
                                'voyage': s.voyageNumber ?? '-',
                                'count': '${s.containers.length}',
                              }),
                              style: TextStyle(fontSize: 12, color: AppTheme.mutedTextColor(context)),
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
