import 'package:flutter/material.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../core/widgets/hunar_logo.dart';
import '../../../../core/widgets/app_toast.dart';
import '../../../../injection/service_locator.dart';
import '../../../../core/network/api_client.dart';
import '../../../assistant/presentation/bloc/assistant_bloc.dart';
import '../../../../core/database/local_database.dart';

class AuthPage extends StatefulWidget {
  const AuthPage({super.key});

  @override
  State<AuthPage> createState() => _AuthPageState();
}

class _AuthPageState extends State<AuthPage> with SingleTickerProviderStateMixin {
  late TabController _tabController;
  final _emailController = TextEditingController();
  final _passwordController = TextEditingController();
  final _nameController = TextEditingController();

  bool _isLoading = false;
  bool _obscurePassword = true;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this);
  }

  @override
  void dispose() {
    _tabController.dispose();
    _emailController.dispose();
    _passwordController.dispose();
    _nameController.dispose();
    super.dispose();
  }

  /// Cached orders, customers and the assistant chat belong to one account. When a different
  /// account signs in, wipe what the previous one left on this device.
  Future<void> _prepareForAccount() async {
    final uid = FirebaseAuth.instance.currentUser?.uid;
    if (uid == null) return;
    final prefs = await SharedPreferences.getInstance();
    final lastUid = prefs.getString('hunar_last_uid');
    if (lastUid != null && lastUid != uid) {
      await LocalDatabase.instance.clearAllData();
    }
    await prefs.setString('hunar_last_uid', uid);
    getIt<AssistantBloc>().add(ResetAssistantSession());
  }

  Future<void> _handleAuth(bool isSignUp) async {
    final email = _emailController.text.trim();
    final password = _passwordController.text.trim();
    final name = _nameController.text.trim();

    if (isSignUp && name.isEmpty) {
      AppToast.showError(context, 'Please enter your name');
      return;
    }
    if (email.isEmpty || !email.contains('@')) {
      AppToast.showError(context, 'Please enter a valid email address');
      return;
    }
    if (password.length < 6) {
      AppToast.showError(context, 'Password must be at least 6 characters');
      return;
    }

    setState(() => _isLoading = true);

    try {
      if (isSignUp) {
        final userCred = await FirebaseAuth.instance.createUserWithEmailAndPassword(
          email: email,
          password: password,
        );
        await _prepareForAccount();
        if (name.isNotEmpty) {
          await userCred.user?.updateDisplayName(name);
          try {
            final client = getIt<ApiClient>();
            await client.put(
              '/business/profile',
              data: {'owner_name': name},
            );
          } catch (_) {}
        }

        if (mounted) {
          AppToast.showSuccess(
            context,
            'Account created! Let\'s set up your business.',
            title: 'Welcome to Hunar AI',
          );
          // New signups must complete business setup
          context.go('/business-setup');
        }
      } else {
        await FirebaseAuth.instance.signInWithEmailAndPassword(
          email: email,
          password: password,
        );
        await _prepareForAccount();

        final prefs = await SharedPreferences.getInstance();
        await prefs.setBool('hunar_setup_completed', true);

        if (mounted) {
          AppToast.showSuccess(
            context,
            'Welcome back to Hunar AI!',
            title: 'Signed In',
          );
          context.go('/dashboard');
        }
      }
    } on FirebaseAuthException catch (e) {
      String message = e.message ?? 'Authentication failed';
      if (e.code == 'user-not-found') {
        message = 'No account found with this email. Please create an account.';
      } else if (e.code == 'wrong-password' || e.code == 'invalid-credential') {
        message = 'Incorrect password or email. Please try again.';
      } else if (e.code == 'email-already-in-use') {
        message = 'An account already exists with this email. Please sign in.';
      } else if (e.code == 'weak-password') {
        message = 'Password is too weak. Please use at least 6 characters.';
      }
      if (mounted) {
        AppToast.showError(context, message);
      }
    } catch (e) {
      if (mounted) {
        AppToast.showError(context, e);
      }
    } finally {
      if (mounted) {
        setState(() => _isLoading = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.backgroundCream,
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 20),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                const HunarLogo(size: 56),
                const SizedBox(height: 12),
                const Text(
                  'Hunar AI',
                  style: TextStyle(
                    fontSize: 24,
                    fontWeight: FontWeight.bold,
                    color: AppColors.textPrimary,
                  ),
                ),
                const SizedBox(height: 4),
                const Text(
                  'Your talent. Our intelligence.',
                  style: TextStyle(
                    fontSize: 14,
                    color: AppColors.textSecondary,
                  ),
                ),
                const SizedBox(height: 28),

                // Card container
                Container(
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(22),
                    border: Border.all(color: AppColors.border),
                    boxShadow: [
                      BoxShadow(
                        color: Colors.black.withValues(alpha: 0.04),
                        blurRadius: 16,
                        offset: const Offset(0, 4),
                      ),
                    ],
                  ),
                  child: Column(
                    children: [
                      TabBar(
                        controller: _tabController,
                        indicatorColor: AppColors.primaryPlum,
                        labelColor: AppColors.primaryPlum,
                        unselectedLabelColor: AppColors.textSecondary,
                        labelStyle: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
                        indicatorWeight: 3,
                        tabs: const [
                          Tab(child: FittedBox(fit: BoxFit.scaleDown, child: Text('Sign In'))),
                          Tab(child: FittedBox(fit: BoxFit.scaleDown, child: Text('Create Account'))),
                        ],
                      ),
                      Padding(
                        padding: const EdgeInsets.all(22),
                        child: AnimatedBuilder(
                          animation: _tabController,
                          builder: (context, child) {
                            final isSignUp = _tabController.index == 1;
                            return Column(
                              crossAxisAlignment: CrossAxisAlignment.stretch,
                              children: [
                                if (isSignUp) ...[
                                  TextField(
                                    controller: _nameController,
                                    textCapitalization: TextCapitalization.words,
                                    decoration: const InputDecoration(
                                      labelText: 'Your Full Name',
                                      prefixIcon: Icon(Icons.person_outline),
                                      hintText: 'e.g. Asma Shabbir',
                                    ),
                                  ),
                                  const SizedBox(height: 16),
                                ],
                                TextField(
                                  controller: _emailController,
                                  keyboardType: TextInputType.emailAddress,
                                  autocorrect: false,
                                  decoration: const InputDecoration(
                                    labelText: 'Email Address',
                                    prefixIcon: Icon(Icons.email_outlined),
                                    hintText: 'e.g. asma@gmail.com',
                                  ),
                                ),
                                const SizedBox(height: 16),
                                TextField(
                                  controller: _passwordController,
                                  obscureText: _obscurePassword,
                                  decoration: InputDecoration(
                                    labelText: 'Password',
                                    prefixIcon: const Icon(Icons.lock_outline),
                                    suffixIcon: IconButton(
                                      icon: Icon(
                                        _obscurePassword ? Icons.visibility_off : Icons.visibility,
                                        color: AppColors.textMuted,
                                      ),
                                      onPressed: () {
                                        setState(() => _obscurePassword = !_obscurePassword);
                                      },
                                    ),
                                  ),
                                ),
                                const SizedBox(height: 24),
                                ElevatedButton(
                                  onPressed: _isLoading ? null : () => _handleAuth(isSignUp),
                                  child: _isLoading
                                      ? const SizedBox(
                                          height: 20,
                                          width: 20,
                                          child: CircularProgressIndicator(
                                            color: Colors.white,
                                            strokeWidth: 2,
                                          ),
                                        )
                                      : Text(isSignUp ? 'Create Business Account' : 'Sign In to Hunar AI'),
                                ),
                              ],
                            );
                          },
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 20),
                Text(
                  'Every entrepreneur gets their own secure cloud workspace.',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontSize: 12,
                    color: AppColors.textMuted.withValues(alpha: 0.8),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
