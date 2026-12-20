import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/api_client.dart';
import '../../core/file_downloader.dart';
import '../../core/l10n.dart';
import '../../core/models.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

class ShipmentDetailScreen extends StatefulWidget {
  final ShipmentModel shipment;
  const ShipmentDetailScreen({super.key, required this.shipment});

  @override
  State<ShipmentDetailScreen> createState() => _ShipmentDetailScreenState();
}

class _ShipmentDetailScreenState extends State<ShipmentDetailScreen> {
  Map<String, dynamic>? _tracking;
  List<Map<String, dynamic>> _docs = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadDetails();
  }

  Future<void> _loadDetails() async {
    final api = context.read<ApiClient>();
    try {
      final results = await Future.wait([
        api.dio.get('/shipments/${widget.shipment.id}/tracking'),
        api.dio.get('/documents', queryParameters: {'shipment_id': widget.shipment.id}),
      ]);
      if (!mounted) return;
      setState(() {
        _tracking = Map<String, dynamic>.from(results[0].data);
        _docs = (results[1].data as List).map((e) => Map<String, dynamic>.from(e)).toList();
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = ApiClient.parseError(e).message;
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final api = context.read<ApiClient>();
    final l = context.l10n;
    final s = widget.shipment;

    return Scaffold(
      appBar: AppBar(
        title: Text(s.shipmentReference),
        actions: const [AppearanceAndLanguageActions()],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                ErrorBanner(message: _error),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text('${s.originCity} → ${s.destinationCity}', style: const TextStyle(fontWeight: FontWeight.w700)),
                            StatusPill(value: s.status),
                          ],
                        ),
                        const SizedBox(height: 8),
                        Text('${l.tr('shipperLabel')}: ${s.shipperName}', style: const TextStyle(fontSize: 12)),
                        Text('${l.tr('consigneeLabel')}: ${s.consigneeName}', style: const TextStyle(fontSize: 12)),
                        Text('${l.tr('bookingRef')}: ${s.carrierBookingRef ?? l.tr('pending')}', style: const TextStyle(fontSize: 12)),
                        Text(
                          '${l.tr('vesselVoyage')}: ${s.vesselName ?? l.tr('tba')} / ${s.voyageNumber ?? '-'}',
                          style: const TextStyle(fontSize: 12),
                        ),
                        if (_tracking?['customs_clearance_status'] != null)
                          Text(
                            '${l.tr('customsClearance')}: ${l.statusLabel(_tracking!['customs_clearance_status'].toString())}',
                            style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w500),
                          ),
                        if (_tracking?['carrier_api_state'] != null)
                          Padding(
                            padding: const EdgeInsets.only(top: 6),
                            child: Text(
                              l.trParams('trackingFeed', {'state': _tracking!['carrier_api_state'].toString()}),
                              style: TextStyle(fontSize: 11, color: AppTheme.mutedTextColor(context)),
                            ),
                          ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 12),
                Text(l.tr('containersAndSeals'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14)),
                const SizedBox(height: 6),
                if (s.containers.isEmpty)
                  Text(l.tr('noContainersYet'), style: TextStyle(fontSize: 12, color: AppTheme.mutedTextColor(context))),
                ...s.containers.map((c) {
                  final detList = (_tracking?['container_detention'] as List? ?? []);
                  final det = detList
                      .map((e) => Map<String, dynamic>.from(e))
                      .where((e) => e['container_number'] == c['container_number'])
                      .firstOrNull;
                  final freePol = det?['free_days_pol'] ?? c['free_days_pol'] ?? 7;
                  final freePod = det?['free_days_pod'] ?? c['free_days_pod'] ?? 7;
                  final elapsedPol = det?['elapsed_pol_days'];
                  final elapsedPod = det?['elapsed_pod_days'];
                  final overdue = det?['pol_over_free_days'] == true || det?['pod_over_free_days'] == true;

                  return Card(
                    margin: const EdgeInsets.only(bottom: 6),
                    child: ListTile(
                      dense: true,
                      title: Text('${c['container_number']} (${c['container_type']})', style: const TextStyle(fontWeight: FontWeight.w600)),
                      subtitle: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            l.trParams('sealGrossRow', {
                              'seal': '${c['seal_number'] ?? '-'}',
                              'gross': '${c['gross_weight_kg']}',
                            }),
                          ),
                          const SizedBox(height: 2),
                          Text(
                            l.trParams('freeDaysRow', {'pol': '$freePol', 'pod': '$freePod'}),
                            style: TextStyle(fontSize: 11, color: AppTheme.mutedTextColor(context)),
                          ),
                          if (elapsedPol != null || elapsedPod != null)
                            Text(
                              l.trParams('detentionElapsedRow', {
                                'pol': '${elapsedPol ?? 0}',
                                'pod': '${elapsedPod ?? 0}',
                              }),
                              style: TextStyle(
                                fontSize: 11,
                                fontWeight: FontWeight.w600,
                                color: overdue ? Theme.of(context).colorScheme.error : AppTheme.secondaryTextColor(context),
                              ),
                            ),
                          if (overdue)
                            Padding(
                              padding: const EdgeInsets.only(top: 4),
                              child: Text(
                                l.tr('detentionOverdue'),
                                style: TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w700,
                                  color: Theme.of(context).colorScheme.error,
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),
                  );
                }),
                const SizedBox(height: 12),
                Text(l.tr('verifiedMilestones'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14)),
                const SizedBox(height: 6),
                ...(_tracking?['milestones'] as List? ?? s.milestones).map(
                  (m) => Card(
                    margin: const EdgeInsets.only(bottom: 6),
                    child: ListTile(
                      dense: true,
                      leading: Icon(Icons.verified_outlined, size: 18, color: Theme.of(context).colorScheme.primary),
                      title: Text(m['title']?.toString() ?? '', style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
                      subtitle: Text('${m['location']} • ${m['event_time']} • ${m['source']}', style: const TextStyle(fontSize: 11)),
                    ),
                  ),
                ),
                const SizedBox(height: 12),
                Text(l.tr('shippingDocuments'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14)),
                const SizedBox(height: 6),
                if (_docs.isEmpty)
                  Text(l.tr('noDocsReleasedYet'), style: TextStyle(fontSize: 12, color: AppTheme.mutedTextColor(context))),
                ..._docs.map((d) {
                  final versions = (d['versions'] as List? ?? []);
                  final latest = versions.isNotEmpty ? versions.last : null;
                  return Card(
                    margin: const EdgeInsets.only(bottom: 6),
                    child: ListTile(
                      dense: true,
                      title: Text(d['doc_type'].toString().replaceAll('_', ' '), style: const TextStyle(fontWeight: FontWeight.w600)),
                      subtitle: Text(
                        '${d['document_number'] ?? 'N/A'} • v${d['current_version']} (${l.statusLabel(d['issuance_status'].toString())})',
                      ),
                      trailing: latest == null
                          ? null
                          : Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                IconButton(
                                  icon: const Icon(Icons.share_outlined),
                                  tooltip: l.tr('sharePdf'),
                                  onPressed: () async {
                                    try {
                                      await sharePdfFile(
                                        api,
                                        '/documents/${d['id']}/versions/${latest['version_no']}/download',
                                        latest['file_name'].toString(),
                                        subject: d['document_number']?.toString(),
                                      );
                                    } catch (e) {
                                      if (mounted) setState(() => _error = ApiClient.parseError(e).message);
                                    }
                                  },
                                ),
                                IconButton(
                                  icon: const Icon(Icons.download_outlined),
                                  onPressed: () async {
                                    final messenger = ScaffoldMessenger.of(context);
                                    try {
                                      final msg = await downloadAndOpenPdf(
                                        api,
                                        '/documents/${d['id']}/versions/${latest['version_no']}/download',
                                        latest['file_name'].toString(),
                                      );
                                      messenger.showSnackBar(SnackBar(content: Text(msg)));
                                    } catch (e) {
                                      if (mounted) setState(() => _error = ApiClient.parseError(e).message);
                                    }
                                  },
                                ),
                              ],
                            ),
                    ),
                  );
                }),
              ],
            ),
    );
  }
}
