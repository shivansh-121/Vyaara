import 'dart:convert';
import 'dart:typed_data';
import 'package:dio/dio.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../../core/api_client.dart';
import '../../core/l10n.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import 'auth_provider.dart';

class ProfileKycScreen extends StatefulWidget {
  const ProfileKycScreen({super.key});

  @override
  State<ProfileKycScreen> createState() => _ProfileKycScreenState();
}

class _ProfileKycScreenState extends State<ProfileKycScreen> {
  static const _avatarKeyPrefix = 'vyaara_avatar_';
  Map<String, dynamic>? _customer;
  Uint8List? _avatarBytes;
  bool _loading = true;
  String? _error;
  String _selectedDocType = 'IEC_CERT';

  @override
  void initState() {
    super.initState();
    _loadAvatar();
    _loadCustomer();
  }

  Future<void> _loadAvatar() async {
    final uid = context.read<AuthProvider>().user?.id ?? 'default';
    final prefs = await SharedPreferences.getInstance();
    final encoded = prefs.getString('$_avatarKeyPrefix$uid');
    if (encoded != null && encoded.isNotEmpty && mounted) {
      try {
        setState(() => _avatarBytes = base64Decode(encoded));
      } catch (_) {}
    }
  }

  Future<void> _pickAvatar() async {
    final picked = await FilePicker.platform.pickFiles(
      type: FileType.image,
      withData: true,
    );
    if (picked == null || picked.files.isEmpty) return;
    final bytes = picked.files.first.bytes;
    if (bytes == null) return;
    setState(() => _avatarBytes = bytes);
    final uid = context.read<AuthProvider>().user?.id ?? 'default';
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('$_avatarKeyPrefix$uid', base64Encode(bytes));
  }

  Future<void> _openEditSheet() async {
    if (_customer == null) return;
    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (_) => _EditProfileSheet(
        customer: _customer!,
        onSaved: (updated) {
          if (mounted) setState(() => _customer = updated);
        },
        onError: (msg) {
          if (mounted) setState(() => _error = msg);
        },
      ),
    );
    if (saved == true && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Profile & business details updated.')),
      );
    }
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
      appBar: AppBar(
        title: const Text(
          'Profile',
          style: TextStyle(fontSize: 22, fontWeight: FontWeight.w800, letterSpacing: -0.3),
        ),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                ErrorBanner(message: _error),
                // Profile Avatar & Edit Header Card
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Row(
                      children: [
                        GestureDetector(
                          onTap: _pickAvatar,
                          child: Stack(
                            children: [
                              CircleAvatar(
                                radius: 34,
                                backgroundColor: AppTheme.warmTaupe.withValues(alpha: 0.18),
                                backgroundImage: _avatarBytes != null ? MemoryImage(_avatarBytes!) : null,
                                child: _avatarBytes == null
                                    ? const Icon(Icons.person_rounded, size: 36, color: AppTheme.warmTaupe)
                                    : null,
                              ),
                              Positioned(
                                right: 0,
                                bottom: 0,
                                child: Container(
                                  padding: const EdgeInsets.all(5),
                                  decoration: const BoxDecoration(
                                    color: AppTheme.accentOrange,
                                    shape: BoxShape.circle,
                                  ),
                                  child: const Icon(Icons.camera_alt_rounded, size: 13, color: Colors.white),
                                ),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(width: 14),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                auth.user?.fullName ?? 'Exporter',
                                style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800),
                              ),
                              const SizedBox(height: 2),
                              Text(
                                auth.user?.email ?? '',
                                style: TextStyle(fontSize: 12, color: AppTheme.mutedTextColor(context)),
                                overflow: TextOverflow.ellipsis,
                              ),
                              const SizedBox(height: 8),
                              OutlinedButton.icon(
                                onPressed: _customer != null ? _openEditSheet : null,
                                icon: const Icon(Icons.edit_outlined, size: 15),
                                label: const Text('Edit Profile & Business'),
                                style: OutlinedButton.styleFrom(
                                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                                  visualDensity: VisualDensity.compact,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 12),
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
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        const Text(
                          'Uploaded Documents',
                          style: TextStyle(fontWeight: FontWeight.w800, fontSize: 15),
                        ),
                        const SizedBox(height: 10),
                        if ((_customer?['kyc_documents'] as List? ?? []).isEmpty)
                          Padding(
                            padding: const EdgeInsets.symmetric(vertical: 10),
                            child: Text(
                              'No documents uploaded yet.',
                              style: TextStyle(fontSize: 12, color: AppTheme.mutedTextColor(context)),
                            ),
                          )
                        else
                          ...((_customer?['kyc_documents'] as List? ?? []).map(
                            (d) => ListTile(
                              dense: true,
                              contentPadding: EdgeInsets.zero,
                              leading: const Icon(Icons.description_outlined, size: 20, color: AppTheme.warmTaupe),
                              title: Text(
                                '${d['doc_type']} — ${d['file_name']}',
                                style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
                                overflow: TextOverflow.ellipsis,
                              ),
                              trailing: StatusPill(value: d['verification_status'] ?? 'PENDING'),
                            ),
                          )),
                        const SizedBox(height: 12),
                        FilledButton.icon(
                          onPressed: _customer == null
                              ? null
                              : () async {
                                  final uploaded = await showModalBottomSheet<bool>(
                                    context: context,
                                    isScrollControlled: true,
                                    showDragHandle: true,
                                    shape: const RoundedRectangleBorder(
                                      borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
                                    ),
                                    builder: (_) => _UploadKycSheet(
                                      customerId: _customer!['id'].toString(),
                                      initialDocType: _selectedDocType,
                                      onError: (msg) {
                                        if (mounted) setState(() => _error = msg);
                                      },
                                    ),
                                  );
                                  if (uploaded == true) {
                                    await _loadCustomer();
                                  }
                                },
                          icon: const Icon(Icons.upload_file),
                          label: const Text('Upload Document'),
                          style: FilledButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 13)),
                        ),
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

class _EditProfileSheet extends StatefulWidget {
  final Map<String, dynamic> customer;
  final ValueChanged<Map<String, dynamic>> onSaved;
  final ValueChanged<String> onError;

  const _EditProfileSheet({
    required this.customer,
    required this.onSaved,
    required this.onError,
  });

  @override
  State<_EditProfileSheet> createState() => _EditProfileSheetState();
}

class _EditProfileSheetState extends State<_EditProfileSheet> {
  late final TextEditingController _nameCtrl;
  late final TextEditingController _companyCtrl;
  late final TextEditingController _phoneCtrl;
  late final TextEditingController _cityCtrl;
  late final TextEditingController _stateCtrl;
  late final TextEditingController _gstinCtrl;
  late final TextEditingController _iecCtrl;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _nameCtrl = TextEditingController(text: context.read<AuthProvider>().user?.fullName ?? '');
    _companyCtrl = TextEditingController(text: widget.customer['legal_name']?.toString() ?? widget.customer['company_legal_name']?.toString() ?? '');
    _phoneCtrl = TextEditingController(text: widget.customer['phone']?.toString() ?? '');
    _cityCtrl = TextEditingController(text: widget.customer['city']?.toString() ?? '');
    _stateCtrl = TextEditingController(text: widget.customer['state']?.toString() ?? '');
    _gstinCtrl = TextEditingController(text: widget.customer['gstin']?.toString() ?? '');
    _iecCtrl = TextEditingController(text: widget.customer['iec_code']?.toString() ?? '');
  }

  @override
  void dispose() {
    _nameCtrl.dispose();
    _companyCtrl.dispose();
    _phoneCtrl.dispose();
    _cityCtrl.dispose();
    _stateCtrl.dispose();
    _gstinCtrl.dispose();
    _iecCtrl.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    setState(() => _saving = true);
    try {
      final cid = widget.customer['id'];
      final newName = _nameCtrl.text.trim();
      final resp = await context.read<ApiClient>().dio.patch(
        '/customers/$cid',
        data: {
          'legal_name': _companyCtrl.text.trim(),
          'primary_contact_name': newName,
          'city': _cityCtrl.text.trim(),
          'state': _stateCtrl.text.trim(),
        },
      );
      if (mounted && newName.isNotEmpty) {
        context.read<AuthProvider>().updateLocalFullName(newName);
      }
      widget.onSaved(Map<String, dynamic>.from(resp.data));
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) setState(() => _saving = false);
      widget.onError(ApiClient.parseError(e).message);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(
        left: 20,
        right: 20,
        top: 8,
        bottom: MediaQuery.of(context).viewInsets.bottom + 24,
      ),
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text(
              'Edit Profile & Business Details',
              style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _nameCtrl,
              decoration: const InputDecoration(labelText: 'Account / Contact Name'),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _companyCtrl,
              decoration: const InputDecoration(labelText: 'Company Legal Name'),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _phoneCtrl,
              keyboardType: TextInputType.phone,
              decoration: const InputDecoration(labelText: 'Phone Number'),
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _cityCtrl,
                    decoration: const InputDecoration(labelText: 'City'),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: TextField(
                    controller: _stateCtrl,
                    decoration: const InputDecoration(labelText: 'State'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _gstinCtrl,
              enabled: false,
              decoration: const InputDecoration(
                labelText: 'GSTIN (locked — contact admin to change)',
                suffixIcon: Icon(Icons.lock_outline, size: 16),
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _iecCtrl,
              enabled: false,
              decoration: const InputDecoration(
                labelText: 'DGFT IEC (locked — contact admin to change)',
                suffixIcon: Icon(Icons.lock_outline, size: 16),
              ),
            ),
            const SizedBox(height: 20),
            FilledButton(
              onPressed: _saving ? null : _save,
              style: FilledButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 14)),
              child: Text(_saving ? 'Saving...' : 'Save Changes'),
            ),
          ],
        ),
      ),
    );
  }
}

class _UploadKycSheet extends StatefulWidget {
  final String customerId;
  final String initialDocType;
  final ValueChanged<String> onError;

  const _UploadKycSheet({
    required this.customerId,
    required this.initialDocType,
    required this.onError,
  });

  @override
  State<_UploadKycSheet> createState() => _UploadKycSheetState();
}

class _UploadKycSheetState extends State<_UploadKycSheet> {
  late String _docType;
  bool _uploading = false;

  @override
  void initState() {
    super.initState();
    _docType = widget.initialDocType;
  }

  Future<void> _pickAndUpload() async {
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

    setState(() => _uploading = true);
    try {
      final formData = FormData.fromMap({
        'doc_type': _docType,
        'file': multipart,
      });
      await context.read<ApiClient>().dio.post(
        '/customers/${widget.customerId}/kyc-documents',
        data: formData,
      );
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) setState(() => _uploading = false);
      widget.onError(ApiClient.parseError(e).message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return Padding(
      padding: EdgeInsets.only(
        left: 20,
        right: 20,
        top: 8,
        bottom: MediaQuery.of(context).viewInsets.bottom + 24,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text(
            'Upload Document',
            style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
          ),
          const SizedBox(height: 16),
          DropdownButtonFormField<String>(
            initialValue: _docType,
            decoration: const InputDecoration(labelText: 'Document Type'),
            items: ['IEC_CERT', 'GST_CERT', 'PAN_CARD', 'AD_CODE_LETTER', 'KYC_FORM']
                .map((code) => DropdownMenuItem(value: code, child: Text(l.docTypeLabel(code))))
                .toList(),
            onChanged: (v) => setState(() => _docType = v ?? 'IEC_CERT'),
          ),
          const SizedBox(height: 18),
          FilledButton.icon(
            onPressed: _uploading ? null : _pickAndUpload,
            icon: const Icon(Icons.upload_file),
            label: Text(_uploading ? 'Uploading...' : 'Select PDF / Image & Upload'),
            style: FilledButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 14)),
          ),
        ],
      ),
    );
  }
}
