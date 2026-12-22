import 'package:flutter/material.dart';
import '../../core/api_client.dart';
import '../../core/models.dart';

class AuthProvider extends ChangeNotifier {
  final ApiClient api;
  CustomerUser? _user;
  bool _loading = true;
  String? _registeredDeviceToken;

  AuthProvider(this.api);

  CustomerUser? get user => _user;
  bool get isLoading => _loading;
  bool get isAuthenticated => _user != null;

  Future<void> initialize() async {
    await api.loadSavedBaseUrl();
    final token = await api.getAccessToken();
    if (token != null && token.isNotEmpty) {
      try {
        final resp = await api.dio.get('/auth/me');
        _user = CustomerUser.fromJson(Map<String, dynamic>.from(resp.data));
      } catch (_) {
        await api.clearTokens();
        _user = null;
      }
    }
    _loading = false;
    notifyListeners();
  }

  Future<void> login(String email, String password) async {
    try {
      final resp = await api.dio.post('/auth/login', data: {
        'email': email.trim(),
        'password': password,
      });
      await api.saveTokens(resp.data['access_token'], resp.data['refresh_token']);
      _user = CustomerUser.fromJson(Map<String, dynamic>.from(resp.data['user']));
      notifyListeners();
    } catch (e) {
      throw ApiClient.parseError(e);
    }
  }

  Future<void> registerCustomer({
    required String companyLegalName,
    required String fullName,
    required String email,
    required String password,
    String? phone,
    String? city,
    String? state,
    String? gstin,
    String? iecCode,
  }) async {
    try {
      final resp = await api.dio.post('/auth/register-customer', data: {
        'company_legal_name': companyLegalName,
        'full_name': fullName,
        'email': email.trim(),
        'password': password,
        'phone': phone?.isEmpty == true ? null : phone,
        'city': city?.isEmpty == true ? null : city,
        'state': state?.isEmpty == true ? null : state,
        'country_code': 'IN',
        'gstin': gstin?.isEmpty == true ? null : gstin,
        'iec_code': iecCode?.isEmpty == true ? null : iecCode,
      });
      await api.saveTokens(resp.data['access_token'], resp.data['refresh_token']);
      _user = CustomerUser.fromJson(Map<String, dynamic>.from(resp.data['user']));
      notifyListeners();
    } catch (e) {
      throw ApiClient.parseError(e);
    }
  }

  Future<void> registerPushDeviceToken(String token, {String platform = 'ANDROID'}) async {
    if (_user == null || token.trim().length < 8) return;
    try {
      await api.dio.post('/notifications/devices', data: {
        'platform': platform,
        'token': token.trim(),
      });
      _registeredDeviceToken = token.trim();
    } catch (_) {
      // Non-fatal if server rejects token or FCM not yet active
    }
  }

  void updateLocalFullName(String fullName) {
    final current = _user;
    final clean = fullName.trim();
    if (current == null || clean.isEmpty) return;
    _user = CustomerUser(
      id: current.id,
      email: current.email,
      fullName: clean,
      customerId: current.customerId,
      roles: current.roles,
    );
    notifyListeners();
  }

  Future<void> logout() async {
    try {
      if (_registeredDeviceToken != null) {
        await api.dio.delete('/notifications/devices/$_registeredDeviceToken');
      }
      await api.dio.post('/auth/logout');
    } catch (_) {
      // ignore network error on logout; clear local tokens
    } finally {
      _registeredDeviceToken = null;
      await api.clearTokens();
      _user = null;
      notifyListeners();
    }
  }
}
