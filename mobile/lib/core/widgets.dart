import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'app_settings_provider.dart';
import 'l10n.dart';
import 'theme.dart';

class StatusPill extends StatelessWidget {
  final String value;
  const StatusPill({super.key, required this.value});

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    Color bg = isDark ? const Color(0xFF334155) : const Color(0xFFF1F5F9);
    Color fg = isDark ? const Color(0xFFE2E8F0) : AppTheme.slate700;

    if ({
      'VERIFIED',
      'ACCEPTED',
      'COMPLETE_VERIFIED',
      'ISSUED',
      'PAID',
      'OFFICIALLY_ISSUED',
      'DELIVERED',
      'INCLUDED',
      'CLEARED',
      'CUSTOMS_CLEARED',
      'APPROVED',
    }.contains(value)) {
      bg = isDark ? const Color(0xFF064E3B) : const Color(0xFFECFDF5);
      fg = isDark ? const Color(0xFF6EE7B7) : const Color(0xFF047857);
    } else if ({
      'PENDING',
      'PENDING_VERIFICATION',
      'UNDER_REVIEW',
      'CONTAINS_ESTIMATES',
      'ESTIMATED',
      'PARTIALLY_PAID',
      'SENT',
    }.contains(value)) {
      bg = isDark ? const Color(0xFF78350F) : const Color(0xFFFFFBEB);
      fg = isDark ? const Color(0xFFFCD34D) : const Color(0xFFB45309);
    } else if ({'REJECTED', 'EXPIRED', 'MISSING_COMPONENTS', 'HOLD', 'UNVERIFIED', 'FAILED'}.contains(value)) {
      bg = isDark ? const Color(0xFF881337) : const Color(0xFFFFF1F2);
      fg = isDark ? const Color(0xFFFDA4AF) : const Color(0xFFBE123C);
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(6),
      ),
      child: Text(
        context.l10n.statusLabel(value),
        style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: fg),
      ),
    );
  }
}

class ErrorBanner extends StatelessWidget {
  final String? message;
  const ErrorBanner({super.key, this.message});

  @override
  Widget build(BuildContext context) {
    if (message == null || message!.isEmpty) return const SizedBox.shrink();
    final isDark = Theme.of(context).brightness == Brightness.dark;
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: isDark ? const Color(0xFF4C0519) : const Color(0xFFFFF1F2),
        border: Border.all(color: isDark ? const Color(0xFF9F1239) : const Color(0xFFFECDD3)),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Text(
        message!,
        style: TextStyle(
          fontSize: 12,
          color: isDark ? const Color(0xFFFECDD3) : const Color(0xFF9F1239),
        ),
      ),
    );
  }
}

class AppearanceAndLanguageActions extends StatelessWidget {
  const AppearanceAndLanguageActions({super.key});

  @override
  Widget build(BuildContext context) {
    final settings = context.watch<AppSettingsProvider>();
    final l = context.l10n;
    final isDark = settings.isDarkEffective(context);

    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        IconButton(
          key: const Key('theme_toggle_button'),
          icon: Icon(isDark ? Icons.light_mode_outlined : Icons.dark_mode_outlined),
          tooltip: isDark ? l.tr('switchToDay') : l.tr('switchToNight'),
          onPressed: () => settings.toggleDayNight(context),
        ),
        PopupMenuButton<String>(
          key: const Key('language_menu_button'),
          tooltip: l.tr('selectLanguage'),
          initialValue: settings.languageCode,
          onSelected: (code) => settings.setLocaleCode(code),
          icon: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.translate, size: 19),
              const SizedBox(width: 4),
              Text(
                AppLocalizations.shortLanguageTag(settings.languageCode),
                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
              ),
            ],
          ),
          itemBuilder: (_) => const [
            PopupMenuItem(value: 'en', child: Text('English')),
            PopupMenuItem(value: 'hi', child: Text('हिन्दी (Hindi)')),
            PopupMenuItem(value: 'gu', child: Text('ગુજરાતી (Gujarati)')),
          ],
        ),
      ],
    );
  }
}

class AppearanceSettingsCard extends StatelessWidget {
  const AppearanceSettingsCard({super.key});

  @override
  Widget build(BuildContext context) {
    final settings = context.watch<AppSettingsProvider>();
    final l = context.l10n;
    final isDark = settings.isDarkEffective(context);

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              l.tr('displayAndLanguage'),
              style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15),
            ),
            const SizedBox(height: 14),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      isDark ? 'Night Mode' : 'Day Mode',
                      style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      'Tap to switch sky theme',
                      style: TextStyle(fontSize: 11, color: AppTheme.mutedTextColor(context)),
                    ),
                  ],
                ),
                // Animated cloud day/night flipping toggle switch
                GestureDetector(
                  onTap: () => settings.toggleDayNight(context),
                  child: AnimatedContainer(
                    duration: const Duration(milliseconds: 360),
                    curve: Curves.easeOutCubic,
                    width: 78,
                    height: 38,
                    padding: const EdgeInsets.all(4),
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(24),
                      gradient: LinearGradient(
                        colors: isDark
                            ? const [Color(0xFF1A1625), Color(0xFF312A42)]
                            : const [Color(0xFF60B2F5), Color(0xFFA7DAFF)],
                        begin: Alignment.topLeft,
                        end: Alignment.bottomRight,
                      ),
                      boxShadow: [
                        BoxShadow(
                          color: (isDark ? const Color(0xFF1A1625) : const Color(0xFF60B2F5)).withValues(alpha: 0.35),
                          blurRadius: 10,
                          offset: const Offset(0, 4),
                        ),
                      ],
                    ),
                    child: Stack(
                      alignment: Alignment.center,
                      children: [
                        Positioned(
                          right: isDark ? null : 8,
                          left: isDark ? 8 : null,
                          child: Icon(
                            isDark ? Icons.auto_awesome : Icons.cloud,
                            size: isDark ? 12 : 16,
                            color: Colors.white.withValues(alpha: 0.85),
                          ),
                        ),
                        AnimatedAlign(
                          duration: const Duration(milliseconds: 360),
                          curve: Curves.easeOutBack,
                          alignment: isDark ? Alignment.centerRight : Alignment.centerLeft,
                          child: Container(
                            width: 30,
                            height: 30,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              color: isDark ? const Color(0xFFF3EFE8) : const Color(0xFFFFD166),
                              boxShadow: [
                                BoxShadow(
                                  color: Colors.black.withValues(alpha: 0.18),
                                  blurRadius: 6,
                                  offset: const Offset(0, 2),
                                ),
                              ],
                            ),
                            child: Icon(
                              isDark ? Icons.nightlight_round : Icons.wb_sunny_rounded,
                              size: 16,
                              color: isDark ? const Color(0xFF312A42) : const Color(0xFFE07A2E),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 18),
            Text(
              l.tr('language'),
              style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: AppTheme.mutedTextColor(context)),
            ),
            const SizedBox(height: 8),
            Container(
              padding: const EdgeInsets.all(4),
              decoration: BoxDecoration(
                color: isDark ? const Color(0xFF1A1613) : const Color(0xFFF1EAE2),
                borderRadius: BorderRadius.circular(14),
              ),
              child: Row(
                children: [
                  for (final entry in const [
                    ('en', 'English'),
                    ('hi', 'हिन्दी'),
                    ('gu', 'ગુજરાતી'),
                  ])
                    Expanded(
                      child: GestureDetector(
                        onTap: () => settings.setLocaleCode(entry.$1),
                        child: AnimatedContainer(
                          duration: const Duration(milliseconds: 220),
                          curve: Curves.easeOutCubic,
                          padding: const EdgeInsets.symmetric(vertical: 9),
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(10),
                            color: settings.languageCode == entry.$1
                                ? (isDark ? AppTheme.accentOrange : AppTheme.slate900)
                                : Colors.transparent,
                            boxShadow: settings.languageCode == entry.$1
                                ? [
                                    BoxShadow(
                                      color: Colors.black.withValues(alpha: 0.15),
                                      blurRadius: 6,
                                      offset: const Offset(0, 2),
                                    ),
                                  ]
                                : null,
                          ),
                          child: Text(
                            entry.$2,
                            textAlign: TextAlign.center,
                            style: TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w700,
                              color: settings.languageCode == entry.$1
                                  ? Colors.white
                                  : AppTheme.mutedTextColor(context),
                            ),
                          ),
                        ),
                      ),
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class SearchFilterBar extends StatelessWidget {
  final String searchQuery;
  final ValueChanged<String> onSearchChanged;
  final String selectedStatus;
  final List<String> statusOptions;
  final ValueChanged<String> onStatusChanged;
  final String? hintText;

  const SearchFilterBar({
    super.key,
    required this.searchQuery,
    required this.onSearchChanged,
    required this.selectedStatus,
    required this.statusOptions,
    required this.onStatusChanged,
    this.hintText,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        TextField(
          key: const Key('search_filter_input'),
          onChanged: onSearchChanged,
          decoration: InputDecoration(
            hintText: hintText ?? l.tr('searchHint'),
            prefixIcon: const Icon(Icons.search, size: 20),
            isDense: true,
          ),
        ),
        const SizedBox(height: 8),
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(
            children: [
              Padding(
                padding: const EdgeInsets.only(right: 6),
                child: ChoiceChip(
                  label: Text(l.tr('allStatuses'), style: const TextStyle(fontSize: 11)),
                  selected: selectedStatus == 'ALL',
                  onSelected: (_) => onStatusChanged('ALL'),
                  visualDensity: VisualDensity.compact,
                ),
              ),
              ...statusOptions.map(
                (st) => Padding(
                  padding: const EdgeInsets.only(right: 6),
                  child: ChoiceChip(
                    label: Text(l.statusLabel(st), style: const TextStyle(fontSize: 11)),
                    selected: selectedStatus == st,
                    onSelected: (_) => onStatusChanged(st),
                    visualDensity: VisualDensity.compact,
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 10),
      ],
    );
  }
}

/// Animated shimmer skeleton loader for smooth loading states.
class SkeletonBox extends StatefulWidget {
  final double height;
  final double width;
  final double radius;

  const SkeletonBox({
    super.key,
    this.height = 16,
    this.width = double.infinity,
    this.radius = 10,
  });

  @override
  State<SkeletonBox> createState() => _SkeletonBoxState();
}

class _SkeletonBoxState extends State<SkeletonBox> with SingleTickerProviderStateMixin {
  late final AnimationController _ctrl = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1200),
  )..repeat(reverse: true);

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final base = isDark ? const Color(0xFF1E293B) : const Color(0xFFE2E8F0);
    final highlight = isDark ? const Color(0xFF334155) : const Color(0xFFF1F5F9);

    return AnimatedBuilder(
      animation: _ctrl,
      builder: (_, __) => Container(
        height: widget.height,
        width: widget.width,
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(widget.radius),
          color: Color.lerp(base, highlight, _ctrl.value),
        ),
      ),
    );
  }
}

/// Renders numeric strings using tabular figures so columns align cleanly.
class TabularNumberText extends StatelessWidget {
  final String text;
  final TextStyle? style;

  const TabularNumberText(this.text, {super.key, this.style});

  @override
  Widget build(BuildContext context) {
    return Text(
      text,
      style: (style ?? const TextStyle()).copyWith(
        fontFeatures: const [FontFeature.tabularFigures()],
      ),
    );
  }
}
