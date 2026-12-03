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
  String _workingHours = '09:00 - 18:00';
  String _workingDays = 'Mon,Tue,Wed,Thu,Fri,Sat,Sun';

  static const List<String> _allDays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

  String get _workingHoursDisplay {
    // Convert "09:00 - 18:00" to "09:00 AM – 06:00 PM"
    try {
      final parts = _workingHours.split(' - ');
      if (parts.length == 2) {
        return '${_formatTime(parts[0].trim())} – ${_formatTime(parts[1].trim())}';
      }
    } catch (_) {}
    return _workingHours;
  }

  String _formatTime(String t) {
    final parts = t.split(':');
    if (parts.length < 2) return t;
    int hour = int.tryParse(parts[0]) ?? 0;
    final minute = parts[1];
    final period = hour >= 12 ? 'PM' : 'AM';
    if (hour == 0) {
      hour = 12;
    } else if (hour > 12) {
      hour -= 12;
    }
    return '${hour.toString().padLeft(2, '0')}:$minute $period';
  }

  String get _workingDaysDisplay {
    final days = _workingDays.split(',').map((d) => d.trim()).toList();
    if (days.length == 7) return 'Mon – Sun';
    if (days.length == 5 && !days.contains('Sat') && !days.contains('Sun')) return 'Mon – Fri';
    return days.join(', ');
  }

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
          _workingHours = res.data['working_hours'] ?? '09:00 - 18:00';
          _workingDays = res.data['working_days'] ?? 'Mon,Tue,Wed,Thu,Fri,Sat,Sun';
          _isLoading = false;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _isLoading = false);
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
        if (context.mounted) AppToast.showError(context, e);
      }
    }
  }

  Future<void> _signOut(BuildContext context) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Sign Out?'),
        content: const Text('You will be taken back to the login screen.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          ElevatedButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Sign Out'),
          ),
        ],
      ),
    );

    if (confirmed == true && context.mounted) {
      try {
        await FirebaseAuth.instance.signOut();
        getIt<AssistantBloc>().add(ResetAssistantSession());
        await LocalDatabase.instance.clearAllData();
        final prefs = await SharedPreferences.getInstance();
        await prefs.remove('hunar_setup_completed');
        if (context.mounted) context.go('/auth');
      } catch (e) {
        if (context.mounted) AppToast.showError(context, e);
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
                                  'Business profile updated!',
                                  title: 'Profile Updated',
                                );
                                _fetchProfile();
                              }
                            } catch (e) {
                              setModalState(() => isSaving = false);
                              if (context.mounted) AppToast.showError(context, e);
                            }
                          },
                    child: isSaving
                        ? const SizedBox(
                            height: 20,
                            width: 20,
                            child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2),
                          )
                        : const Text('Save Profile'),
                  ),
                ],
              ),
            );
          },
        );
      },
    );
  }

  void _showWorkingHoursDialog(BuildContext context) {
    // Parse current saved values
    final hourParts = _workingHours.split(' - ');
    String openTime = hourParts.isNotEmpty ? hourParts[0].trim() : '09:00';
    String closeTime = hourParts.length > 1 ? hourParts[1].trim() : '18:00';

    final selectedDays = Set<String>.from(
      _workingDays.split(',').map((d) => d.trim()).where((d) => d.isNotEmpty),
    );

    // Available time options
    final times = [
      '06:00', '07:00', '08:00', '09:00', '10:00', '11:00', '12:00',
      '13:00', '14:00', '15:00', '16:00', '17:00', '18:00', '19:00',
      '20:00', '21:00', '22:00', '23:00',
    ];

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
          builder: (ctx, setModal) {
            return Padding(
              padding: EdgeInsets.only(
                left: 24,
                right: 24,
                top: 24,
                bottom: MediaQuery.of(ctx).viewInsets.bottom + 32,
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Kitchen / Shop Working Hours',
                    style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 4),
                  const Text(
                    'Set when your kitchen or shop is open for orders.',
                    style: TextStyle(fontSize: 13, color: AppColors.textSecondary),
                  ),
                  const SizedBox(height: 20),

                  // Open / Close time row
                  Row(
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('Opens at', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: AppColors.textSecondary)),
                            const SizedBox(height: 6),
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
                              decoration: BoxDecoration(
                                border: Border.all(color: AppColors.border),
                                borderRadius: BorderRadius.circular(10),
                              ),
                              child: DropdownButton<String>(
                                value: openTime,
                                isExpanded: true,
                                underline: const SizedBox(),
                                items: times.map((t) => DropdownMenuItem(
                                  value: t,
                                  child: Text(_formatTime(t)),
                                )).toList(),
                                onChanged: (val) {
                                  if (val != null) setModal(() => openTime = val);
                                },
                              ),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(width: 12),
                      const Padding(
                        padding: EdgeInsets.only(top: 20),
                        child: Text('–', style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold, color: AppColors.textSecondary)),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('Closes at', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: AppColors.textSecondary)),
                            const SizedBox(height: 6),
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
                              decoration: BoxDecoration(
                                border: Border.all(color: AppColors.border),
                                borderRadius: BorderRadius.circular(10),
                              ),
                              child: DropdownButton<String>(
                                value: closeTime,
                                isExpanded: true,
                                underline: const SizedBox(),
                                items: times.map((t) => DropdownMenuItem(
                                  value: t,
                                  child: Text(_formatTime(t)),
                                )).toList(),
                                onChanged: (val) {
                                  if (val != null) setModal(() => closeTime = val);
                                },
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 20),

                  // Working days
                  const Text('Working Days', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: AppColors.textSecondary)),
                  const SizedBox(height: 10),
                  Wrap(
                    spacing: 8,
                    children: _allDays.map((day) {
                      final selected = selectedDays.contains(day);
                      return GestureDetector(
                        onTap: () {
                          setModal(() {
                            if (selected) {
                              selectedDays.remove(day);
                            } else {
                              selectedDays.add(day);
                            }
                          });
                        },
                        child: AnimatedContainer(
                          duration: const Duration(milliseconds: 180),
                          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                          decoration: BoxDecoration(
                            color: selected ? AppColors.primaryPlum : Colors.white,
                            borderRadius: BorderRadius.circular(20),
                            border: Border.all(
                              color: selected ? AppColors.primaryPlum : AppColors.border,
                            ),
                          ),
                          child: Text(
                            day,
                            style: TextStyle(
                              fontSize: 13,
                              fontWeight: FontWeight.w600,
                              color: selected ? Colors.white : AppColors.textSecondary,
                            ),
                          ),
                        ),
                      );
                    }).toList(),
                  ),
                  const SizedBox(height: 24),

                  ElevatedButton(
                    onPressed: isSaving
                        ? null
                        : () async {
                            if (selectedDays.isEmpty) {
                              AppToast.showError(ctx, 'Please select at least one working day.');
                              return;
                            }
                            setModal(() => isSaving = true);
                            try {
                              final hoursStr = '$openTime - $closeTime';
                              final daysStr = _allDays.where((d) => selectedDays.contains(d)).join(',');
                              final client = getIt<ApiClient>();
                              await client.put('/business/profile', data: {
                                'working_hours': hoursStr,
                                'working_days': daysStr,
                              });
                              if (context.mounted) {
                                Navigator.pop(ctx);
                                setState(() {
                                  _workingHours = hoursStr;
                                  _workingDays = daysStr;
                                });
                                AppToast.showSuccess(
                                  context,
                                  'Working hours updated!',
                                  title: 'Hours Saved',
                                );
                              }
                            } catch (e) {
                              setModal(() => isSaving = false);
                              if (context.mounted) AppToast.showError(context, e);
                            }
                          },
                    child: isSaving
                        ? const SizedBox(
                            height: 20,
                            width: 20,
                            child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2),
                          )
                        : const Text('Save Hours'),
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
    final currentUser = FirebaseAuth.instance.currentUser;
    final isLoggedIn = currentUser != null;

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
                        if (isLoggedIn && currentUser.email != null) ...[
                          const SizedBox(height: 4),
                          Text(
                            currentUser.email!,
                            style: const TextStyle(fontSize: 12, color: AppColors.textMuted),
                          ),
                        ],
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
                          title: const Text('Assistant languages'),
                          subtitle: const Text('Chat in English, Urdu or Roman Urdu. The assistant understands all three and replies in the language you write in.'),
                          onTap: () {
                            AppToast.showInfo(
                              context,
                              'There is nothing to switch: just write to the assistant in English, Urdu or Roman Urdu.',
                              title: 'Languages',
                            );
                          },
                        ),
                        const Divider(height: 1),
                        ListTile(
                          leading: const Icon(Icons.access_time_rounded, color: AppColors.secondaryOrchid),
                          title: const Text('Kitchen / Shop Working Hours'),
                          subtitle: Text('$_workingHoursDisplay ($_workingDaysDisplay)'),
                          trailing: const Icon(Icons.arrow_forward_ios_rounded, size: 14, color: AppColors.textMuted),
                          onTap: () => _showWorkingHoursDialog(context),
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
                        if (isLoggedIn) ...[
                          const Divider(height: 1),
                          ListTile(
                            leading: const Icon(Icons.logout_rounded, color: AppColors.textSecondary),
                            title: const Text('Sign Out'),
                            subtitle: Text(currentUser.email ?? ''),
                            onTap: () => _signOut(context),
                          ),
                        ],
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
                        Text('Your talent. Our intelligence.', style: TextStyle(fontSize: 12, color: AppColors.textSecondary)),
                        SizedBox(height: 2),
                        Text('Empowering Pakistani home entrepreneurs through agentic AI.', style: TextStyle(fontSize: 11.5, color: AppColors.textSecondary)),
                      ],
                    ),
                  ),
                  const SizedBox(height: 16),
                ],
              ),
            ),
    );
  }
}
