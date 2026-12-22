import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/api_client.dart';
import '../../core/app_settings_provider.dart';
import '../../core/l10n.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import 'auth_provider.dart';
import 'register_screen.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _formKey = GlobalKey<FormState>();
  final _emailCtrl = TextEditingController();
  final _passCtrl = TextEditingController();
  bool _submitting = false;
  bool _obscurePassword = true;
  bool _appeared = false;
  bool _gearOpen = false;
  String? _error;

  static final _emailRegex = RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$');

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) setState(() => _appeared = true);
    });
  }

  @override
  void dispose() {
    _emailCtrl.dispose();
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
      await context.read<AuthProvider>().login(_emailCtrl.text, _passCtrl.text);
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<void> _openServerSettings() async {
    final l = context.l10n;
    final api = context.read<ApiClient>();
    final ctrl = TextEditingController(text: api.baseUrl);
    final saved = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(l.tr('configureApiEndpoint'), style: const TextStyle(fontSize: 16)),
        content: TextField(
          controller: ctrl,
          decoration: InputDecoration(
            labelText: l.tr('apiBaseUrl'),
            hintText: 'http://10.0.2.2:8000/api/v1',
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: Text(l.tr('cancel'))),
          FilledButton(onPressed: () => Navigator.pop(ctx, ctrl.text), child: Text(l.tr('save'))),
        ],
      ),
    );
    ctrl.dispose();
    if (saved != null && saved.trim().isNotEmpty) {
      await api.setBaseUrl(saved);
    }
  }

  Future<void> _openPasswordReset() async {
    final l = context.l10n;
    final api = context.read<ApiClient>();
    final emailCtrl = TextEditingController(text: _emailCtrl.text);
    final tokenCtrl = TextEditingController();
    final passCtrl = TextEditingController();
    String? dialogMsg;
    String? dialogError;
    bool busy = false;

    await showDialog<void>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: Text(l.tr('resetPasswordTitle'), style: const TextStyle(fontSize: 16)),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (dialogError != null)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Text(dialogError!, style: const TextStyle(fontSize: 12, color: Colors.redAccent)),
                  ),
                if (dialogMsg != null)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Text(dialogMsg!, style: const TextStyle(fontSize: 12, color: Colors.green)),
                  ),
                TextField(
                  controller: emailCtrl,
                  decoration: InputDecoration(labelText: l.tr('step1Email')),
                ),
                const SizedBox(height: 8),
                OutlinedButton(
                  onPressed: busy
                      ? null
                      : () async {
                          setDialogState(() {
                            busy = true;
                            dialogError = null;
                          });
                          try {
                            final resp = await api.dio.post(
                              '/auth/password-reset/request',
                              data: {'email': emailCtrl.text.trim()},
                            );
                            final preview = resp.data['reset_token_preview']?.toString();
                            setDialogState(() {
                              dialogMsg = resp.data['message']?.toString() ?? l.tr('resetTokenIssued');
                              if (preview != null && preview.isNotEmpty) {
                                tokenCtrl.text = preview;
                              }
                            });
                          } catch (e) {
                            setDialogState(() => dialogError = ApiClient.parseError(e).message);
                          } finally {
                            setDialogState(() => busy = false);
                          }
                        },
                  child: Text(l.tr('requestResetToken')),
                ),
                const Divider(height: 20),
                TextField(
                  controller: tokenCtrl,
                  decoration: InputDecoration(labelText: l.tr('step2Token')),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: passCtrl,
                  obscureText: true,
                  decoration: InputDecoration(labelText: l.tr('newPasswordMin10')),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: Text(l.tr('close'))),
            FilledButton(
              onPressed: busy
                  ? null
                  : () async {
                      setDialogState(() {
                        busy = true;
                        dialogError = null;
                      });
                      try {
                        final resp = await api.dio.post(
                          '/auth/password-reset/confirm',
                          data: {
                            'token': tokenCtrl.text.trim(),
                            'new_password': passCtrl.text,
                          },
                        );
                        if (ctx.mounted) Navigator.pop(ctx);
                        if (mounted) {
                          ScaffoldMessenger.of(context).showSnackBar(
                            SnackBar(
                              content: Text(
                                resp.data['message']?.toString() ?? l.tr('passwordResetDone'),
                              ),
                            ),
                          );
                        }
                      } catch (e) {
                        setDialogState(() {
                          dialogError = ApiClient.parseError(e).message;
                          busy = false;
                        });
                      }
                    },
              child: Text(l.tr('confirmReset')),
            ),
          ],
        ),
      ),
    );
    emailCtrl.dispose();
    tokenCtrl.dispose();
    passCtrl.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final settings = context.watch<AppSettingsProvider>();

    return Scaffold(
      appBar: AppBar(
        backgroundColor: Colors.transparent,
        actions: [
          IconButton(
            icon: Icon(
              settings.isDarkEffective(context)
                  ? Icons.light_mode_outlined
                  : Icons.dark_mode_outlined,
            ),
            tooltip: l.tr('toggleTheme'),
            onPressed: () => settings.toggleDayNight(context),
          ),
          PopupMenuButton<String>(
            tooltip: l.tr('language'),
            onOpened: () => setState(() => _gearOpen = true),
            onCanceled: () => setState(() => _gearOpen = false),
            onSelected: (code) {
              setState(() => _gearOpen = false);
              settings.setLocaleCode(code);
            },
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
            icon: AnimatedRotation(
              turns: _gearOpen ? 0.25 : 0.0,
              duration: const Duration(milliseconds: 260),
              curve: Curves.easeOutCubic,
              child: const Icon(Icons.settings_outlined),
            ),
            itemBuilder: (_) => const [
              PopupMenuItem(value: 'en', child: Text('English')),
              PopupMenuItem(value: 'hi', child: Text('हिन्दी')),
              PopupMenuItem(value: 'gu', child: Text('ગુજરાતી')),
            ],
          ),
        ],
      ),
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: AnimatedSlide(
            offset: _appeared ? Offset.zero : const Offset(0, 0.04),
            duration: const Duration(milliseconds: 350),
            curve: Curves.easeOutCubic,
            child: AnimatedOpacity(
              opacity: _appeared ? 1.0 : 0.0,
              duration: const Duration(milliseconds: 350),
              child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 420),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: Form(
                      key: _formKey,
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Row(
                            children: [
                              Container(
                                padding: const EdgeInsets.all(10),
                                decoration: BoxDecoration(
                                  color: AppTheme.brandBadgeColor(context),
                                  borderRadius: BorderRadius.circular(8),
                                ),
                                child: Icon(
                                  Icons.anchor,
                                  color: AppTheme.brandBadgeForeground(context),
                                  size: 22,
                                ),
                              ),
                              const SizedBox(width: 12),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      l.tr('appTitle'),
                                      style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700),
                                    ),
                                    Text(
                                      l.tr('appSubtitle'),
                                      style: TextStyle(fontSize: 12, color: AppTheme.mutedTextColor(context)),
                                    ),
                                  ],
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 20),
                          ErrorBanner(message: _error),
                          TextFormField(
                            controller: _emailCtrl,
                            keyboardType: TextInputType.emailAddress,
                            decoration: InputDecoration(
                              labelText: l.tr('emailAddress'),
                              prefixIcon: const Icon(Icons.email_outlined, size: 18),
                            ),
                            validator: (v) => v == null || !_emailRegex.hasMatch(v.trim()) ? l.tr('validEmailRequired') : null,
                          ),
                          const SizedBox(height: 12),
                          TextFormField(
                            controller: _passCtrl,
                            obscureText: _obscurePassword,
                            decoration: InputDecoration(
                              labelText: l.tr('password'),
                              prefixIcon: const Icon(Icons.lock_outline, size: 18),
                              suffixIcon: IconButton(
                                icon: Icon(_obscurePassword ? Icons.visibility_outlined : Icons.visibility_off_outlined),
                                onPressed: () => setState(() => _obscurePassword = !_obscurePassword),
                              ),
                            ),
                            validator: (v) => v == null || v.length < 8 ? l.tr('min8Chars') : null,
                          ),
                          const SizedBox(height: 18),
                          FilledButton(
                            onPressed: _submitting ? null : _submit,
                            style: FilledButton.styleFrom(
                              padding: const EdgeInsets.symmetric(vertical: 14),
                            ),
                            child: _submitting
                                ? const SizedBox(
                                    height: 18,
                                    width: 18,
                                    child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                                  )
                                : Text(l.tr('signIn')),
                          ),
                          const SizedBox(height: 8),
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              TextButton(
                                onPressed: _openPasswordReset,
                                child: Text(l.tr('forgotPassword'), style: const TextStyle(fontSize: 12)),
                              ),
                              TextButton(
                                onPressed: () {
                                  Navigator.push(
                                    context,
                                    MaterialPageRoute(builder: (_) => const RegisterScreen()),
                                  );
                                },
                                child: const Text('Create Account', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
            ),
          ),
        ),
      ),
    );
  }
}
