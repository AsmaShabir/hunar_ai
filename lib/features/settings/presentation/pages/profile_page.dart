import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../core/widgets/hunar_logo.dart';
import '../../../../core/widgets/app_toast.dart';
import '../../../../injection/service_locator.dart';
import '../../../../core/network/api_client.dart';

class ProfilePage extends StatefulWidget {
  const ProfilePage({super.key});

  @override
  State<ProfilePage> createState() => _ProfilePageState();
}

class _ProfilePageState extends State<ProfilePage> {
  bool _isLoading = true;
  String _ownerName = 'Business Owner';
  String _businessName = 'My Business';
  String _city = 'Pakistan';
  String _businessType = 'Home Business';
  int _dailyCapacity = 5;
  double _defaultMargin = 40.0;

  @override
  void initState() {
    super.initState();
    _fetchProfile();
  }

  Future<void> _fetchProfile() async {
    try {
      final client = getIt<ApiClient>();
      final res = await client.get('/business/profile');
      if (res.data != null && mounted) {
        setState(() {
          _ownerName = res.data['owner_name'] ?? 'Business Owner';
          _businessName = res.data['business_name'] ?? 'My Business';
          _city = res.data['city'] ?? 'Pakistan';
          _businessType = res.data['business_type'] ?? 'Home Business';
          _dailyCapacity = res.data['daily_capacity'] ?? 5;
          _defaultMargin = (res.data['default_margin'] as num?)?.toDouble() ?? 40.0;
          _isLoading = false;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() => _isLoading = false);
      }
    }
  }

  Future<void> _clearWorkspace(BuildContext context) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Clear All Workspace Data?'),
        content: const Text(
          'This will clear all orders, payments, and revenue back to 0 so you can start with a 100% fresh, empty workspace.',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          ElevatedButton(
            onPressed: () => Navigator.pop(ctx, true),
            style: ElevatedButton.styleFrom(backgroundColor: AppColors.errorRed),
            child: const Text('Clear Everything'),
          ),
        ],
      ),
    );

    if (confirmed == true && context.mounted) {
      try {
        final client = getIt<ApiClient>();
        await client.post('/business/clear');
        if (context.mounted) {
          AppToast.showSuccess(
            context,
            'Workspace cleared! Ready for your own live business orders.',
            title: 'Fresh Workspace',
          );
          _fetchProfile();
          context.go('/dashboard');
        }
      } catch (e) {
        if (context.mounted) {
          AppToast.showError(context, e);
        }
      }
    }
  }

  void _showEditProfileDialog(BuildContext context) {
    final ownerCtrl = TextEditingController(text: _ownerName);
    final businessCtrl = TextEditingController(text: _businessName);
    final cityCtrl = TextEditingController(text: _city);
    final typeCtrl = TextEditingController(text: _businessType);
    bool isSaving = false;

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (ctx) {
        return StatefulBuilder(
          builder: (ctx, setModalState) {
            return Padding(
              padding: EdgeInsets.only(
                left: 24,
                right: 24,
                top: 24,
                bottom: MediaQuery.of(ctx).viewInsets.bottom + 24,
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Edit Business Profile',
                    style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 16),
                  TextField(
                    controller: ownerCtrl,
                    decoration: const InputDecoration(
                      labelText: 'Owner Name',
                      hintText: 'e.g. Sara Ahmed',
                    ),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: businessCtrl,
                    decoration: const InputDecoration(
                      labelText: 'Business Name',
                      hintText: 'e.g. Sara Bakes or Ali Tailors',
                    ),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: cityCtrl,
                    decoration: const InputDecoration(
                      labelText: 'City / Region',
                      hintText: 'e.g. Lahore, Karachi, Islamabad',
                    ),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: typeCtrl,
                    decoration: const InputDecoration(
                      labelText: 'Business Category',
                      hintText: 'e.g. Bakery, Clothing, Handmade Crafts',
                    ),
                  ),
                  const SizedBox(height: 20),
                  ElevatedButton(
                    onPressed: isSaving
                        ? null
                        : () async {
                            setModalState(() => isSaving = true);
                            try {
                              final client = getIt<ApiClient>();
                              await client.put(
                                '/business/profile',
                                data: {
                                  'owner_name': ownerCtrl.text.trim(),
                                  'business_name': businessCtrl.text.trim(),
                                  'city': cityCtrl.text.trim(),
                                  'business_type': typeCtrl.text.trim(),
                                },
                              );
                              if (context.mounted) {
                                Navigator.pop(ctx);
                                AppToast.showSuccess(
                                  context,
                                  'Business profile updated in database!',
                                  title: 'Profile Updated',
                                );
                                _fetchProfile();
                              }
                            } catch (e) {
                              setModalState(() => isSaving = false);
                              if (context.mounted) {
                                AppToast.showError(context, e);
                              }
                            }
                          },
                    child: isSaving
                        ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2))
                        : const Text('Save Profile to SQLite'),
                  ),
                ],
              ),
            );
          },
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.backgroundCream,
      appBar: AppBar(
        title: const Text('Business Profile & Settings', style: TextStyle(fontWeight: FontWeight.bold)),
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator(color: AppColors.primaryPlum))
          : SingleChildScrollView(
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
              child: Column(
                children: [
                  // Business Profile Header Card
                  Container(
                    padding: const EdgeInsets.all(22),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(22),
                      border: Border.all(color: AppColors.border),
                    ),
                    child: Column(
                      children: [
                        const HunarLogo(size: 48),
                        const SizedBox(height: 14),
                        Text(
                          _businessName,
                          style: const TextStyle(fontSize: 20, fontWeight: FontWeight.bold, color: AppColors.textPrimary),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          '$_ownerName • $_businessType ($_city)',
                          style: const TextStyle(fontSize: 13, color: AppColors.textSecondary),
                        ),
                        const SizedBox(height: 14),
                        Text(
                          'Daily Capacity: $_dailyCapacity orders/day  •  Target Margin: ${_defaultMargin.toInt()}%',
                          style: const TextStyle(fontSize: 12, color: AppColors.secondaryOrchid, fontWeight: FontWeight.w600),
                        ),
                        const SizedBox(height: 16),
                        OutlinedButton.icon(
                          onPressed: () => _showEditProfileDialog(context),
                          icon: const Icon(Icons.edit_outlined, size: 16),
                          label: const Text('Edit Profile Details'),
                          style: OutlinedButton.styleFrom(
                            minimumSize: const Size.fromHeight(42),
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 20),

                  // Settings & Preferences
                  Container(
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(20),
                      border: Border.all(color: AppColors.border),
                    ),
                    child: Column(
                      children: [
                        ListTile(
                          leading: const Icon(Icons.language, color: AppColors.primaryPlum),
                          title: const Text('Language (English / Urdu / Roman Urdu)'),
                          subtitle: const Text('AI assistant naturally supports Roman Urdu'),
                          trailing: const Text('En / اردو', style: TextStyle(fontWeight: FontWeight.bold, color: AppColors.primaryPlum)),
                          onTap: () {
                            AppToast.showInfo(context, 'Bilingual English & Urdu active.');
                          },
                        ),
                        const Divider(height: 1),
                        ListTile(
                          leading: const Icon(Icons.access_time_rounded, color: AppColors.secondaryOrchid),
                          title: const Text('Kitchen / Shop Working Hours'),
                          subtitle: const Text('09:00 AM – 06:00 PM (Mon – Sun)'),
                          trailing: const Icon(Icons.arrow_forward_ios_rounded, size: 14, color: AppColors.textMuted),
                          onTap: () {},
                        ),
                        const Divider(height: 1),
                        ListTile(
                          leading: const Icon(Icons.currency_exchange, color: AppColors.successEmerald),
                          title: const Text('Default Currency & Pricing'),
                          subtitle: const Text('PKR (Rs.) • Round to nearest Rs. 50'),
                          trailing: const Icon(Icons.arrow_forward_ios_rounded, size: 14, color: AppColors.textMuted),
                          onTap: () => context.push('/pricing-calculator'),
                        ),
                        const Divider(height: 1),
                        ListTile(
                          leading: const Icon(Icons.cleaning_services_outlined, color: AppColors.errorRed),
                          title: const Text('Clear Workspace Data'),
                          subtitle: const Text('Reset revenue, orders, and stats back to Rs. 0'),
                          trailing: const Icon(Icons.arrow_forward_ios_rounded, size: 14, color: AppColors.textMuted),
                          onTap: () => _clearWorkspace(context),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 24),

                  // About Hunar
                  Container(
                    padding: const EdgeInsets.all(18),
                    decoration: BoxDecoration(
                      color: AppColors.lightLavender.withValues(alpha: 0.5),
                      borderRadius: BorderRadius.circular(18),
                    ),
                    child: const Column(
                      children: [
                        Text('Hunar AI v1.0.0', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: AppColors.primaryPlum)),
                        SizedBox(height: 4),
                        Text('GDG Live Pakistan — Agents of Change Buildathon 2026', style: TextStyle(fontSize: 12, color: AppColors.textSecondary)),
                        SizedBox(height: 2),
                        Text('Empowering Pakistani home entrepreneurs through agentic AI.', style: TextStyle(fontSize: 11.5, color: AppColors.textSecondary)),
                      ],
                    ),
                  ),
                ],
              ),
            ),
    );
  }
}
