import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/api_client.dart';
import '../../core/models.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

class InstantEstimateScreen extends StatefulWidget {
  const InstantEstimateScreen({super.key});

  @override
  State<InstantEstimateScreen> createState() => _InstantEstimateScreenState();
}

class _InstantEstimateScreenState extends State<InstantEstimateScreen> {
  final _qtyCtrl = TextEditingController(text: '1');
  List<PortModel> _ports = [];
  String? _polId;
  String? _podId;
  String _shipmentType = 'FCL';
  String _containerType = '20GP';
  String _currency = 'USD';
  bool _loadingPorts = true;
  bool _calculating = false;
  String? _error;
  Map<String, dynamic>? _result;

  @override
  void initState() {
    super.initState();
    _loadPorts();
  }

  @override
  void dispose() {
    _qtyCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadPorts() async {
    try {
      final resp = await context.read<ApiClient>().getCached('/master/ports');
      if (!mounted) return;
      setState(() {
        _ports = (resp.data as List)
            .map((e) => PortModel.fromJson(Map<String, dynamic>.from(e)))
            .toList();
      });
    } catch (e) {
      if (mounted) setState(() => _error = ApiClient.parseError(e).message);
    } finally {
      if (mounted) setState(() => _loadingPorts = false);
    }
  }

  Future<void> _calculate() async {
    if (_polId == null || _podId == null) {
      setState(() => _error = 'Please select both origin and destination ports.');
      return;
    }
    final qty = _qtyCtrl.text.replaceAll(',', '').trim();
    if ((double.tryParse(qty) ?? 0) <= 0) {
      setState(() => _error = 'Enter a valid quantity greater than 0.');
      return;
    }
    setState(() {
      _calculating = true;
      _error = null;
      _result = null;
    });
    try {
      final resp = await context.read<ApiClient>().dio.post('/quotations/estimate', data: {
        'origin_port_id': _polId,
        'destination_port_id': _podId,
        'shipment_type': _shipmentType,
        'container_type': _shipmentType == 'FCL' ? _containerType : null,
        'quantity': qty,
        'currency_code': _currency,
      });
      if (mounted) setState(() => _result = Map<String, dynamic>.from(resp.data));
    } catch (e) {
      if (mounted) setState(() => _error = ApiClient.parseError(e).message);
    } finally {
      if (mounted) setState(() => _calculating = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('AI Instant Quotations')),
      body: _loadingPorts
          ? const Center(child: CircularProgressIndicator())
          : SingleChildScrollView(
              padding: const EdgeInsets.all(16),
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      ErrorBanner(message: _error),
                      DropdownButtonFormField<String>(
                        initialValue: _polId,
                        decoration: const InputDecoration(labelText: 'Origin Port (POL) *'),
                        items: _ports
                            .map((p) => DropdownMenuItem(value: p.id, child: Text('${p.name} (${p.unlocode})')))
                            .toList(),
                        onChanged: (v) => setState(() => _polId = v),
                      ),
                      const SizedBox(height: 14),
                      DropdownButtonFormField<String>(
                        initialValue: _podId,
                        decoration: const InputDecoration(labelText: 'Destination Port (POD) *'),
                        items: _ports
                            .map((p) => DropdownMenuItem(value: p.id, child: Text('${p.name} (${p.unlocode})')))
                            .toList(),
                        onChanged: (v) => setState(() => _podId = v),
                      ),
                      const SizedBox(height: 14),
                      Row(
                        children: [
                          Expanded(
                            child: DropdownButtonFormField<String>(
                              initialValue: _shipmentType,
                              decoration: const InputDecoration(labelText: 'Mode'),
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
                              initialValue: _currency,
                              decoration: const InputDecoration(labelText: 'Currency'),
                              items: const [
                                'USD', 'EUR', 'GBP', 'INR', 'AED', 'SAR', 'QAR', 'KWD', 'OMR', 'BHD',
                                'JPY', 'CNY', 'HKD', 'SGD', 'KRW', 'AUD', 'NZD', 'CAD', 'CHF', 'SEK',
                                'NOK', 'DKK', 'ZAR', 'BRL', 'MXN', 'TRY', 'THB', 'MYR', 'IDR', 'PHP',
                              ]
                                  .map((c) => DropdownMenuItem(value: c, child: Text(c)))
                                  .toList(),
                              onChanged: (v) => setState(() => _currency = v ?? 'USD'),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 14),
                      Row(
                        children: [
                          if (_shipmentType == 'FCL') ...[
                            Expanded(
                              child: DropdownButtonFormField<String>(
                                initialValue: _containerType,
                                decoration: const InputDecoration(labelText: 'Container'),
                                items: const ['20GP', '40GP', '40HC', '20RF', '40RF']
                                    .map((c) => DropdownMenuItem(value: c, child: Text(c)))
                                    .toList(),
                                onChanged: (v) => setState(() => _containerType = v ?? '20GP'),
                              ),
                            ),
                            const SizedBox(width: 10),
                          ],
                          Expanded(
                            child: TextFormField(
                              controller: _qtyCtrl,
                              keyboardType: const TextInputType.numberWithOptions(decimal: true),
                              decoration: InputDecoration(
                                labelText: _shipmentType == 'FCL' ? 'Containers' : 'Volume (CBM)',
                              ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 18),
                      FilledButton(
                        onPressed: _calculating ? null : _calculate,
                        style: FilledButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 14)),
                        child: Text(_calculating ? 'Calculating...' : 'Get Instant Estimate'),
                      ),
                      if (_result != null) ...[
                        const SizedBox(height: 20),
                        Container(
                          padding: const EdgeInsets.all(16),
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(12),
                            border: Border.all(color: AppTheme.brandBadgeColor(context)),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                'Tentative Estimate',
                                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppTheme.accentOrange),
                              ),
                              const SizedBox(height: 4),
                              Text(
                                '${_result!['currency_code']} ${_result!['estimated_total']}',
                                style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800),
                              ),
                              const SizedBox(height: 8),
                              Text(
                                'Tentative AI estimate only — not a binding offer. Never finalize business solely on this figure; submit an enquiry for a verified quotation.',
                                style: TextStyle(fontSize: 11, color: AppTheme.mutedTextColor(context)),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
              ),
            ),
    );
  }
}
