import 'package:flutter/material.dart';

class AppTheme {
  // Warm editorial palette (sand, espresso taupe, charcoal, vermilion accent)
  static const Color slate900 = Color(0xFF242426); // Deep charcoal
  static const Color slate700 = Color(0xFF4A423B);
  static const Color slate500 = Color(0xFF7A6E63);
  static const Color slate200 = Color(0xFFE5DDD4);
  static const Color slate50 = Color(0xFFF4EFEA); // Warm sand background
  static const Color accentOrange = Color(0xFFF25C2A); // Vibrant logistics orange
  static const Color warmTaupe = Color(0xFF8C6D4F); // Translucent bronze/taupe surface

  // Dark / Night warm espresso palette
  static const Color nightBg = Color(0xFF141210);
  static const Color nightSurface = Color(0xFF1E1A17);
  static const Color nightCard = Color(0xFF26211D);
  static const Color nightBorder = Color(0xFF3A322C);
  static const Color nightMutedText = Color(0xFFA89C91);
  static const Color nightAccent = Color(0xFFF25C2A);
  static const Color nightText = Color(0xFFF7F3EE);

  static Color mutedTextColor(BuildContext context) =>
      Theme.of(context).brightness == Brightness.dark ? nightMutedText : slate500;

  static Color secondaryTextColor(BuildContext context) =>
      Theme.of(context).brightness == Brightness.dark ? const Color(0xFFCBD5E1) : slate700;

  static Color brandBadgeColor(BuildContext context) =>
      Theme.of(context).brightness == Brightness.dark ? nightAccent : slate900;

  static Color brandBadgeForeground(BuildContext context) =>
      Theme.of(context).brightness == Brightness.dark ? Colors.white : Colors.white;

  static ThemeData get light => ThemeData(
        useMaterial3: true,
        brightness: Brightness.light,
        colorScheme: ColorScheme.fromSeed(
          seedColor: slate900,
          brightness: Brightness.light,
          primary: slate900,
          onPrimary: Colors.white,
          surface: Colors.white,
          onSurface: slate900,
        ),
        scaffoldBackgroundColor: slate50,
        pageTransitionsTheme: const PageTransitionsTheme(
          builders: {
            TargetPlatform.android: CupertinoPageTransitionsBuilder(),
            TargetPlatform.iOS: CupertinoPageTransitionsBuilder(),
          },
        ),
        appBarTheme: const AppBarTheme(
          backgroundColor: Colors.white,
          foregroundColor: slate900,
          elevation: 0,
          scrolledUnderElevation: 0.5,
          centerTitle: false,
        ),
        cardTheme: CardThemeData(
          color: Colors.white,
          elevation: 6,
          shadowColor: const Color(0xFF6E543C).withValues(alpha: 0.14),
          surfaceTintColor: Colors.transparent,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(18),
            side: BorderSide(color: slate200.withValues(alpha: 0.85)),
          ),
        ),
        navigationBarTheme: const NavigationBarThemeData(
          backgroundColor: Colors.white,
          elevation: 10,
          shadowColor: Color(0x266E543C),
          indicatorColor: Color(0xFFF3E9DF),
        ),
        filledButtonTheme: FilledButtonThemeData(
          style: FilledButton.styleFrom(
            backgroundColor: slate900,
            foregroundColor: Colors.white,
            elevation: 4,
            shadowColor: const Color(0xFF242426).withValues(alpha: 0.30),
            textStyle: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
          ),
        ),
        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: Colors.white,
          isDense: true,
          contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(8),
            borderSide: const BorderSide(color: slate200),
          ),
          enabledBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(8),
            borderSide: const BorderSide(color: slate200),
          ),
          focusedBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(8),
            borderSide: const BorderSide(color: slate900, width: 1.5),
          ),
        ),
      );

  static ThemeData get dark => ThemeData(
        useMaterial3: true,
        brightness: Brightness.dark,
        colorScheme: ColorScheme.fromSeed(
          seedColor: nightAccent,
          brightness: Brightness.dark,
          primary: nightAccent,
          onPrimary: nightBg,
          surface: nightSurface,
          onSurface: nightText,
          surfaceContainerHighest: nightCard,
          outline: nightBorder,
        ),
        scaffoldBackgroundColor: nightBg,
        pageTransitionsTheme: const PageTransitionsTheme(
          builders: {
            TargetPlatform.android: CupertinoPageTransitionsBuilder(),
            TargetPlatform.iOS: CupertinoPageTransitionsBuilder(),
          },
        ),
        appBarTheme: const AppBarTheme(
          backgroundColor: nightSurface,
          foregroundColor: nightText,
          elevation: 0,
          scrolledUnderElevation: 0.5,
          centerTitle: false,
        ),
        cardTheme: CardThemeData(
          color: nightCard,
          elevation: 8,
          shadowColor: Colors.black.withValues(alpha: 0.45),
          surfaceTintColor: Colors.transparent,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(18),
            side: const BorderSide(color: nightBorder),
          ),
        ),
        dialogTheme: const DialogThemeData(
          backgroundColor: nightCard,
          surfaceTintColor: Colors.transparent,
        ),
        navigationBarTheme: const NavigationBarThemeData(
          backgroundColor: nightSurface,
          elevation: 10,
          indicatorColor: nightBorder,
        ),
        filledButtonTheme: FilledButtonThemeData(
          style: FilledButton.styleFrom(
            backgroundColor: nightAccent,
            foregroundColor: Colors.white,
            elevation: 6,
            shadowColor: const Color(0xFFF25C2A).withValues(alpha: 0.35),
            textStyle: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
          ),
        ),
        outlinedButtonTheme: OutlinedButtonThemeData(
          style: OutlinedButton.styleFrom(
            foregroundColor: nightText,
            side: const BorderSide(color: nightBorder),
          ),
        ),
        dividerColor: nightBorder,
        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: const Color(0xFF0D1422),
          isDense: true,
          contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
          labelStyle: const TextStyle(color: nightMutedText, fontSize: 13),
          floatingLabelStyle: const TextStyle(color: nightAccent, fontSize: 13, fontWeight: FontWeight.w600),
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(10),
            borderSide: const BorderSide(color: nightBorder),
          ),
          enabledBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(10),
            borderSide: const BorderSide(color: nightBorder),
          ),
          focusedBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(10),
            borderSide: const BorderSide(color: nightAccent, width: 1.5),
          ),
          errorBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(10),
            borderSide: const BorderSide(color: Color(0xFFEF4444)),
          ),
        ),
      );
}
