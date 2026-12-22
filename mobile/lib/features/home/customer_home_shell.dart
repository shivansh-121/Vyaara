import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/api_client.dart';
import '../../core/app_settings_provider.dart';
import '../../core/l10n.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../auth/auth_provider.dart';
import '../auth/profile_kyc_screen.dart';
import '../enquiries/create_enquiry_screen.dart';
import '../enquiries/enquiries_tab.dart';
import '../finance/invoices_tab.dart';
import '../quotations/instant_estimate_screen.dart';
import '../quotations/quotations_tab.dart';
import '../shipments/shipments_tab.dart';

class CustomerHomeShell extends StatefulWidget {
  const CustomerHomeShell({super.key});

  @override
  State<CustomerHomeShell> createState() => _CustomerHomeShellState();
}

class _CustomerHomeShellState extends State<CustomerHomeShell> {
  int _index = 0;
  late final List<Widget> _tabs = [
    _OverviewTab(onSwitchTab: (i) => setState(() => _index = i)),
    const EnquiriesTab(),
    const QuotationsTab(),
    const ShipmentsTab(),
    const InvoicesTab(),
  ];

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

    return Scaffold(
      appBar: AppBar(
        title: Text(titles[_index], style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
        actions: [
          IconButton(
            icon: Icon(
              context.watch<AppSettingsProvider>().isDarkEffective(context)
                  ? Icons.light_mode_outlined
                  : Icons.dark_mode_outlined,
            ),
            tooltip: l.tr('toggleTheme'),
            onPressed: () => context.read<AppSettingsProvider>().toggleDayNight(context),
          ),
          IconButton(
            icon: const Icon(Icons.account_circle_outlined),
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
      // Keep all tabs mounted in memory so switching tabs is instant (0ms, no re-fetching)
      body: IndexedStack(
        index: _index,
        children: _tabs,
      ),
      bottomNavigationBar: _SlidingBottomNavBar(
        selectedIndex: _index,
        onSelected: (i) => setState(() => _index = i),
        items: [
          (icon: Icons.dashboard_outlined, activeIcon: Icons.dashboard_rounded, label: l.tr('navHome')),
          (icon: Icons.inbox_outlined, activeIcon: Icons.inbox_rounded, label: l.tr('navEnquiries')),
          (icon: Icons.request_quote_outlined, activeIcon: Icons.request_quote_rounded, label: l.tr('navQuotes')),
          (icon: Icons.directions_boat_outlined, activeIcon: Icons.directions_boat_rounded, label: l.tr('navShipments')),
          (icon: Icons.receipt_long_outlined, activeIcon: Icons.receipt_long_rounded, label: l.tr('navInvoices')),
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

  Future<void> _load({bool forceRefresh = false}) async {
    final api = context.read<ApiClient>();
    try {
      final results = await Future.wait([
        api.getCached('/reports/dashboard', forceRefresh: forceRefresh),
        api.getCached('/notifications', forceRefresh: forceRefresh),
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
    // Optimistic UI update: mark read immediately, revert on error
    final idx = _notifications.indexWhere((n) => n['id'].toString() == id);
    if (idx != -1) {
      setState(() => _notifications[idx] = {..._notifications[idx], 'is_read': true});
    }
    try {
      await context.read<ApiClient>().dio.post('/notifications/$id/read');
      context.read<ApiClient>().invalidateCache('/notifications');
    } catch (e) {
      if (!mounted) return;
      if (idx != -1) {
        setState(() => _notifications[idx] = {..._notifications[idx], 'is_read': false});
      }
      setState(() => _error = ApiClient.parseError(e).message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final user = context.watch<AuthProvider>().user;
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final unreadBg = isDark ? const Color(0xFF1E293B) : const Color(0xFFF0F9FF);

    return RefreshIndicator(
      onRefresh: () => _load(forceRefresh: true),
      child: _loading
          ? ListView(
              padding: const EdgeInsets.all(16),
              children: const [
                SkeletonBox(height: 128, radius: 16),
                SizedBox(height: 16),
                Row(
                  children: [
                    Expanded(child: SkeletonBox(height: 108, radius: 12)),
                    SizedBox(width: 10),
                    Expanded(child: SkeletonBox(height: 108, radius: 12)),
                  ],
                ),
                SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(child: SkeletonBox(height: 108, radius: 12)),
                    SizedBox(width: 10),
                    Expanded(child: SkeletonBox(height: 108, radius: 12)),
                  ],
                ),
                SizedBox(height: 16),
                Row(
                  children: [
                    Expanded(child: SkeletonBox(height: 68, radius: 12)),
                    SizedBox(width: 8),
                    Expanded(child: SkeletonBox(height: 68, radius: 12)),
                    SizedBox(width: 8),
                    Expanded(child: SkeletonBox(height: 68, radius: 12)),
                  ],
                ),
                SizedBox(height: 20),
                SkeletonBox(height: 64, radius: 12),
              ],
            )
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                ErrorBanner(message: _error),
                // Warm Espresso-Taupe Hero Card matching the delivery reference palette
                Container(
                  padding: const EdgeInsets.all(20),
                  decoration: BoxDecoration(
                    gradient: LinearGradient(
                      colors: isDark
                          ? const [Color(0xFF3B2F24), Color(0xFF241D17)]
                          : const [Color(0xFF9A7B5C), Color(0xFF6E543C)],
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                    ),
                    borderRadius: BorderRadius.circular(24),
                    boxShadow: [
                      BoxShadow(
                        color: const Color(0xFF6E543C).withValues(alpha: 0.28),
                        blurRadius: 20,
                        offset: const Offset(0, 8),
                      ),
                    ],
                  ),
                  child: Stack(
                    children: [
                      Positioned(
                        right: -8,
                        top: -8,
                        child: Icon(
                          Icons.directions_boat_outlined,
                          size: 88,
                          color: Colors.white.withValues(alpha: 0.12),
                        ),
                      ),
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                            decoration: BoxDecoration(
                              color: Colors.white.withValues(alpha: 0.18),
                              borderRadius: BorderRadius.circular(20),
                            ),
                            child: const Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(Icons.route_rounded, size: 13, color: Color(0xFFFFA57E)),
                                SizedBox(width: 5),
                                Text(
                                  'INDIA → UAE SEA EXPORT',
                                  style: TextStyle(
                                    color: Colors.white,
                                    fontSize: 10,
                                    fontWeight: FontWeight.w700,
                                    letterSpacing: 0.6,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(height: 12),
                          Text(
                            l.trParams('welcomeUser', {'name': user?.fullName ?? l.tr('exporterFallback')}),
                            style: const TextStyle(
                              fontSize: 18,
                              fontWeight: FontWeight.w800,
                              color: Colors.white,
                            ),
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                // 2x2 KPI Cards with icon badges
                GridView.count(
                  crossAxisCount: 2,
                  shrinkWrap: true,
                  physics: const NeverScrollableScrollPhysics(),
                  mainAxisSpacing: 10,
                  crossAxisSpacing: 10,
                  childAspectRatio: 1.22,
                  children: [
                    _KpiCard(
                      label: l.tr('kpiEnquiries'),
                      value: '${_stats?['enquiries'] ?? 0}',
                      icon: Icons.inbox_rounded,
                      accentColor: const Color(0xFF0EA5E9),
                      onTap: () => widget.onSwitchTab(1),
                    ),
                    _KpiCard(
                      label: l.tr('kpiQuotes'),
                      value: '${_stats?['pending_quotes'] ?? 0}',
                      icon: Icons.request_quote_rounded,
                      accentColor: const Color(0xFFF59E0B),
                      onTap: () => widget.onSwitchTab(2),
                    ),
                    _KpiCard(
                      label: l.tr('kpiShipments'),
                      value: '${_stats?['active_shipments'] ?? 0}',
                      icon: Icons.directions_boat_rounded,
                      accentColor: const Color(0xFF10B981),
                      onTap: () => widget.onSwitchTab(3),
                    ),
                    _KpiCard(
                      label: l.tr('kpiBalance'),
                      value: '${_stats?['outstanding_balance'] ?? '0.00'}',
                      icon: Icons.account_balance_wallet_rounded,
                      accentColor: const Color(0xFF6366F1),
                      onTap: () => widget.onSwitchTab(4),
                    ),
                  ],
                ),
                const SizedBox(height: 16),
                // Quick Actions Row
                Row(
                  children: [
                    Expanded(
                      child: _QuickActionTile(
                        icon: Icons.add_circle_outline_rounded,
                        label: 'New Enquiry',
                        color: const Color(0xFF0EA5E9),
                        onTap: () async {
                          final created = await Navigator.push<bool>(
                            context,
                            MaterialPageRoute(builder: (_) => const CreateEnquiryScreen()),
                          );
                          if (created == true) _load(forceRefresh: true);
                        },
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: _QuickActionTile(
                        icon: Icons.calculate_outlined,
                        label: 'Estimate',
                        color: const Color(0xFF8B5CF6),
                        onTap: () => Navigator.push(
                          context,
                          MaterialPageRoute(builder: (_) => const InstantEstimateScreen()),
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: _QuickActionTile(
                        icon: Icons.track_changes_rounded,
                        label: 'Track Cargo',
                        color: const Color(0xFF10B981),
                        onTap: () => widget.onSwitchTab(3),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 20),
                Row(
                  children: [
                    const Icon(Icons.notifications_outlined, size: 18),
                    const SizedBox(width: 6),
                    Text(l.tr('notifications'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14)),
                    const Spacer(),
                    if (_notifications.isNotEmpty)
                      Text(
                        '${_notifications.where((n) => n['is_read'] != true).length} unread',
                        style: TextStyle(fontSize: 11, color: AppTheme.mutedTextColor(context)),
                      ),
                  ],
                ),
                const SizedBox(height: 8),
                if (_notifications.isEmpty)
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.symmetric(vertical: 20, horizontal: 16),
                      child: Row(
                        children: [
                          Icon(Icons.check_circle_outline, size: 20, color: AppTheme.mutedTextColor(context)),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text(
                              'You\'re all caught up! No new notifications.',
                              style: TextStyle(fontSize: 12, color: AppTheme.mutedTextColor(context)),
                            ),
                          ),
                        ],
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
                      leading: Icon(
                        isRead ? Icons.notifications_none : Icons.notifications_active,
                        size: 18,
                        color: isRead ? AppTheme.mutedTextColor(context) : const Color(0xFF0EA5E9),
                      ),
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
  final IconData icon;
  final Color accentColor;
  final VoidCallback onTap;
  const _KpiCard({
    required this.label,
    required this.value,
    required this.icon,
    required this.accentColor,
    required this.onTap,
  });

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
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Container(
                padding: const EdgeInsets.all(6),
                decoration: BoxDecoration(
                  color: accentColor.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Icon(icon, size: 17, color: accentColor),
              ),
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(value, style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w800)),
                  const SizedBox(height: 1),
                  Text(
                    label,
                    style: TextStyle(fontSize: 11, color: AppTheme.mutedTextColor(context)),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _QuickActionTile extends StatelessWidget {
  final IconData icon;
  final String label;
  final Color color;
  final VoidCallback onTap;
  const _QuickActionTile({
    required this.icon,
    required this.label,
    required this.color,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      child: InkWell(
        borderRadius: BorderRadius.circular(10),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 6),
          child: Column(
            children: [
              Icon(icon, size: 22, color: color),
              const SizedBox(height: 5),
              Text(
                label,
                style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600),
                textAlign: TextAlign.center,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _SlidingBottomNavBar extends StatelessWidget {
  final int selectedIndex;
  final ValueChanged<int> onSelected;
  final List<({IconData icon, IconData activeIcon, String label})> items;

  const _SlidingBottomNavBar({
    required this.selectedIndex,
    required this.onSelected,
    required this.items,
  });

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final bg = isDark ? AppTheme.nightSurface : Colors.white;
    final pillColor = isDark ? AppTheme.accentOrange.withValues(alpha: 0.22) : const Color(0xFFF3E9DF);
    final activeColor = isDark ? AppTheme.accentOrange : AppTheme.slate900;
    final inactiveColor = AppTheme.mutedTextColor(context);

    return Container(
      decoration: BoxDecoration(
        color: bg,
        boxShadow: [
          BoxShadow(
            color: (isDark ? Colors.black : const Color(0xFF6E543C)).withValues(alpha: isDark ? 0.35 : 0.10),
            blurRadius: 14,
            offset: const Offset(0, -3),
          ),
        ],
      ),
      child: SafeArea(
        top: false,
        child: SizedBox(
          height: 68,
          child: LayoutBuilder(
            builder: (context, constraints) {
              final itemWidth = constraints.maxWidth / items.length;
              const pillWidth = 58.0;
              const pillHeight = 32.0;
              final pillLeft = (itemWidth * selectedIndex) + (itemWidth - pillWidth) / 2;

              return Stack(
                children: [
                  AnimatedPositioned(
                    duration: const Duration(milliseconds: 280),
                    curve: Curves.easeOutCubic,
                    left: pillLeft,
                    top: 8,
                    child: Container(
                      width: pillWidth,
                      height: pillHeight,
                      decoration: BoxDecoration(
                        color: pillColor,
                        borderRadius: BorderRadius.circular(18),
                      ),
                    ),
                  ),
                  Row(
                    children: List.generate(items.length, (i) {
                      final item = items[i];
                      final active = i == selectedIndex;
                      return Expanded(
                        child: GestureDetector(
                          behavior: HitTestBehavior.opaque,
                          onTap: () => onSelected(i),
                          child: Column(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              const SizedBox(height: 2),
                              SizedBox(
                                height: pillHeight,
                                child: Center(
                                  child: Icon(
                                    active ? item.activeIcon : item.icon,
                                    size: 22,
                                    color: active ? activeColor : inactiveColor,
                                  ),
                                ),
                              ),
                              const SizedBox(height: 3),
                              Text(
                                item.label,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(
                                  fontSize: 11,
                                  fontWeight: active ? FontWeight.w700 : FontWeight.w500,
                                  color: active ? activeColor : inactiveColor,
                                ),
                              ),
                            ],
                          ),
                        ),
                      );
                    }),
                  ),
                ],
              );
            },
          ),
        ),
      ),
    );
  }
}
