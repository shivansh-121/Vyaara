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

class EnquiryDetailScreen extends StatefulWidget {
  final String enquiryId;
  final String enquiryNumber;

  const EnquiryDetailScreen({
    super.key,
    required this.enquiryId,
    required this.enquiryNumber,
  });

  @override
  State<EnquiryDetailScreen> createState() => _EnquiryDetailScreenState();
}

class _EnquiryDetailScreenState extends State<EnquiryDetailScreen> {
  EnquiryModel? _enquiry;
  bool _loading = true;
  bool _uploading = false;
  String? _error;
  String _selectedType = 'COMMERCIAL_INVOICE';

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
      final resp = await context.read<ApiClient>().dio.get('/enquiries/${widget.enquiryId}');
      _enquiry = EnquiryModel.fromJson(Map<String, dynamic>.from(resp.data));
    } catch (e) {
      _error = ApiClient.parseError(e).message;
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _uploadAttachment() async {
    final l = context.l10n;
    final api = context.read<ApiClient>();
    final picked = await FilePicker.platform.pickFiles(withData: true);
    if (picked == null || picked.files.isEmpty) return;
    final f = picked.files.first;
    final MultipartFile multipart;
    if (f.bytes != null) {
      multipart = MultipartFile.fromBytes(f.bytes!, filename: f.name);
    } else if (f.path != null) {
      multipart = await MultipartFile.fromFile(f.path!, filename: f.name);
    } else {
      return;
    }

    setState(() {
      _uploading = true;
      _error = null;
    });
    try {
      final form = FormData.fromMap({
        'attachment_type': _selectedType,
        'file': multipart,
      });
      await api.dio.post('/enquiries/${widget.enquiryId}/attachments', data: form);
      await _load();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(l.tr('attachmentUploaded'))),
        );
      }
    } catch (e) {
      if (mounted) setState(() => _error = ApiClient.parseError(e).message);
    } finally {
      if (mounted) setState(() => _uploading = false);
    }
  }

  Future<void> _downloadAttachment(EnquiryAttachmentModel att) async {
    final l = context.l10n;
    final api = context.read<ApiClient>();
    try {
      final path = await downloadAndOpenPdf(
        api,
        '/enquiries/${widget.enquiryId}/attachments/${att.id}/download',
        att.fileName,
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(l.trParams('savedMsg', {'path': path}))),
        );
      }
    } catch (e) {
      if (mounted) setState(() => _error = ApiClient.parseError(e).message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final enq = _enquiry;

    return Scaffold(
      appBar: AppBar(
        title: Text(widget.enquiryNumber),
        actions: const [AppearanceAndLanguageActions()],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: _loading || enq == null
            ? _loading
                ? const Center(child: CircularProgressIndicator())
                : ListView(
                    padding: const EdgeInsets.all(16),
                    children: [ErrorBanner(message: _error)],
                  )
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
                              Text('${enq.originCity} → ${enq.destinationCity}', style: const TextStyle(fontWeight: FontWeight.w700)),
                              StatusPill(value: enq.status),
                            ],
                          ),
                          const SizedBox(height: 8),
                          Text('${l.tr('shipperLabel')}: ${enq.shipperName}', style: const TextStyle(fontSize: 12)),
                          Text('${l.tr('consigneeLabel')}: ${enq.consigneeName}', style: const TextStyle(fontSize: 12)),
                          Text('${l.tr('modeIncoterm')}: ${enq.shipmentType} • ${enq.incoterm}', style: const TextStyle(fontSize: 12)),
                          Text('${l.tr('cargoLabel')}: ${enq.cargoDescription}', style: const TextStyle(fontSize: 12)),
                          Text(
                            l.trParams('equipmentAndPackages', {
                              'count': '${enq.containerCount}',
                              'type': enq.containerType ?? '-',
                              'pkgs': '${enq.packageCount}',
                            }),
                            style: const TextStyle(fontSize: 12),
                          ),
                          Text(
                            l.trParams('weightsSummary', {
                              'gross': '${enq.grossWeightKg}',
                              'net': '${enq.netWeightKg}',
                            }),
                            style: const TextStyle(fontSize: 12),
                          ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 14),
                  Text(l.tr('uploadedCargoDocs'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14)),
                  const SizedBox(height: 8),
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Row(
                        children: [
                          Expanded(
                            child: DropdownButtonFormField<String>(
                              initialValue: _selectedType,
                              decoration: InputDecoration(labelText: l.tr('documentTypeLabel'), isDense: true),
                              items: ['COMMERCIAL_INVOICE', 'PACKING_LIST', 'MSDS', 'OTHER']
                                  .map((code) => DropdownMenuItem(value: code, child: Text(l.attachmentTypeLabel(code))))
                                  .toList(),
                              onChanged: (v) {
                                if (v != null) setState(() => _selectedType = v);
                              },
                            ),
                          ),
                          const SizedBox(width: 10),
                          FilledButton.icon(
                            onPressed: _uploading ? null : _uploadAttachment,
                            icon: const Icon(Icons.upload_file, size: 18),
                            label: Text(_uploading ? l.tr('uploading') : l.tr('attachFile')),
                          ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 8),
                  if (enq.attachments.isEmpty)
                    Text(
                      l.tr('noAttachmentsYet'),
                      style: TextStyle(fontSize: 12, color: AppTheme.mutedTextColor(context)),
                    ),
                  ...enq.attachments.map(
                    (att) => Card(
                      margin: const EdgeInsets.only(bottom: 6),
                      child: ListTile(
                        dense: true,
                        leading: Icon(Icons.description_outlined, color: Theme.of(context).colorScheme.primary),
                        title: Text(att.fileName, style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
                        subtitle: Text(l.attachmentTypeLabel(att.attachmentType), style: const TextStyle(fontSize: 11)),
                        trailing: IconButton(
                          icon: const Icon(Icons.download_outlined),
                          onPressed: () => _downloadAttachment(att),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
      ),
    );
  }
}
