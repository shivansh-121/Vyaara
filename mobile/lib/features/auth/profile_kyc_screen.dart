import 'package:dio/dio.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/api_client.dart';
import '../../core/l10n.dart';
import '../../core/widgets.dart';
import 'auth_provider.dart';

class ProfileKycScreen extends StatefulWidget {
  const ProfileKycScreen({super.key});

  @override
  State<ProfileKycScreen> createState() => _ProfileKycScreenState();
}

class _ProfileKycScreenState extends State<ProfileKycScreen> {
  Map<String, dynamic>? _customer;
  bool _loading = true;
  String? _error;
  String _selectedDocType = 'IEC_CERT';

  @override
  void initState() {
    super.initState();
    _loadCustomer();
  }

  Future<void> _loadCustomer() async {
    final user = context.read<AuthProvider>().user;
    if (user?.customerId == null) {
      setState(() => _loading = false);
      return;
    }
    try {
      final resp = await context.read<ApiClient>().dio.get('/customers/${user!.customerId}');
      if (!mounted) return;
      setState(() {
        _customer = Map<String, dynamic>.from(resp.data);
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

  Future<void> _uploadKyc() async {
    final cid = _customer?['id'];
    if (cid == null) return;
    final api = context.read<ApiClient>();
    final picked = await FilePicker.platform.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['pdf', 'png', 'jpg', 'jpeg'],
      withData: true,
    );
    if (picked == null || picked.files.isEmpty) return;
    final file = picked.files.first;
    final MultipartFile multipart;
    if (file.bytes != null) {
      multipart = MultipartFile.fromBytes(file.bytes!, filename: file.name);
    } else if (file.path != null) {
      multipart = await MultipartFile.fromFile(file.path!, filename: file.name);
    } else {
      return;
    }

    try {
      final formData = FormData.fromMap({
        'doc_type': _selectedDocType,
        'file': multipart,
      });
      await api.dio.post('/customers/$cid/kyc-documents', data: formData);
      await _loadCustomer();
    } catch (e) {
      if (mounted) setState(() => _error = ApiClient.parseError(e).message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    final l = context.l10n;

    return Scaffold(
      appBar: AppBar(title: Text(l.tr('profileKycTitle'))),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                ErrorBanner(message: _error),
                const AppearanceSettingsCard(),
                const SizedBox(height: 12),
                if (_customer != null)
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Expanded(
                                child: Text(
                                  _customer!['legal_name'] ?? '',
                                  style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                                ),
                              ),
                              StatusPill(value: _customer!['kyc_status'] ?? 'PENDING'),
                            ],
                          ),
                          const SizedBox(height: 8),
                          Text('${l.tr('codeLabel')}: ${_customer!['customer_code']}', style: const TextStyle(fontSize: 12)),
                          Text('GSTIN: ${_customer!['gstin'] ?? l.tr('notSet')}', style: const TextStyle(fontSize: 12)),
                          Text('IEC: ${_customer!['iec_code'] ?? l.tr('notSet')}', style: const TextStyle(fontSize: 12)),
                          Text(
                            '${l.tr('locationLabel')}: ${_customer!['city'] ?? '-'}, ${_customer!['state'] ?? '-'}',
                            style: const TextStyle(fontSize: 12),
                          ),
                        ],
                      ),
                    ),
                  ),
                const SizedBox(height: 12),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(l.tr('uploadKycDoc'), style: const TextStyle(fontWeight: FontWeight.w600)),
                        const SizedBox(height: 10),
                        DropdownButtonFormField<String>(
                          initialValue: _selectedDocType,
                          items: ['IEC_CERT', 'GST_CERT', 'PAN_CARD', 'AD_CODE_LETTER', 'KYC_FORM']
                              .map((code) => DropdownMenuItem(value: code, child: Text(l.docTypeLabel(code))))
                              .toList(),
                          onChanged: (v) => setState(() => _selectedDocType = v ?? 'IEC_CERT'),
                        ),
                        const SizedBox(height: 10),
                        FilledButton.icon(
                          onPressed: _uploadKyc,
                          icon: const Icon(Icons.upload_file),
                          label: Text(l.tr('selectUploadPdfImg')),
                        ),
                        const SizedBox(height: 12),
                        ...((_customer?['kyc_documents'] as List? ?? []).map(
                          (d) => ListTile(
                            dense: true,
                            contentPadding: EdgeInsets.zero,
                            title: Text('${d['doc_type']} — ${d['file_name']}', style: const TextStyle(fontSize: 13)),
                            trailing: StatusPill(value: d['verification_status'] ?? 'PENDING'),
                          ),
                        )),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 20),
                OutlinedButton.icon(
                  onPressed: () async {
                    await auth.logout();
                    if (context.mounted) Navigator.popUntil(context, (r) => r.isFirst);
                  },
                  icon: const Icon(Icons.logout),
                  label: Text(l.tr('signOut')),
                ),
              ],
            ),
    );
  }
}
