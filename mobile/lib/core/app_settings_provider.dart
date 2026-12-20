import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

class AppSettingsProvider extends ChangeNotifier {
  static const String _themeKey = 'vyaara_theme_mode';
  static const String _localeKey = 'vyaara_locale_code';
  static const Set<String> supportedLanguageCodes = {'en', 'hi', 'gu'};

  ThemeMode _themeMode = ThemeMode.light;
  Locale _locale = const Locale('en');
  bool _initialized = false;

  ThemeMode get themeMode => _themeMode;
  Locale get locale => _locale;
  String get languageCode => _locale.languageCode;
  bool get isInitialized => _initialized;

  bool isDarkEffective(BuildContext context) {
    if (_themeMode == ThemeMode.dark) return true;
    if (_themeMode == ThemeMode.light) return false;
    return MediaQuery.platformBrightnessOf(context) == Brightness.dark;
  }

  Future<void> initialize() async {
    final prefs = await SharedPreferences.getInstance();
    final savedTheme = prefs.getString(_themeKey);
    if (savedTheme == 'dark') {
      _themeMode = ThemeMode.dark;
    } else if (savedTheme == 'system') {
      _themeMode = ThemeMode.system;
    } else {
      _themeMode = ThemeMode.light;
    }

    final savedLocale = prefs.getString(_localeKey);
    if (savedLocale != null && supportedLanguageCodes.contains(savedLocale)) {
      _locale = Locale(savedLocale);
    }
    _initialized = true;
    notifyListeners();
  }

  Future<void> setThemeMode(ThemeMode mode) async {
    if (_themeMode == mode) return;
    _themeMode = mode;
    notifyListeners();
    final prefs = await SharedPreferences.getInstance();
    final serialized = switch (mode) {
      ThemeMode.dark => 'dark',
      ThemeMode.system => 'system',
      ThemeMode.light => 'light',
    };
    await prefs.setString(_themeKey, serialized);
  }

  Future<void> toggleDayNight(BuildContext context) async {
    final next = isDarkEffective(context) ? ThemeMode.light : ThemeMode.dark;
    await setThemeMode(next);
  }

  Future<void> setLocaleCode(String code) async {
    final normalized = supportedLanguageCodes.contains(code) ? code : 'en';
    if (_locale.languageCode == normalized) return;
    _locale = Locale(normalized);
    notifyListeners();
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_localeKey, normalized);
  }
}
