import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import '../../../../core/constants/app_colors.dart';

class BusinessHubPage extends StatelessWidget {
  const BusinessHubPage({super.key});

  @override
  Widget build(BuildContext context) {
    final modules = [
      {
        'title': 'Finance & Profits',
        'subtitle': 'Sales, cash flow, expenses & margins',
        'icon': Icons.account_balance_wallet_rounded,
        'route': '/finance',
        'accent': AppColors.primaryPlum,
      },
      {
        'title': 'Pricing Calculator',
        'subtitle': 'Calculate profitable selling prices',
        'icon': Icons.calculate_rounded,
        'route': '/pricing-calculator',
        'accent': AppColors.secondaryOrchid,
      },
      {
        'title': 'Inventory & Stock',
        'subtitle': 'Track flour, sugar, packaging & alerts',
        'icon': Icons.inventory_2_rounded,
        'route': '/inventory',
        'accent': AppColors.warningAmber,
      },
      {
        'title': 'Smart Shopping List',
        'subtitle': 'Ingredients required for upcoming orders',
        'icon': Icons.shopping_cart_rounded,
        'route': '/shopping-list',
        'accent': AppColors.successEmerald,
      },
      {
        'title': 'Production Schedule',
        'subtitle': 'Daily capacity, calendar & conflicts',
        'icon': Icons.calendar_month_rounded,
        'route': '/schedule',
        'accent': AppColors.secondaryOrchid,
      },
      {
        'title': 'Customer Directory',
        'subtitle': 'History, notes & WhatsApp drafts',
        'icon': Icons.people_alt_rounded,
        'route': '/customers',
        'accent': AppColors.primaryPlum,
      },
      {
        'title': 'Products & Recipes',
        'subtitle': 'Cakes, cupcakes, brownies & costs',
        'icon': Icons.cake_rounded,
        'route': '/products',
        'accent': AppColors.accentGold,
      },
    ];

    return Scaffold(
      backgroundColor: AppColors.backgroundCream,
      appBar: AppBar(
        title: const Text('Business Hub', style: TextStyle(fontWeight: FontWeight.bold)),
      ),
      body: ListView.separated(
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
        itemCount: modules.length,
        separatorBuilder: (context, index) => const SizedBox(height: 12),
        itemBuilder: (context, index) {
          final m = modules[index];
          final accent = m['accent'] as Color;
          return Container(
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(20),
              border: Border.all(color: AppColors.border),
            ),
            child: ListTile(
              contentPadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 10),
              leading: Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: accent.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(16),
                ),
                child: Icon(m['icon'] as IconData, color: accent, size: 24),
              ),
              title: Text(
                m['title'] as String,
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16),
              ),
              subtitle: Text(
                m['subtitle'] as String,
                style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary),
              ),
              trailing: const Icon(Icons.arrow_forward_ios_rounded, size: 14, color: AppColors.textMuted),
              onTap: () => context.push(m['route'] as String),
            ),
          );
        },
      ),
    );
  }
}
