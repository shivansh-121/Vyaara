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

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              l.tr('displayAndLanguage'),
              style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
            ),
            const SizedBox(height: 12),
            Text(
              l.tr('themeMode'),
              style: TextStyle(fontSize: 12, color: AppTheme.mutedTextColor(context)),
            ),
            const SizedBox(height: 8),
            SegmentedButton<ThemeMode>(
              showSelectedIcon: false,
              segments: [
                ButtonSegment(
                  value: ThemeMode.light,
                  icon: const Icon(Icons.light_mode_outlined, size: 16),
                  label: Text(l.tr('dayMode')),
                ),
                ButtonSegment(
                  value: ThemeMode.dark,
                  icon: const Icon(Icons.dark_mode_outlined, size: 16),
                  label: Text(l.tr('nightMode')),
                ),
                ButtonSegment(
                  value: ThemeMode.system,
                  icon: const Icon(Icons.brightness_auto_outlined, size: 16),
                  label: Text(l.tr('systemMode')),
                ),
              ],
              selected: {settings.themeMode},
              onSelectionChanged: (selection) => settings.setThemeMode(selection.first),
            ),
            const SizedBox(height: 14),
            Text(
              l.tr('language'),
              style: TextStyle(fontSize: 12, color: AppTheme.mutedTextColor(context)),
            ),
            const SizedBox(height: 8),
            SegmentedButton<String>(
              showSelectedIcon: false,
              segments: const [
                ButtonSegment(value: 'en', label: Text('English')),
                ButtonSegment(value: 'hi', label: Text('हिन्दी')),
                ButtonSegment(value: 'gu', label: Text('ગુજરાતી')),
              ],
              selected: {settings.languageCode},
              onSelectionChanged: (selection) => settings.setLocaleCode(selection.first),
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
