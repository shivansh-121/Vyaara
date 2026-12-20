import 'package:flutter/foundation.dart';

class AppConfig {
  static const String _envUrl = String.fromEnvironment('API_BASE_URL');

  static String get defaultApiBaseUrl {
    if (_envUrl.isNotEmpty) return _envUrl;
    return 'https://vyaara-erp-backend.onrender.com/api/v1';
  }
}
