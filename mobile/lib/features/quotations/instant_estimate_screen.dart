import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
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

  static const _currencySymbols = <String, String>{
    'USD': r'$', 'EUR': '€', 'GBP': '£', 'INR': '₹', 'AED': 'د.إ',
    'SAR': '﷼', 'QAR': '﷼', 'KWD': 'د.ك', 'OMR': '﷼', 'BHD': '.د.ب',
    'JPY': '¥', 'CNY': '¥', 'HKD': r'HK$', 'SGD': r'S$', 'KRW': '₩',
    'AUD': r'A$', 'NZD': r'NZ$', 'CAD': r'C$', 'CHF': 'Fr', 'SEK': 'kr',
    'NOK': 'kr', 'DKK': 'kr', 'ZAR': 'R', 'BRL': r'R$', 'MXN': r'MX$',
    'TRY': '₺', 'THB': '฿', 'MYR': 'RM', 'IDR': 'Rp', 'PHP': '₱',
  };

  String _symbol(String? code) => _currencySymbols[(code ?? '').toUpperCase()] ?? (code ?? '');

  static const _currencies = [
    'INR', 'USD', 'AED', 'EUR', 'GBP', 'SAR', 'QAR', 'KWD', 'OMR', 'BHD',
    'JPY', 'CNY', 'HKD', 'SGD', 'KRW', 'AUD', 'NZD', 'CAD', 'CHF', 'SEK',
    'NOK', 'DKK', 'ZAR', 'BRL', 'MXN', 'TRY', 'THB', 'MYR', 'IDR', 'PHP',
  ];

  String _formatAmount(dynamic raw) {
    final value = double.tryParse(raw?.toString() ?? '') ?? 0;
    final fixed = value.toStringAsFixed(2);
    final parts = fixed.split('.');
    final intPart = parts[0].replaceAllMapped(
      RegExp(r'(\d)(?=(\d{3})+(?!\d))'),
      (m) => '${m[1]},',
    );
    return '$intPart.${parts[1]}';
  }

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

  Future<void> _loadPorts({bool forceRefresh = false}) async {
    try {
      final resp = await context.read<ApiClient>().getCached('/master/ports', forceRefresh: forceRefresh);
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
    final breakdown = (_result?['breakdown'] as List? ?? [])
        .map((e) => Map<String, dynamic>.from(e))
        .toList();
    final sources = (_result?['sources'] as List? ?? [])
        .map((e) => e.toString())
        .toList();

    return Scaffold(
      appBar: AppBar(title: const Text('AI Instant Quotations')),
      body: _loadingPorts
          ? ListView(
              padding: const EdgeInsets.all(16),
              children: const [
                SkeletonBox(height: 54, radius: 12),
                SizedBox(height: 14),
                SkeletonBox(height: 54, radius: 12),
                SizedBox(height: 14),
                SkeletonBox(height: 54, radius: 12),
                SizedBox(height: 18),
                SkeletonBox(height: 48, radius: 14),
              ],
            )
          : SingleChildScrollView(
              padding: const EdgeInsets.all(16),
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      ErrorBanner(message: _error),
                      if (_ports.isEmpty) ...[
                        Container(
                          padding: const EdgeInsets.all(14),
                          margin: const EdgeInsets.only(bottom: 14),
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(12),
                            border: Border.all(color: AppTheme.accentOrange.withValues(alpha: 0.45)),
                          ),
                          child: Row(
                            children: [
                              const Icon(Icons.info_outline, size: 18, color: AppTheme.accentOrange),
                              const SizedBox(width: 8),
                              const Expanded(
                                child: Text(
                                  'No ports are available yet. Tap Retry to refresh.',
                                  style: TextStyle(fontSize: 12),
                                ),
                              ),
                              TextButton(
                                onPressed: () {
                                  setState(() {
                                    _loadingPorts = true;
                                    _error = null;
                                  });
                                  _loadPorts(forceRefresh: true);
                                },
                                child: const Text('Retry'),
                              ),
                            ],
                          ),
                        ),
                      ],
                      DropdownButtonFormField<String>(
                        isExpanded: true,
                        initialValue: _polId,
                        decoration: const InputDecoration(labelText: 'Origin Port (POL) *'),
                        items: _ports
                            .map((p) => DropdownMenuItem(
                                  value: p.id,
                                  child: Text(
                                    '${p.name} (${p.unlocode})',
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ))
                            .toList(),
                        onChanged: (v) => setState(() => _polId = v),
                      ),
                      const SizedBox(height: 14),
                      DropdownButtonFormField<String>(
                        isExpanded: true,
                        initialValue: _podId,
                        decoration: const InputDecoration(labelText: 'Destination Port (POD) *'),
                        items: _ports
                            .map((p) => DropdownMenuItem(
                                  value: p.id,
                                  child: Text(
                                    '${p.name} (${p.unlocode})',
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ))
                            .toList(),
                        onChanged: (v) => setState(() => _podId = v),
                      ),
                      const SizedBox(height: 14),
                      Row(
                        children: [
                          Expanded(
                            child: DropdownButtonFormField<String>(
                              isExpanded: true,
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
                              isExpanded: true,
                              initialValue: _currency,
                              decoration: const InputDecoration(labelText: 'Currency'),
                              items: _currencies
                                  .map((c) => DropdownMenuItem(
                                        value: c,
                                        child: Text('${_symbol(c)} $c', overflow: TextOverflow.ellipsis),
                                      ))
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
                                isExpanded: true,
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
                        child: _calculating
                            ? const SizedBox(
                                height: 18,
                                width: 18,
                                child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                              )
                            : const Text('Get Instant Estimate'),
                      ),
                      AnimatedSize(
                        duration: const Duration(milliseconds: 280),
                        curve: Curves.easeOutCubic,
                        child: _calculating
                            ? const Padding(
                                padding: EdgeInsets.only(top: 18),
                                child: Column(
                                  children: [
                                    SkeletonBox(height: 92, radius: 14),
                                    SizedBox(height: 10),
                                    SkeletonBox(height: 60, radius: 12),
                                  ],
                                ),
                              )
                            : _result == null
                                ? const SizedBox.shrink()
                                : Padding(
                                    padding: const EdgeInsets.only(top: 20),
                                    child: Container(
                                      padding: const EdgeInsets.all(16),
                                      decoration: BoxDecoration(
                                        borderRadius: BorderRadius.circular(16),
                                        border: Border.all(color: AppTheme.accentOrange.withValues(alpha: 0.55)),
                                      ),
                                      child: Column(
                                        crossAxisAlignment: CrossAxisAlignment.start,
                                        children: [
                                          const Text(
                                            'Tentative Estimate',
                                            style: TextStyle(
                                              fontSize: 12,
                                              fontWeight: FontWeight.w700,
                                              color: AppTheme.accentOrange,
                                            ),
                                          ),
                                          const SizedBox(height: 4),
                                          TabularNumberText(
                                            '${_symbol(_result!['currency_code']?.toString())} ${_formatAmount(_result!['estimated_total'])}',
                                            style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800),
                                          ),
                                          if (breakdown.isNotEmpty) ...[
                                            const Divider(height: 22),
                                            const Text(
                                              'Cost Breakdown',
                                              style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
                                            ),
                                            const SizedBox(height: 6),
                                            ...breakdown.map(
                                              (item) => Padding(
                                                padding: const EdgeInsets.symmetric(vertical: 3),
                                                child: Row(
                                                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                                  children: [
                                                    Expanded(
                                                      child: Text(
                                                        item['label']?.toString() ?? '',
                                                        style: TextStyle(
                                                          fontSize: 12,
                                                          color: AppTheme.mutedTextColor(context),
                                                        ),
                                                        overflow: TextOverflow.ellipsis,
                                                      ),
                                                    ),
                                                    const SizedBox(width: 8),
                                                    TabularNumberText(
                                                      '${_symbol(item['currency_code']?.toString())} ${_formatAmount(item['amount'])}',
                                                      style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
                                                    ),
                                                  ],
                                                ),
                                              ),
                                            ),
                                          ],
                                          if (sources.isNotEmpty) ...[
                                            const Divider(height: 20),
                                            const Text(
                                              'Sources & Citations',
                                              style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700),
                                            ),
                                            const SizedBox(height: 4),
                                            ...sources.map(
                                              (s) => Padding(
                                                padding: const EdgeInsets.only(bottom: 2),
                                                child: Row(
                                                  crossAxisAlignment: CrossAxisAlignment.start,
                                                  children: [
                                                    Icon(Icons.verified_outlined, size: 12, color: AppTheme.mutedTextColor(context)),
                                                    const SizedBox(width: 5),
                                                    Expanded(
                                                      child: Text(
                                                        s,
                                                        style: TextStyle(fontSize: 11, color: AppTheme.mutedTextColor(context)),
                                                      ),
                                                    ),
                                                  ],
                                                ),
                                              ),
                                            ),
                                          ],
                                          const SizedBox(height: 10),
                                          Container(
                                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                                            decoration: BoxDecoration(
                                              color: AppTheme.accentOrange.withValues(alpha: 0.08),
                                              borderRadius: BorderRadius.circular(10),
                                            ),
                                            child: const Row(
                                              children: [
                                                Icon(Icons.schedule_outlined, size: 15, color: AppTheme.accentOrange),
                                                SizedBox(width: 6),
                                                Expanded(
                                                  child: Text(
                                                    'Est. free time at POD: 7 days detention/demurrage (verify on final booking).',
                                                    style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600),
                                                  ),
                                                ),
                                              ],
                                            ),
                                          ),
                                          const SizedBox(height: 10),
                                          Text(
                                            _result!['note']?.toString() ??
                                                'Tentative AI estimate only — not a binding offer.',
                                            style: TextStyle(fontSize: 11, color: AppTheme.mutedTextColor(context)),
                                          ),
                                          const SizedBox(height: 12),
                                          OutlinedButton.icon(
                                            onPressed: () async {
                                              final ccy = _result!['currency_code']?.toString() ?? '';
                                              final total = '${_symbol(ccy)} ${_formatAmount(_result!['estimated_total'])}';
                                              final text = 'Vyaara Tentative Freight Estimate\n'
                                                  'Mode: $_shipmentType${_shipmentType == 'FCL' ? ' ($_containerType)' : ''}\n'
                                                  'Quantity: ${_qtyCtrl.text.trim()}\n'
                                                  'Estimated Total: $total\n'
                                                  'Note: Tentative only — confirm final booking via Vyaara.';
                                              await Clipboard.setData(ClipboardData(text: text));
                                              if (context.mounted) {
                                                ScaffoldMessenger.of(context).showSnackBar(
                                                  const SnackBar(content: Text('Quote summary copied — ready to paste in WhatsApp!')),
                                                );
                                              }
                                            },
                                            icon: const Icon(Icons.share_outlined, size: 16),
                                            label: const Text('Copy for WhatsApp'),
                                          ),
                                        ],
                                      ),
                                    ),
                                  ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
    );
  }
}
