import 'package:dio/dio.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/api_client.dart';
import '../../core/l10n.dart';
import '../../core/models.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

class CreateEnquiryScreen extends StatefulWidget {
  final Map<String, dynamic>? initialData;
  const CreateEnquiryScreen({super.key, this.initialData});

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
  int _step = 0;

  static const _stepTitles = ['Route & Shipment', 'Cargo Details', 'Documents & Review'];

  String _cleanNumber(String raw) => raw.replaceAll(',', '').trim();

  @override
  void initState() {
    super.initState();
    final d = widget.initialData;
    if (d != null) {
      _shipperCtrl.text = d['shipper_name']?.toString() ?? '';
      _consigneeCtrl.text = d['consignee_name']?.toString() ?? '';
      if ((d['origin_city']?.toString() ?? '').isNotEmpty) {
        _originCityCtrl.text = d['origin_city'].toString();
      }
      if ((d['destination_city']?.toString() ?? '').isNotEmpty) {
        _destCityCtrl.text = d['destination_city'].toString();
      }
      _cargoCtrl.text = d['cargo_description']?.toString() ?? '';
      _hsCtrl.text = d['hs_code']?.toString() ?? '';
      if (d['package_count'] != null) _pkgsCtrl.text = d['package_count'].toString();
      if (d['gross_weight_kg'] != null) _grossCtrl.text = d['gross_weight_kg'].toString();
      if (d['net_weight_kg'] != null) _netCtrl.text = d['net_weight_kg'].toString();
      if (d['volume_cbm'] != null) _volumeCtrl.text = d['volume_cbm'].toString();
      if (d['container_count'] != null) _contCountCtrl.text = d['container_count'].toString();
      if (d['cargo_value'] != null) _valueCtrl.text = d['cargo_value'].toString();
      if (d['shipment_type'] != null) _shipmentType = d['shipment_type'].toString();
      if (d['container_type'] != null) _containerType = d['container_type'].toString();
      if (d['incoterm'] != null) _incoterm = d['incoterm'].toString();
    }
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

  void _nextStep() {
    setState(() => _error = null);
    if (!_formKey.currentState!.validate()) return;
    if (_step < 2) {
      setState(() => _step += 1);
    }
  }

  void _prevStep() {
    setState(() => _error = null);
    if (_step > 0) {
      setState(() => _step -= 1);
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
      final cleanPkgs = _cleanNumber(_pkgsCtrl.text);
      final cleanGross = _cleanNumber(_grossCtrl.text);
      final cleanNet = _cleanNumber(_netCtrl.text);
      final cleanVol = _cleanNumber(_volumeCtrl.text);
      final cleanContCount = _cleanNumber(_contCountCtrl.text);
      final cleanValue = _cleanNumber(_valueCtrl.text);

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
        'package_count': int.parse(cleanPkgs),
        'gross_weight_kg': cleanGross,
        'net_weight_kg': cleanNet,
        'volume_cbm': cleanVol.isEmpty ? null : cleanVol,
        'container_type': _shipmentType == 'FCL' ? _containerType : null,
        'container_count': _shipmentType == 'FCL' ? int.parse(cleanContCount) : 0,
        'cargo_value': cleanValue.isEmpty ? null : cleanValue,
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

  Widget _buildStepHeader(BuildContext context) {
    final accent = AppTheme.brandBadgeColor(context);
    final muted = AppTheme.mutedTextColor(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: List.generate(_stepTitles.length, (i) {
            final active = i <= _step;
            return Expanded(
              child: Container(
                height: 4,
                margin: EdgeInsets.only(right: i < _stepTitles.length - 1 ? 6 : 0),
                decoration: BoxDecoration(
                  color: active ? accent : muted.withValues(alpha: 0.25),
                  borderRadius: BorderRadius.circular(2),
                ),
              ),
            );
          }),
        ),
        const SizedBox(height: 10),
        Text(
          'Step ${_step + 1} of ${_stepTitles.length} · ${_stepTitles[_step]}',
          style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: muted),
        ),
      ],
    );
  }

  Widget _buildStep1(AppLocalizations l) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        TextFormField(
          controller: _shipperCtrl,
          decoration: InputDecoration(labelText: l.tr('shipperNameReq')),
          validator: (v) => v == null || v.trim().length < 2 ? l.tr('required') : null,
        ),
        const SizedBox(height: 14),
        TextFormField(
          controller: _consigneeCtrl,
          decoration: InputDecoration(labelText: l.tr('consigneeNameReq')),
          validator: (v) => v == null || v.trim().length < 2 ? l.tr('required') : null,
        ),
        const SizedBox(height: 14),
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
          const SizedBox(height: 14),
          DropdownButtonFormField<String>(
            isExpanded: true,
            initialValue: _originPortId,
            decoration: InputDecoration(labelText: l.tr('preferredPol')),
            items: _ports
                .map((p) => DropdownMenuItem(
                      value: p.id,
                      child: Text('${p.name} (${p.unlocode})', overflow: TextOverflow.ellipsis),
                    ))
                .toList(),
            onChanged: (v) => setState(() => _originPortId = v),
          ),
          const SizedBox(height: 14),
          DropdownButtonFormField<String>(
            isExpanded: true,
            initialValue: _destPortId,
            decoration: InputDecoration(labelText: l.tr('destinationPort')),
            items: _ports
                .map((p) => DropdownMenuItem(
                      value: p.id,
                      child: Text('${p.name} (${p.unlocode})', overflow: TextOverflow.ellipsis),
                    ))
                .toList(),
            onChanged: (v) => setState(() => _destPortId = v),
          ),
        ],
        const SizedBox(height: 14),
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
        const SizedBox(height: 14),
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
                  validator: (v) => (int.tryParse(_cleanNumber(v ?? '')) ?? 0) < 1 ? l.tr('min1Container') : null,
                ),
              ),
            ],
          )
        else
          TextFormField(
            controller: _volumeCtrl,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: InputDecoration(labelText: l.tr('cargoVolumeCbm')),
            validator: (v) =>
                _shipmentType == 'LCL' && (double.tryParse(_cleanNumber(v ?? '')) ?? 0) <= 0 ? l.tr('requiredForLcl') : null,
          ),
      ],
    );
  }

  Widget _buildStep2(AppLocalizations l) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        TextFormField(
          controller: _cargoCtrl,
          maxLines: 2,
          decoration: InputDecoration(labelText: l.tr('cargoDescriptionReq')),
          validator: (v) => v == null || v.trim().length < 3 ? l.tr('required') : null,
        ),
        const SizedBox(height: 14),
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
                validator: (v) => (int.tryParse(_cleanNumber(v ?? '')) ?? 0) < 1 ? l.tr('required') : null,
              ),
            ),
          ],
        ),
        const SizedBox(height: 14),
        Row(
          children: [
            Expanded(
              child: TextFormField(
                controller: _grossCtrl,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: InputDecoration(labelText: l.tr('grossWeightReq')),
                validator: (v) => (double.tryParse(_cleanNumber(v ?? '')) ?? 0) <= 0 ? l.tr('mustBeGtZero') : null,
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: TextFormField(
                controller: _netCtrl,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: InputDecoration(labelText: l.tr('netWeightReq')),
                validator: (v) {
                  final net = double.tryParse(_cleanNumber(v ?? ''));
                  final gross = double.tryParse(_cleanNumber(_grossCtrl.text));
                  if (net == null || net < 0) return l.tr('required');
                  if (gross != null && net > gross) return l.tr('cannotExceedGross');
                  return null;
                },
              ),
            ),
          ],
        ),
        const SizedBox(height: 14),
        TextFormField(
          controller: _valueCtrl,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: InputDecoration(labelText: l.tr('cargoValueOptional')),
          validator: (v) {
            final clean = _cleanNumber(v ?? '');
            if (clean.isEmpty) return null;
            return (double.tryParse(clean) ?? -1) < 0 ? 'Enter a valid amount' : null;
          },
        ),
        const SizedBox(height: 8),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: Text(l.tr('dangerousGoodsImdg'), style: const TextStyle(fontSize: 13)),
          value: _isDg,
          onChanged: (v) => setState(() => _isDg = v),
        ),
        if (_isDg) ...[
          const SizedBox(height: 8),
          TextFormField(
            controller: _dgUnCtrl,
            decoration: InputDecoration(labelText: l.tr('unNumberReq')),
            validator: (v) => _isDg && (v == null || v.isEmpty) ? l.tr('requiredForDg') : null,
          ),
        ],
      ],
    );
  }

  Widget _summaryRow(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label, style: TextStyle(fontSize: 12, color: AppTheme.mutedTextColor(context))),
          Flexible(
            child: Text(value, textAlign: TextAlign.right, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
          ),
        ],
      ),
    );
  }

  Widget _buildStep3(AppLocalizations l) {
    final cleanValue = _cleanNumber(_valueCtrl.text);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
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
        const SizedBox(height: 16),
        Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: Theme.of(context).dividerColor),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('Review Summary', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700)),
              const Divider(height: 16),
              _summaryRow('Route', '${_originCityCtrl.text.trim()} → ${_destCityCtrl.text.trim()}'),
              _summaryRow('Shipper', _shipperCtrl.text.trim()),
              _summaryRow('Consignee', _consigneeCtrl.text.trim()),
              _summaryRow('Mode / Incoterm', '$_shipmentType · $_incoterm'),
              _summaryRow('Weights', '${_cleanNumber(_grossCtrl.text)} kg gross / ${_cleanNumber(_netCtrl.text)} kg net'),
              if (cleanValue.isNotEmpty) _summaryRow('Cargo Value', 'USD $cleanValue'),
            ],
          ),
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return Scaffold(
      appBar: AppBar(
        title: Text(l.tr('newSeaExportEnquiryTitle')),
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
                  _buildStepHeader(context),
                  const SizedBox(height: 16),
                  ErrorBanner(message: _error),
                  if (_step == 0) _buildStep1(l),
                  if (_step == 1) _buildStep2(l),
                  if (_step == 2) _buildStep3(l),
                  const SizedBox(height: 22),
                  Row(
                    children: [
                      if (_step > 0) ...[
                        Expanded(
                          child: OutlinedButton(
                            onPressed: _submitting ? null : _prevStep,
                            style: OutlinedButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 14)),
                            child: const Text('Back'),
                          ),
                        ),
                        const SizedBox(width: 10),
                      ],
                      Expanded(
                        flex: 2,
                        child: FilledButton(
                          onPressed: _submitting ? null : (_step < 2 ? _nextStep : _submit),
                          style: FilledButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 14)),
                          child: Text(
                            _step < 2
                                ? 'Next'
                                : (_submitting ? l.tr('submitting') : l.tr('submitFreightEnquiry')),
                          ),
                        ),
                      ),
                    ],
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
