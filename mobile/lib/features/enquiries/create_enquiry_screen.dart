import 'package:dio/dio.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/api_client.dart';
import '../../core/l10n.dart';
import '../../core/models.dart';
import '../../core/widgets.dart';

class CreateEnquiryScreen extends StatefulWidget {
  const CreateEnquiryScreen({super.key});

  @override
  State<CreateEnquiryScreen> createState() => _CreateEnquiryScreenState();
}

class _CreateEnquiryScreenState extends State<CreateEnquiryScreen> {
  final _formKey = GlobalKey<FormState>();
  final _shipperCtrl = TextEditingController();
  final _consigneeCtrl = TextEditingController();
  final _originCityCtrl = TextEditingController(text: 'Surat');
  final _destCityCtrl = TextEditingController(text: 'Dubai');
  final _cargoCtrl = TextEditingController();
  final _hsCtrl = TextEditingController();
  final _pkgsCtrl = TextEditingController(text: '10');
  final _grossCtrl = TextEditingController();
  final _netCtrl = TextEditingController();
  final _volumeCtrl = TextEditingController();
  final _contCountCtrl = TextEditingController(text: '1');
  final _valueCtrl = TextEditingController();
  final _dgUnCtrl = TextEditingController();

  List<PortModel> _ports = [];
  String? _originPortId;
  String? _destPortId;
  String _shipmentType = 'FCL';
  String _containerType = '20GP';
  String _incoterm = 'CFR';
  bool _isDg = false;
  bool _submitting = false;
  String? _error;
  PlatformFile? _invoiceFile;
  PlatformFile? _packingFile;

  @override
  void initState() {
    super.initState();
    _loadPorts();
  }

  @override
  void dispose() {
    _shipperCtrl.dispose();
    _consigneeCtrl.dispose();
    _originCityCtrl.dispose();
    _destCityCtrl.dispose();
    _cargoCtrl.dispose();
    _hsCtrl.dispose();
    _pkgsCtrl.dispose();
    _grossCtrl.dispose();
    _netCtrl.dispose();
    _volumeCtrl.dispose();
    _contCountCtrl.dispose();
    _valueCtrl.dispose();
    _dgUnCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadPorts() async {
    try {
      final resp = await context.read<ApiClient>().dio.get('/master/ports');
      if (!mounted) return;
      setState(() {
        _ports = (resp.data as List)
            .map((e) => PortModel.fromJson(Map<String, dynamic>.from(e)))
            .toList();
      });
    } catch (_) {
      // ignore if ports haven't been configured yet
    }
  }

  Future<void> _pickFile(bool isInvoice) async {
    final res = await FilePicker.platform.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['pdf', 'png', 'jpg', 'jpeg', 'xlsx', 'csv'],
      withData: true,
    );
    if (res != null && res.files.isNotEmpty) {
      setState(() {
        if (isInvoice) {
          _invoiceFile = res.files.first;
        } else {
          _packingFile = res.files.first;
        }
      });
    }
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() {
      _submitting = true;
      _error = null;
    });
    final api = context.read<ApiClient>();
    try {
      final resp = await api.dio.post('/enquiries', data: {
        'shipper_name': _shipperCtrl.text.trim(),
        'consignee_name': _consigneeCtrl.text.trim(),
        'origin_city': _originCityCtrl.text.trim(),
        'origin_port_id': _originPortId,
        'destination_city': _destCityCtrl.text.trim(),
        'destination_port_id': _destPortId,
        'transport_mode': 'SEA',
        'operation_type': 'EXPORT',
        'shipment_type': _shipmentType,
        'cargo_description': _cargoCtrl.text.trim(),
        'hs_code': _hsCtrl.text.trim().isEmpty ? null : _hsCtrl.text.trim(),
        'package_count': int.parse(_pkgsCtrl.text.trim()),
        'gross_weight_kg': _grossCtrl.text.trim(),
        'net_weight_kg': _netCtrl.text.trim(),
        'volume_cbm': _volumeCtrl.text.trim().isEmpty ? null : _volumeCtrl.text.trim(),
        'container_type': _shipmentType == 'FCL' ? _containerType : null,
        'container_count': _shipmentType == 'FCL' ? int.parse(_contCountCtrl.text.trim()) : 0,
        'cargo_value': _valueCtrl.text.trim().isEmpty ? null : _valueCtrl.text.trim(),
        'cargo_value_currency': 'USD',
        'incoterm': _incoterm,
        'is_dangerous_goods': _isDg,
        'dg_un_number': _isDg ? _dgUnCtrl.text.trim() : null,
      });

      final enquiryId = resp.data['id'].toString();
      for (final pair in [
        ('COMMERCIAL_INVOICE', _invoiceFile),
        ('PACKING_LIST', _packingFile),
      ]) {
        final file = pair.$2;
        if (file != null && file.bytes != null) {
          final fd = FormData.fromMap({
            'attachment_type': pair.$1,
            'file': MultipartFile.fromBytes(file.bytes!, filename: file.name),
          });
          await api.dio.post('/enquiries/$enquiryId/attachments', data: fd);
        }
      }
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      setState(() => _error = ApiClient.parseError(e).message);
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return Scaffold(
      appBar: AppBar(
        title: Text(l.tr('newSeaExportEnquiryTitle')),
        actions: const [AppearanceAndLanguageActions()],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Form(
              key: _formKey,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  ErrorBanner(message: _error),
                  TextFormField(
                    controller: _shipperCtrl,
                    decoration: InputDecoration(labelText: l.tr('shipperNameReq')),
                    validator: (v) => v == null || v.trim().length < 2 ? l.tr('required') : null,
                  ),
                  const SizedBox(height: 10),
                  TextFormField(
                    controller: _consigneeCtrl,
                    decoration: InputDecoration(labelText: l.tr('consigneeNameReq')),
                    validator: (v) => v == null || v.trim().length < 2 ? l.tr('required') : null,
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: TextFormField(
                          controller: _originCityCtrl,
                          decoration: InputDecoration(labelText: l.tr('originCityReq')),
                          validator: (v) => v == null || v.isEmpty ? l.tr('required') : null,
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: TextFormField(
                          controller: _destCityCtrl,
                          decoration: InputDecoration(labelText: l.tr('destinationCityReq')),
                          validator: (v) => v == null || v.isEmpty ? l.tr('required') : null,
                        ),
                      ),
                    ],
                  ),
                  if (_ports.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    DropdownButtonFormField<String>(
                      initialValue: _originPortId,
                      decoration: InputDecoration(labelText: l.tr('preferredPol')),
                      items: _ports
                          .map((p) => DropdownMenuItem(value: p.id, child: Text('${p.unlocode} - ${p.name}')))
                          .toList(),
                      onChanged: (v) => setState(() => _originPortId = v),
                    ),
                    const SizedBox(height: 10),
                    DropdownButtonFormField<String>(
                      initialValue: _destPortId,
                      decoration: InputDecoration(labelText: l.tr('destinationPort')),
                      items: _ports
                          .map((p) => DropdownMenuItem(value: p.id, child: Text('${p.unlocode} - ${p.name}')))
                          .toList(),
                      onChanged: (v) => setState(() => _destPortId = v),
                    ),
                  ],
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: DropdownButtonFormField<String>(
                          initialValue: _shipmentType,
                          decoration: InputDecoration(labelText: l.tr('shipmentType')),
                          items: const [
                            DropdownMenuItem(value: 'FCL', child: Text('FCL')),
                            DropdownMenuItem(value: 'LCL', child: Text('LCL')),
                          ],
                          onChanged: (v) => setState(() => _shipmentType = v ?? 'FCL'),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: DropdownButtonFormField<String>(
                          initialValue: _incoterm,
                          decoration: InputDecoration(labelText: l.tr('incotermLabel')),
                          items: const ['EXW', 'FCA', 'FOB', 'CFR', 'CIF', 'DAP', 'DDP']
                              .map((i) => DropdownMenuItem(value: i, child: Text(i)))
                              .toList(),
                          onChanged: (v) => setState(() => _incoterm = v ?? 'CFR'),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  if (_shipmentType == 'FCL')
                    Row(
                      children: [
                        Expanded(
                          child: DropdownButtonFormField<String>(
                            initialValue: _containerType,
                            decoration: InputDecoration(labelText: l.tr('containerSize')),
                            items: const ['20GP', '40GP', '40HC', '20RF', '40RF']
                                .map((c) => DropdownMenuItem(value: c, child: Text(c)))
                                .toList(),
                            onChanged: (v) => setState(() => _containerType = v ?? '20GP'),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: TextFormField(
                            controller: _contCountCtrl,
                            keyboardType: TextInputType.number,
                            decoration: InputDecoration(labelText: l.tr('containerCount')),
                            validator: (v) => (int.tryParse(v ?? '') ?? 0) < 1 ? l.tr('min1Container') : null,
                          ),
                        ),
                      ],
                    )
                  else
                    TextFormField(
                      controller: _volumeCtrl,
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      decoration: InputDecoration(labelText: l.tr('cargoVolumeCbm')),
                      validator: (v) => _shipmentType == 'LCL' && (v == null || v.isEmpty) ? l.tr('requiredForLcl') : null,
                    ),
                  const SizedBox(height: 10),
                  TextFormField(
                    controller: _cargoCtrl,
                    decoration: InputDecoration(labelText: l.tr('cargoDescriptionReq')),
                    validator: (v) => v == null || v.trim().length < 3 ? l.tr('required') : null,
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: TextFormField(
                          controller: _hsCtrl,
                          decoration: InputDecoration(labelText: l.tr('hsCodeOptional')),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: TextFormField(
                          controller: _pkgsCtrl,
                          keyboardType: TextInputType.number,
                          decoration: InputDecoration(labelText: l.tr('packagesReq')),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: TextFormField(
                          controller: _grossCtrl,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          decoration: InputDecoration(labelText: l.tr('grossWeightReq')),
                          validator: (v) => (double.tryParse(v ?? '') ?? 0) <= 0 ? l.tr('mustBeGtZero') : null,
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: TextFormField(
                          controller: _netCtrl,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          decoration: InputDecoration(labelText: l.tr('netWeightReq')),
                          validator: (v) {
                            final net = double.tryParse(v ?? '');
                            final gross = double.tryParse(_grossCtrl.text);
                            if (net == null || net < 0) return l.tr('required');
                            if (gross != null && net > gross) return l.tr('cannotExceedGross');
                            return null;
                          },
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  TextFormField(
                    controller: _valueCtrl,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    decoration: InputDecoration(labelText: l.tr('cargoValueOptional')),
                  ),
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(l.tr('dangerousGoodsImdg'), style: const TextStyle(fontSize: 13)),
                    value: _isDg,
                    onChanged: (v) => setState(() => _isDg = v),
                  ),
                  if (_isDg)
                    TextFormField(
                      controller: _dgUnCtrl,
                      decoration: InputDecoration(labelText: l.tr('unNumberReq')),
                      validator: (v) => _isDg && (v == null || v.isEmpty) ? l.tr('requiredForDg') : null,
                    ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed: () => _pickFile(true),
                          icon: const Icon(Icons.attach_file, size: 16),
                          label: Text(
                            _invoiceFile?.name ?? l.tr('attachCommercialInvoice'),
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed: () => _pickFile(false),
                          icon: const Icon(Icons.attach_file, size: 16),
                          label: Text(
                            _packingFile?.name ?? l.tr('attachPackingList'),
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 18),
                  FilledButton(
                    onPressed: _submitting ? null : _submit,
                    style: FilledButton.styleFrom(
                      padding: const EdgeInsets.symmetric(vertical: 14),
                    ),
                    child: Text(_submitting ? l.tr('submitting') : l.tr('submitFreightEnquiry')),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
