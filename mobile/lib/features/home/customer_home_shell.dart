import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/api_client.dart';
import '../../core/l10n.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../auth/auth_provider.dart';
import '../auth/profile_kyc_screen.dart';
import '../enquiries/create_enquiry_screen.dart';
import '../enquiries/enquiries_tab.dart';
import '../finance/invoices_tab.dart';
import '../quotations/quotations_tab.dart';
import '../shipments/shipments_tab.dart';

class CustomerHomeShell extends StatefulWidget {
  const CustomerHomeShell({super.key});

  @override
  State<CustomerHomeShell> createState() => _CustomerHomeShellState();
}

class _CustomerHomeShellState extends State<CustomerHomeShell> {
  int _index = 0;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final user = context.watch<AuthProvider>().user;
    final titles = [
      l.tr('tabOverviewTitle'),
      l.tr('tabEnquiriesTitle'),
      l.tr('tabQuotesTitle'),
      l.tr('tabShipmentsTitle'),
      l.tr('tabInvoicesTitle'),
    ];
    final tabs = [
      _OverviewTab(onSwitchTab: (i) => setState(() => _index = i)),
      const EnquiriesTab(),
      const QuotationsTab(),
      const ShipmentsTab(),
      const InvoicesTab(),
    ];

    return Scaffold(
      appBar: AppBar(
        title: Text(titles[_index], style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
        actions: [
          const AppearanceAndLanguageActions(),
          IconButton(
            icon: const Icon(Icons.business_outlined),
            tooltip: user?.fullName ?? l.tr('profileKycTitle'),
            onPressed: () {
              Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const ProfileKycScreen()),
              );
            },
          ),
        ],
      ),
      body: tabs[_index],
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (i) => setState(() => _index = i),
        destinations: [
          NavigationDestination(icon: const Icon(Icons.dashboard_outlined), label: l.tr('navHome')),
          NavigationDestination(icon: const Icon(Icons.inbox_outlined), label: l.tr('navEnquiries')),
          NavigationDestination(icon: const Icon(Icons.request_quote_outlined), label: l.tr('navQuotes')),
          NavigationDestination(icon: const Icon(Icons.directions_boat_outlined), label: l.tr('navShipments')),
          NavigationDestination(icon: const Icon(Icons.receipt_long_outlined), label: l.tr('navInvoices')),
        ],
      ),
    );
  }
}

class _OverviewTab extends StatefulWidget {
  final ValueChanged<int> onSwitchTab;
  const _OverviewTab({required this.onSwitchTab});

  @override
  State<_OverviewTab> createState() => _OverviewTabState();
}

class _OverviewTabState extends State<_OverviewTab> {
  Map<String, dynamic>? _stats;
  List<Map<String, dynamic>> _notifications = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final api = context.read<ApiClient>();
    try {
      final results = await Future.wait([
        api.dio.get('/reports/dashboard'),
        api.dio.get('/notifications'),
      ]);
      if (!mounted) return;
      setState(() {
        _stats = Map<String, dynamic>.from(results[0].data);
        _notifications = (results[1].data as List).map((e) => Map<String, dynamic>.from(e)).toList();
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

  Future<void> _markNotificationRead(String id) async {
    try {
      await context.read<ApiClient>().dio.post('/notifications/$id/read');
      await _load();
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = ApiClient.parseError(e).message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final user = context.watch<AuthProvider>().user;
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final unreadBg = isDark ? const Color(0xFF1E293B) : const Color(0xFFF8FAFC);

    return RefreshIndicator(
      onRefresh: _load,
      child: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                ErrorBanner(message: _error),
                Text(
                  l.trParams('welcomeUser', {'name': user?.fullName ?? l.tr('exporterFallback')}),
                  style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                ),
                Text(
                  l.tr('lanePortalSubtitle'),
                  style: TextStyle(fontSize: 12, color: AppTheme.mutedTextColor(context)),
                ),
                const SizedBox(height: 14),
                GridView.count(
                  crossAxisCount: 2,
                  shrinkWrap: true,
                  physics: const NeverScrollableScrollPhysics(),
                  mainAxisSpacing: 10,
                  crossAxisSpacing: 10,
                  childAspectRatio: 1.65,
                  children: [
                    _KpiCard(
                      label: l.tr('kpiEnquiries'),
                      value: '${_stats?['enquiries'] ?? 0}',
                      onTap: () => widget.onSwitchTab(1),
                    ),
                    _KpiCard(
                      label: l.tr('kpiQuotes'),
                      value: '${_stats?['pending_quotes'] ?? 0}',
                      onTap: () => widget.onSwitchTab(2),
                    ),
                    _KpiCard(
                      label: l.tr('kpiShipments'),
                      value: '${_stats?['active_shipments'] ?? 0}',
                      onTap: () => widget.onSwitchTab(3),
                    ),
                    _KpiCard(
                      label: l.tr('kpiBalance'),
                      value: '${_stats?['outstanding_balance'] ?? '0.00'}',
                      onTap: () => widget.onSwitchTab(4),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                FilledButton.icon(
                  onPressed: () async {
                    final created = await Navigator.push<bool>(
                      context,
                      MaterialPageRoute(builder: (_) => const CreateEnquiryScreen()),
                    );
                    if (created == true) _load();
                  },
                  icon: const Icon(Icons.add),
                  label: Text(l.tr('submitNewEnquiry')),
                  style: FilledButton.styleFrom(
                    padding: const EdgeInsets.symmetric(vertical: 14),
                  ),
                ),
                const SizedBox(height: 18),
                Text(l.tr('notifications'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14)),
                const SizedBox(height: 8),
                if (_notifications.isEmpty)
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Text(
                        l.tr('noNotifications'),
                        style: TextStyle(fontSize: 12, color: AppTheme.mutedTextColor(context)),
                      ),
                    ),
                  ),
                ..._notifications.map((n) {
                  final isRead = n['is_read'] == true;
                  return Card(
                    margin: const EdgeInsets.only(bottom: 8),
                    color: isRead ? null : unreadBg,
                    child: ListTile(
                      dense: true,
                      onTap: isRead ? null : () => _markNotificationRead(n['id'].toString()),
                      title: Row(
                        children: [
                          Expanded(
                            child: Text(
                              n['title']?.toString() ?? '',
                              style: TextStyle(fontWeight: isRead ? FontWeight.w500 : FontWeight.w700),
                            ),
                          ),
                          Text(
                            isRead ? l.tr('readLabel') : l.tr('tapToMarkRead'),
                            style: TextStyle(fontSize: 10, color: AppTheme.mutedTextColor(context)),
                          ),
                        ],
                      ),
                      subtitle: Text(n['body']?.toString() ?? '', style: const TextStyle(fontSize: 12)),
                    ),
                  );
                }),
              ],
            ),
    );
  }
}

class _KpiCard extends StatelessWidget {
  final String label;
  final String value;
  final VoidCallback onTap;
  const _KpiCard({required this.label, required this.value, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return Card(
      child: InkWell(
        borderRadius: BorderRadius.circular(10),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Text(label, style: TextStyle(fontSize: 11, color: AppTheme.mutedTextColor(context))),
              const SizedBox(height: 6),
              Text(value, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800)),
            ],
          ),
        ),
      ),
    );
  }
}
