import 'package:flutter/material.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../core/widgets/hunar_logo.dart';
import '../../../../core/widgets/app_toast.dart';
import '../../../../injection/service_locator.dart';
import '../../../../core/network/api_client.dart';

class BusinessSetupPage extends StatefulWidget {
  const BusinessSetupPage({super.key});

  @override
  State<BusinessSetupPage> createState() => _BusinessSetupPageState();
}

class _BusinessSetupPageState extends State<BusinessSetupPage> {
  final _formKey = GlobalKey<FormState>();
  final _ownerController = TextEditingController();
  final _businessController = TextEditingController();
  final _cityController = TextEditingController(text: 'Lahore');
  final _capacityController = TextEditingController(text: '5');
  final _marginController = TextEditingController(text: '40');

  String _selectedCategory = 'Baking and food';
  bool _isSaving = false;

  final List<String> _categories = [
    'Baking and food',
    'Tailoring & clothing',
    'Handmade crafts & jewellery',
    'Art & customized gifts',
    'Small home business',
  ];

  @override
  void initState() {
    super.initState();
    final user = FirebaseAuth.instance.currentUser;
    if (user?.displayName != null && user!.displayName!.isNotEmpty) {
      _ownerController.text = user.displayName!;
    }
    try {
      final client = getIt<ApiClient>();
      client.get('/business/profile').then((res) {
        if (mounted && res.data != null) {
          final d = res.data;
          if (d['business_name'] != null && d['business_name'] != 'My Business') {
            setState(() {
              _businessController.text = d['business_name'];
              if (d['owner_name'] != null && d['owner_name'] != 'Business Owner') {
                _ownerController.text = d['owner_name'];
              }
              if (d['city'] != null) {
                _cityController.text = d['city'];
              }
            });
          }
        }
      }).catchError((_) {});
    } catch (_) {}
  }

  @override
  void dispose() {
    _ownerController.dispose();
    _businessController.dispose();
    _cityController.dispose();
    _capacityController.dispose();
    _marginController.dispose();
    super.dispose();
  }

  Future<void> _saveAndContinue() async {
    if (!_formKey.currentState!.validate()) return;

    setState(() => _isSaving = true);
    try {
      final client = getIt<ApiClient>();
      final capacity = int.tryParse(_capacityController.text.trim()) ?? 5;
      final margin = double.tryParse(_marginController.text.trim()) ?? 40.0;

      await client.put(
        '/business/profile',
        data: {
          'owner_name': _ownerController.text.trim(),
          'business_name': _businessController.text.trim(),
          'business_type': _selectedCategory,
          'city': _cityController.text.trim(),
          'daily_capacity': capacity,
          'default_margin': margin,
        },
      );

      final prefs = await SharedPreferences.getInstance();
      await prefs.setBool('hunar_setup_completed', true);

      if (mounted) {
        AppToast.showSuccess(
          context,
          'Welcome to Hunar AI! Your business profile is ready.',
          title: 'Setup Complete',
        );
        context.go('/dashboard');
      }
    } catch (e) {
      if (mounted) {
        setState(() => _isSaving = false);
        AppToast.showError(context, e);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.backgroundCream,
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 20),
          child: Form(
            key: _formKey,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    HunarLogo(size: 32),
                    Text(
                      'Step 1 of 1',
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                        color: AppColors.secondaryOrchid,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 28),
                const Text(
                  'Set up your business',
                  style: TextStyle(
                    fontSize: 26,
                    fontWeight: FontWeight.w800,
                    color: AppColors.textPrimary,
                    letterSpacing: -0.4,
                  ),
                ),
                const SizedBox(height: 6),
                const Text(
                  'Personalize Hunar AI with your craft details so your AI assistant can calculate accurate prices and manage capacity.',
                  style: TextStyle(
                    fontSize: 14,
                    color: AppColors.textSecondary,
                    height: 1.4,
                  ),
                ),
                const SizedBox(height: 28),

                // Owner Name
                TextFormField(
                  controller: _ownerController,
                  decoration: const InputDecoration(
                    labelText: 'Your Name (Owner) *',
                    hintText: 'e.g. Fatima Khan or Sara Ahmed',
                    prefixIcon: Icon(Icons.person_outline, color: AppColors.primaryPlum),
                  ),
                  validator: (val) {
                    if (val == null || val.trim().isEmpty) {
                      return 'Please enter your name';
                    }
                    return null;
                  },
                ),
                const SizedBox(height: 18),

                // Business Name
                TextFormField(
                  controller: _businessController,
                  decoration: const InputDecoration(
                    labelText: 'Business / Brand Name *',
                    hintText: 'e.g. Sweet Studio or Sara Bakes',
                    prefixIcon: Icon(Icons.storefront_outlined, color: AppColors.primaryPlum),
                  ),
                  validator: (val) {
                    if (val == null || val.trim().isEmpty) {
                      return 'Please enter your business name';
                    }
                    return null;
                  },
                ),
                const SizedBox(height: 18),

                // Business Category
                DropdownButtonFormField<String>(
                  initialValue: _selectedCategory,
                  decoration: const InputDecoration(
                    labelText: 'Craft / Business Category',
                    prefixIcon: Icon(Icons.category_outlined, color: AppColors.primaryPlum),
                  ),
                  items: _categories.map((cat) {
                    return DropdownMenuItem(value: cat, child: Text(cat));
                  }).toList(),
                  onChanged: (val) {
                    if (val != null) setState(() => _selectedCategory = val);
                  },
                ),
                const SizedBox(height: 18),

                // City
                TextFormField(
                  controller: _cityController,
                  decoration: const InputDecoration(
                    labelText: 'City *',
                    hintText: 'e.g. Lahore, Karachi, Rawalpindi',
                    prefixIcon: Icon(Icons.location_on_outlined, color: AppColors.primaryPlum),
                  ),
                  validator: (val) {
                    if (val == null || val.trim().isEmpty) {
                      return 'Please enter your city';
                    }
                    return null;
                  },
                ),
                const SizedBox(height: 18),

                // Capacity & Margin in Row
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _capacityController,
                        keyboardType: TextInputType.number,
                        decoration: const InputDecoration(
                          labelText: 'Daily Capacity',
                          hintText: '5 orders/day',
                          prefixIcon: Icon(Icons.speed_outlined, color: AppColors.primaryPlum),
                        ),
                      ),
                    ),
                    const SizedBox(width: 14),
                    Expanded(
                      child: TextFormField(
                        controller: _marginController,
                        keyboardType: TextInputType.number,
                        decoration: const InputDecoration(
                          labelText: 'Profit Margin %',
                          hintText: '40%',
                          prefixIcon: Icon(Icons.percent_outlined, color: AppColors.primaryPlum),
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 36),

                // Submit Button
                ElevatedButton(
                  onPressed: _isSaving ? null : _saveAndContinue,
                  style: ElevatedButton.styleFrom(
                    backgroundColor: AppColors.primaryPlum,
                    minimumSize: const Size.fromHeight(54),
                  ),
                  child: _isSaving
                      ? const SizedBox(
                          height: 22,
                          width: 22,
                          child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2),
                        )
                      : const Text(
                          'Launch Hunar AI',
                          style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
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
