import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/api_client.dart';
import '../../core/l10n.dart';
import '../../core/widgets.dart';
import 'auth_provider.dart';

class RegisterScreen extends StatefulWidget {
  const RegisterScreen({super.key});

  @override
  State<RegisterScreen> createState() => _RegisterScreenState();
}

class _RegisterScreenState extends State<RegisterScreen> {
  final _formKey = GlobalKey<FormState>();
  final _companyCtrl = TextEditingController();
  final _nameCtrl = TextEditingController();
  final _emailCtrl = TextEditingController();
  final _phoneCtrl = TextEditingController();
  final _cityCtrl = TextEditingController(text: 'Surat');
  final _stateCtrl = TextEditingController(text: 'Gujarat');
  final _gstinCtrl = TextEditingController();
  final _iecCtrl = TextEditingController();
  final _passCtrl = TextEditingController();
  bool _submitting = false;
  bool _obscurePassword = true;
  String? _error;

  static final _emailRegex = RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$');
  static final _phoneRegex = RegExp(r'^[0-9+\-\s()]{7,18}$');
  static final _gstinRegex = RegExp(r'^[A-Z0-9]{15}$');
  static final _iecRegex = RegExp(r'^[A-Z0-9]{10}$');

  @override
  void dispose() {
    _companyCtrl.dispose();
    _nameCtrl.dispose();
    _emailCtrl.dispose();
    _phoneCtrl.dispose();
    _cityCtrl.dispose();
    _stateCtrl.dispose();
    _gstinCtrl.dispose();
    _iecCtrl.dispose();
    _passCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      await context.read<AuthProvider>().registerCustomer(
            companyLegalName: _companyCtrl.text.trim(),
            fullName: _nameCtrl.text.trim(),
            email: _emailCtrl.text.trim(),
            password: _passCtrl.text,
            phone: _phoneCtrl.text.trim(),
            city: _cityCtrl.text.trim(),
            state: _stateCtrl.text.trim(),
            gstin: _gstinCtrl.text.trim().toUpperCase(),
            iecCode: _iecCtrl.text.trim().toUpperCase(),
          );
      if (mounted) Navigator.pop(context);
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return Scaffold(
      appBar: AppBar(
        title: Text(l.tr('exporterRegistration')),
        actions: const [AppearanceAndLanguageActions()],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Form(
              key: _formKey,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  ErrorBanner(message: _error),
                  TextFormField(
                    controller: _companyCtrl,
                    decoration: InputDecoration(labelText: l.tr('companyLegalName')),
                    validator: (v) => v == null || v.trim().length < 2 ? l.tr('required') : null,
                  ),
                  const SizedBox(height: 10),
                  TextFormField(
                    controller: _nameCtrl,
                    decoration: InputDecoration(labelText: l.tr('authorizedContactName')),
                    validator: (v) => v == null || v.trim().length < 2 ? l.tr('required') : null,
                  ),
                  const SizedBox(height: 10),
                  TextFormField(
                    controller: _emailCtrl,
                    keyboardType: TextInputType.emailAddress,
                    decoration: InputDecoration(labelText: l.tr('businessEmail')),
                    validator: (v) => v == null || !_emailRegex.hasMatch(v.trim()) ? l.tr('validEmailRequired') : null,
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: _phoneCtrl,
                    keyboardType: TextInputType.phone,
                    decoration: InputDecoration(labelText: l.tr('phoneNumber')),
                    validator: (v) {
                      final trimmed = v?.trim() ?? '';
                      if (trimmed.isEmpty) return null;
                      return _phoneRegex.hasMatch(trimmed) ? null : 'Enter a valid phone number';
                    },
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: TextFormField(
                          controller: _cityCtrl,
                          decoration: InputDecoration(labelText: l.tr('city')),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: TextFormField(
                          controller: _stateCtrl,
                          decoration: InputDecoration(labelText: l.tr('state')),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: _gstinCtrl,
                    textCapitalization: TextCapitalization.characters,
                    decoration: InputDecoration(labelText: l.tr('gstinOptional')),
                    validator: (v) {
                      final trimmed = v?.trim().toUpperCase() ?? '';
                      if (trimmed.isEmpty) return null;
                      return _gstinRegex.hasMatch(trimmed) ? null : 'GSTIN must be exactly 15 alphanumeric characters';
                    },
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: _iecCtrl,
                    textCapitalization: TextCapitalization.characters,
                    decoration: InputDecoration(labelText: l.tr('iecOptional')),
                    validator: (v) {
                      final trimmed = v?.trim().toUpperCase() ?? '';
                      if (trimmed.isEmpty) return null;
                      return _iecRegex.hasMatch(trimmed) ? null : 'IEC must be exactly 10 alphanumeric characters';
                    },
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: _passCtrl,
                    obscureText: _obscurePassword,
                    decoration: InputDecoration(
                      labelText: l.tr('passwordMin10Required'),
                      suffixIcon: IconButton(
                        icon: Icon(_obscurePassword ? Icons.visibility_outlined : Icons.visibility_off_outlined),
                        onPressed: () => setState(() => _obscurePassword = !_obscurePassword),
                      ),
                    ),
                    validator: (v) {
                      if (v == null || v.length < 10) return l.tr('min10Chars');
                      if (!RegExp(r'[A-Z]').hasMatch(v) || !RegExp(r'[a-z]').hasMatch(v) || !RegExp(r'[0-9]').hasMatch(v)) {
                        return 'Use upper, lower case letters and a number';
                      }
                      return null;
                    },
                  ),
                  const SizedBox(height: 18),
                  FilledButton(
                    onPressed: _submitting ? null : _submit,
                    style: FilledButton.styleFrom(
                      padding: const EdgeInsets.symmetric(vertical: 14),
                    ),
                    child: Text(_submitting ? l.tr('creatingAccount') : l.tr('createAccount')),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
