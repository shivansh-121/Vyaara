import 'package:dio/dio.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'config.dart';

class ApiException implements Exception {
  final String message;
  final int? statusCode;

  ApiException(this.message, {this.statusCode});

  @override
  String toString() => message;
}

class ApiClient {
  static const _accessKey = 'vyaara_mobile_access';
  static const _refreshKey = 'vyaara_mobile_refresh';
  static const _baseUrlKey = 'vyaara_mobile_api_url';

  late final Dio dio;
  final FlutterSecureStorage _secureStorage = const FlutterSecureStorage(
    aOptions: AndroidOptions(encryptedSharedPreferences: true),
    iOptions: IOSOptions(accessibility: KeychainAccessibility.first_unlock_this_device),
  );
  String _baseUrl = AppConfig.defaultApiBaseUrl;

  ApiClient({String? baseUrl}) {
    if (baseUrl != null && baseUrl.isNotEmpty) {
      _baseUrl = baseUrl;
    }
    dio = Dio(
      BaseOptions(
        baseUrl: _baseUrl,
        connectTimeout: const Duration(seconds: 45),
        receiveTimeout: const Duration(seconds: 45),
      ),
    );
    dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) async {
          options.headers['X-Client-Type'] = 'mobile';
          // Attach an Idempotency-Key on mutating requests to prevent duplicate submissions
          final method = options.method.toUpperCase();
          if ((method == 'POST' || method == 'PUT') && !options.headers.containsKey('Idempotency-Key')) {
            options.headers['Idempotency-Key'] =
                '${DateTime.now().microsecondsSinceEpoch}-${options.path.hashCode.abs()}';
          }
          final token = await _secureStorage.read(key: _accessKey);
          if (token != null && token.isNotEmpty) {
            options.headers['Authorization'] = 'Bearer $token';
          }
          handler.next(options);
        },
        onError: (err, handler) async {
          final status = err.response?.statusCode;
          final isRetry = err.requestOptions.extra['retried'] == true;
          final isAuth = err.requestOptions.path.contains('/auth/login') ||
              err.requestOptions.path.contains('/auth/refresh');
          if (status == 401 && !isRetry && !isAuth) {
            final refreshed = await _tryRefresh();
            if (refreshed) {
              err.requestOptions.extra['retried'] = true;
              final access = await _secureStorage.read(key: _accessKey);
              err.requestOptions.headers['Authorization'] = 'Bearer $access';
              final response = await dio.fetch(err.requestOptions);
              return handler.resolve(response);
            }
          }
          handler.next(err);
        },
      ),
    );
  }

  String get baseUrl => _baseUrl;

  Future<void> loadSavedBaseUrl() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString(_baseUrlKey);
    if (saved != null && saved.isNotEmpty) {
      _baseUrl = saved;
      dio.options.baseUrl = saved;
    }
  }

  Future<void> setBaseUrl(String url) async {
    final clean = url.trim().replaceAll(RegExp(r'/+$'), '');
    _baseUrl = clean;
    dio.options.baseUrl = clean;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_baseUrlKey, clean);
  }

  Future<void> saveTokens(String access, String refresh) async {
    await _secureStorage.write(key: _accessKey, value: access);
    await _secureStorage.write(key: _refreshKey, value: refresh);
  }

  Future<void> clearTokens() async {
    await _secureStorage.delete(key: _accessKey);
    await _secureStorage.delete(key: _refreshKey);
  }

  final Map<String, ({DateTime savedAt, Response<dynamic> response})> _getCache = {};

  /// Cached GET helper for fast tab/screen transitions. Pass `forceRefresh: true`
  /// on pull-to-refresh or after mutations.
  Future<Response<dynamic>> getCached(
    String path, {
    Duration ttl = const Duration(seconds: 45),
    bool forceRefresh = false,
  }) async {
    final now = DateTime.now();
    if (!forceRefresh) {
      final entry = _getCache[path];
      if (entry != null && now.difference(entry.savedAt) < ttl) {
        return entry.response;
      }
    }
    final resp = await dio.get(path);
    // Never cache empty list responses so retries always fetch fresh data
    final data = resp.data;
    if (!(data is List && data.isEmpty)) {
      _getCache[path] = (savedAt: now, response: resp);
    }
    return resp;
  }

  void invalidateCache([String? prefix]) {
    if (prefix == null) {
      _getCache.clear();
    } else {
      _getCache.removeWhere((k, _) => k.startsWith(prefix));
    }
  }

  Future<String?> getAccessToken() async {
    return _secureStorage.read(key: _accessKey);
  }

  Future<bool> _tryRefresh() async {
    try {
      final refresh = await _secureStorage.read(key: _refreshKey);
      if (refresh == null || refresh.isEmpty) return false;
      final resp = await Dio(BaseOptions(baseUrl: _baseUrl)).post(
        '/auth/refresh',
        data: {'refresh_token': refresh},
      );
      await saveTokens(resp.data['access_token'], resp.data['refresh_token']);
      return true;
    } catch (_) {
      await clearTokens();
      return false;
    }
  }

  static ApiException parseError(Object error) {
    if (error is DioException) {
      if (error.type == DioExceptionType.connectionTimeout ||
          error.type == DioExceptionType.sendTimeout ||
          error.type == DioExceptionType.receiveTimeout) {
        return ApiException(
          'Unable to reach the server (connection timed out). Please check your internet connection or server address.',
        );
      }
      if (error.type == DioExceptionType.connectionError) {
        return ApiException(
          'Cannot connect to the server. Please verify the server is running and your API URL is correct.',
        );
      }
      final status = error.response?.statusCode;
      final detail = error.response?.data?['detail'];
      if (detail is String) return ApiException(detail, statusCode: status);
      if (detail is List && detail.isNotEmpty) {
        final messages = detail.map((item) {
          if (item is Map) {
            final msg = item['msg']?.toString() ?? 'Invalid value';
            final loc = item['loc'];
            final field = (loc is List && loc.isNotEmpty) ? loc.last.toString() : '';
            return field.isNotEmpty ? '$field: $msg' : msg;
          }
          return item.toString();
        }).toList();
        return ApiException(messages.join('\n'), statusCode: status);
      }
      if (detail is Map) {
        final msg = detail['message']?.toString() ?? 'Request failed';
        final missing = detail['details']?['missing_components'];
        if (missing is List && missing.isNotEmpty) {
          return ApiException('$msg: ${missing.join(' | ')}', statusCode: status);
        }
        return ApiException(msg, statusCode: status);
      }
      return ApiException('Something went wrong. Please try again.', statusCode: status);
    }
    return ApiException('Something went wrong. Please try again.');
  }
}
