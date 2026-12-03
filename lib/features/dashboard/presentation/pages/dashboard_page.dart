import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';
import 'package:fl_chart/fl_chart.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../core/utils/formatters.dart';
import '../../../../core/widgets/hunar_logo.dart';
import '../../../../core/widgets/app_toast.dart';
import '../../../../core/sync/sync_manager.dart';
import '../../../../injection/service_locator.dart';
import '../bloc/dashboard_bloc.dart';
import '../widgets/record_payment_sheet.dart';
import '../../data/models/dashboard_model.dart';
import '../../data/repositories/dashboard_repository.dart';

class DashboardPage extends StatelessWidget {
  const DashboardPage({super.key});

  @override
  Widget build(BuildContext context) {
    return BlocProvider(
      create: (context) => getIt<DashboardBloc>()..add(LoadDashboard()),
      child: const DashboardView(),
    );
  }
}

class DashboardView extends StatelessWidget {
  const DashboardView({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.backgroundCream,
      body: SafeArea(
        child: BlocBuilder<DashboardBloc, DashboardState>(
          builder: (context, state) {
            if (state is DashboardLoading) {
              return const Center(
                child: CircularProgressIndicator(color: AppColors.primaryPlum),
              );
            }
            if (state is DashboardError) {
              return Center(
                child: Padding(
                  padding: const EdgeInsets.all(24),
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      const Icon(Icons.error_outline, size: 48, color: AppColors.errorRed),
                      const SizedBox(height: 16),
                      Text(state.message, textAlign: TextAlign.center),
                      const SizedBox(height: 16),
                      ElevatedButton(
                        onPressed: () => context.read<DashboardBloc>().add(LoadDashboard()),
                        child: const Text('Retry'),
                      ),
                    ],
                  ),
                ),
              );
            }
            if (state is DashboardLoaded) {
              return _buildDashboardContent(context, state.data);
            }
            return const SizedBox.shrink();
          },
        ),
      ),
    );
  }

  Widget _buildDashboardContent(BuildContext context, DashboardData data) {
    final isFreshClean = data.monthlyRevenue == 0 && data.todayOrdersCount == 0 && data.pendingOrdersCount == 0;

    return RefreshIndicator(
      onRefresh: () async {
        await getIt<SyncManager>().syncNow();
        if (context.mounted) {
          context.read<DashboardBloc>().add(RefreshDashboard());
        }
      },
      color: AppColors.primaryPlum,
      child: SingleChildScrollView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Top Bar
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const HunarLogo(size: 32),
                IconButton(
                  onPressed: () {
                    // Say what is actually due, rather than always claiming everything is fine
                    final reminders = <String>[
                      if (data.lowStockCount > 0) '${data.lowStockCount} item(s) are low on stock',
                      if (data.unpaidAmount > 0) 'Rs. ${data.unpaidAmount.toStringAsFixed(0)} is still unpaid',
                      if (data.pendingOrdersCount > 0) '${data.pendingOrdersCount} order(s) are pending',
                    ];
                    AppToast.showInfo(
                      context,
                      reminders.isEmpty ? 'Nothing needs your attention right now.' : '${reminders.join(' · ')}.',
                      title: 'Reminders',
                    );
                  },
                  icon: const Icon(Icons.notifications_none_rounded, color: AppColors.textPrimary, size: 26),
                ),
              ],
            ),
            const SizedBox(height: 12),

            // Greeting
            Text(
              'Welcome back 👋',
              style: TextStyle(
                fontSize: 14,
                fontWeight: FontWeight.w500,
                color: AppColors.textSecondary.withValues(alpha: 0.9),
              ),
            ),
            const SizedBox(height: 2),
            Text(
              data.businessName,
              style: const TextStyle(
                fontSize: 26,
                fontWeight: FontWeight.w800,
                color: AppColors.textPrimary,
                letterSpacing: -0.4,
              ),
            ),
            const SizedBox(height: 20),

            // Main Revenue Card (Inspired by User's Reference UI)
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(22),
              decoration: BoxDecoration(
                gradient: AppColors.plumGradient,
                borderRadius: BorderRadius.circular(24),
                boxShadow: [
                  BoxShadow(
                    color: AppColors.primaryPlum.withValues(alpha: 0.25),
                    blurRadius: 16,
                    offset: const Offset(0, 8),
                  ),
                ],
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '${DateFormat('MMMM').format(DateTime.now())} revenue',
                    style: TextStyle(
                      fontSize: 14,
                      color: Colors.white.withValues(alpha: 0.8),
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    AppFormatters.formatCurrency(data.monthlyRevenue),
                    style: const TextStyle(
                      fontSize: 32,
                      fontWeight: FontWeight.w900,
                      color: Colors.white,
                      letterSpacing: -0.5,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Row(
                    children: [
                      Icon(
                        data.revenueGrowthPct < 0 ? Icons.trending_down : Icons.trending_up,
                        color: AppColors.accentGold,
                        size: 16,
                      ),
                      const SizedBox(width: 4),
                      Text(
                        isFreshClean
                            ? 'Starting fresh'
                            : data.revenueGrowthPct == 0
                                ? 'This month so far'
                                : '${data.revenueGrowthPct.abs().toStringAsFixed(0)}% ${data.revenueGrowthPct > 0 ? 'up' : 'down'} vs last month',
                        style: const TextStyle(
                          fontSize: 13,
                          color: AppColors.accentGold,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 18),
                  Divider(color: Colors.white.withValues(alpha: 0.15), height: 1),
                  const SizedBox(height: 16),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Estimated profit',
                            style: TextStyle(
                              fontSize: 13,
                              color: Colors.white.withValues(alpha: 0.75),
                            ),
                          ),
                          const SizedBox(height: 4),
                          Text(
                            AppFormatters.formatCurrency(data.monthlyProfit),
                            style: const TextStyle(
                              fontSize: 20,
                              fontWeight: FontWeight.w800,
                              color: Colors.white,
                            ),
                          ),
                        ],
                      ),
                      InkWell(
                        onTap: () => context.push('/finance'),
                        child: Container(
                          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                          decoration: BoxDecoration(
                            color: Colors.white.withValues(alpha: 0.15),
                            borderRadius: BorderRadius.circular(12),
                          ),
                          child: const Row(
                            children: [
                              Text(
                                'Details',
                                style: TextStyle(
                                  color: Colors.white,
                                  fontSize: 12,
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                              SizedBox(width: 4),
                              Icon(Icons.arrow_forward_ios, color: Colors.white, size: 11),
                            ],
                          ),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 18),

            // 2x2 Quick Statistics (Matching Inspiration Screen)
            Row(
              children: [
                Expanded(
                  child: _buildQuickStatCard(
                    icon: Icons.shopping_bag_outlined,
                    label: 'Orders',
                    value: '${data.todayOrdersCount + data.pendingOrdersCount}',
                    onTap: () => context.go('/orders'),
                  ),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: _buildQuickStatCard(
                    icon: Icons.schedule_outlined,
                    label: 'Pending',
                    value: data.pendingOrdersCount.toString().padLeft(2, '0'),
                    onTap: () => context.go('/orders'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 14),
            Row(
              children: [
                Expanded(
                  child: _buildQuickStatCard(
                    icon: Icons.account_balance_wallet_outlined,
                    label: 'Unpaid',
                    value: AppFormatters.formatCurrency(data.unpaidAmount),
                    onTap: () => context.push('/finance'),
                  ),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: _buildQuickStatCard(
                    icon: Icons.inventory_2_outlined,
                    label: 'Low stock',
                    value: data.lowStockCount.toString().padLeft(2, '0'),
                    isAlert: data.lowStockCount > 0,
                    onTap: () => context.push('/inventory'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 20),

            // Fresh clean workspace prompt if no orders yet
            if (isFreshClean) ...[
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(18),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(20),
                  border: Border.all(color: AppColors.secondaryOrchid.withValues(alpha: 0.3)),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Icon(Icons.auto_awesome, color: AppColors.primaryPlum, size: 20),
                        SizedBox(width: 8),
                        Text(
                          'Fresh Workspace Active',
                          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15, color: AppColors.primaryPlum),
                        ),
                      ],
                    ),
                    const SizedBox(height: 6),
                    const Text(
                      'Your business records are completely clean. Scan a customer message to record your first order, or load sample demo data anytime.',
                      style: TextStyle(fontSize: 13, color: AppColors.textSecondary, height: 1.35),
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: OutlinedButton(
                            onPressed: () async {
                              final repo = getIt<DashboardRepository>();
                              await repo.seedDemo();
                              if (context.mounted) {
                                AppToast.showSuccess(context, 'Sample bakery demo loaded.');
                                context.read<DashboardBloc>().add(LoadDashboard());
                              }
                            },
                            child: const Text('Load Demo Data', style: TextStyle(fontSize: 12)),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: ElevatedButton(
                            onPressed: () => context.push('/scan-order'),
                            child: const Text('Scan Order', style: TextStyle(fontSize: 12)),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 20),
            ],

            // Quick Actions Horizontal Row
            Row(
              children: [
                Expanded(
                  child: _buildActionButton(
                    icon: Icons.document_scanner_rounded,
                    label: 'Scan Order',
                    onTap: () => context.push('/scan-order'),
                    isPrimary: true,
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: _buildActionButton(
                    icon: Icons.auto_awesome,
                    label: 'Ask Hunar',
                    onTap: () => context.go('/assistant'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: _buildActionButton(
                    icon: Icons.payments_outlined,
                    label: 'Record Payment',
                    onTap: () => _showRecordPaymentDialog(context),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: _buildActionButton(
                    icon: Icons.shopping_cart_outlined,
                    label: 'Shopping List',
                    onTap: () => context.push('/shopping-list'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 22),

            // Hunar Insights Card (Light Lavender with Sparkle)
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(18),
              decoration: BoxDecoration(
                color: AppColors.lightLavender,
                borderRadius: BorderRadius.circular(20),
                border: Border.all(color: AppColors.secondaryOrchid.withValues(alpha: 0.2)),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Row(
                    children: [
                      Icon(Icons.auto_awesome, color: AppColors.primaryPlum, size: 18),
                      SizedBox(width: 8),
                      Text(
                        'Hunar insights',
                        style: TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w700,
                          color: AppColors.primaryPlum,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Text(
                    data.hunarBriefing,
                    style: const TextStyle(
                      fontSize: 14,
                      color: AppColors.textPrimary,
                      height: 1.45,
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 24),

            // Weekly Sales Bar Chart
            Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(22),
                border: Border.all(color: AppColors.border),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Weekly sales',
                    style: TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.w700,
                      color: AppColors.textPrimary,
                    ),
                  ),
                  const SizedBox(height: 18),
                  SizedBox(
                    height: 140,
                    child: BarChart(
                      BarChartData(
                        alignment: BarChartAlignment.spaceAround,
                        maxY: _chartMax(data.weeklySales),
                        barTouchData: BarTouchData(enabled: true),
                        titlesData: FlTitlesData(
                          show: true,
                          bottomTitles: AxisTitles(
                            sideTitles: SideTitles(
                              showTitles: true,
                              getTitlesWidget: (val, meta) {
                                final index = val.toInt();
                                if (index >= 0 && index < data.weeklySales.length) {
                                  return Padding(
                                    padding: const EdgeInsets.only(top: 8),
                                    child: Text(
                                      data.weeklySales[index]['day'] ?? '',
                                      style: const TextStyle(
                                        fontSize: 11,
                                        fontWeight: FontWeight.w600,
                                        color: AppColors.textSecondary,
                                      ),
                                    ),
                                  );
                                }
                                return const SizedBox.shrink();
                              },
                            ),
                          ),
                          leftTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
                          topTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
                          rightTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
                        ),
                        gridData: const FlGridData(show: false),
                        borderData: FlBorderData(show: false),
                        barGroups: data.weeklySales.asMap().entries.map((entry) {
                          final idx = entry.key;
                          final sales = _salesOf(entry.value);
                          final isToday = idx == data.weeklySales.length - 1;
                          return BarChartGroupData(
                            x: idx,
                            barRods: [
                              BarChartRodData(
                                toY: sales > 0 ? sales : _chartMax(data.weeklySales) * 0.03,
                                color: isToday ? AppColors.primaryPlum : AppColors.secondaryOrchid.withValues(alpha: 0.35),
                                width: 18,
                                borderRadius: BorderRadius.circular(6),
                              ),
                            ],
                          );
                        }).toList(),
                      ),
                    ),
                  ),
                  if (data.weeklySales.every((e) => _salesOf(e) == 0))
                    const Padding(
                      padding: EdgeInsets.only(top: 10),
                      child: Text(
                        'No sales booked in the last 7 days yet.',
                        style: TextStyle(fontSize: 12.5, color: AppColors.textMuted),
                      ),
                    ),
                ],
              ),
            ),
            const SizedBox(height: 24),

            // Today's Priorities
            if (data.upcomingPriorities.isNotEmpty) ...[
              const Text(
                'Today\'s priorities',
                style: TextStyle(
                  fontSize: 17,
                  fontWeight: FontWeight.w700,
                  color: AppColors.textPrimary,
                ),
              ),
              const SizedBox(height: 12),
              ...data.upcomingPriorities.map((p) => Container(
                    margin: const EdgeInsets.only(bottom: 10),
                    padding: const EdgeInsets.all(16),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(16),
                      border: Border.all(color: AppColors.border),
                    ),
                    child: Row(
                      children: [
                        Container(
                          padding: const EdgeInsets.all(10),
                          decoration: BoxDecoration(
                            color: p['type'] == 'order'
                                ? AppColors.primaryPlum.withValues(alpha: 0.1)
                                : AppColors.warningAmber.withValues(alpha: 0.1),
                            shape: BoxShape.circle,
                          ),
                          child: Icon(
                            p['type'] == 'order' ? Icons.cake_outlined : Icons.warning_amber_rounded,
                            color: p['type'] == 'order' ? AppColors.primaryPlum : AppColors.warningAmber,
                            size: 20,
                          ),
                        ),
                        const SizedBox(width: 14),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                p['title'] ?? '',
                                style: const TextStyle(
                                  fontSize: 14,
                                  fontWeight: FontWeight.w700,
                                  color: AppColors.textPrimary,
                                ),
                              ),
                              const SizedBox(height: 2),
                              Text(
                                p['description'] ?? '',
                                style: const TextStyle(
                                  fontSize: 12,
                                  color: AppColors.textSecondary,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  )),
            ],
            const SizedBox(height: 20),
          ],
        ),
      ),
    );
  }

  Widget _buildQuickStatCard({
    required IconData icon,
    required String label,
    required String value,
    bool isAlert = false,
    VoidCallback? onTap,
  }) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(20),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(20),
          border: Border.all(color: isAlert ? AppColors.warningAmber.withValues(alpha: 0.5) : AppColors.border),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(
              icon,
              size: 20,
              color: isAlert ? AppColors.warningAmber : AppColors.secondaryOrchid,
            ),
            const SizedBox(height: 12),
            Text(
              value,
              style: const TextStyle(
                fontSize: 22,
                fontWeight: FontWeight.w800,
                color: AppColors.textPrimary,
                letterSpacing: -0.3,
              ),
            ),
            const SizedBox(height: 2),
            Text(
              label,
              style: const TextStyle(
                fontSize: 13,
                color: AppColors.textSecondary,
                fontWeight: FontWeight.w500,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildActionButton({
    required IconData icon,
    required String label,
    required VoidCallback onTap,
    bool isPrimary = false,
  }) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(16),
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 12),
        decoration: BoxDecoration(
          color: isPrimary ? AppColors.primaryPlum : Colors.white,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(
            color: isPrimary ? AppColors.primaryPlum : AppColors.border,
          ),
          boxShadow: isPrimary
              ? [
                  BoxShadow(
                    color: AppColors.primaryPlum.withValues(alpha: 0.2),
                    blurRadius: 10,
                    offset: const Offset(0, 4),
                  )
                ]
              : null,
        ),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(
              icon,
              size: 18,
              color: isPrimary ? Colors.white : AppColors.primaryPlum,
            ),
            const SizedBox(width: 8),
            Text(
              label,
              style: TextStyle(
                fontSize: 13,
                fontWeight: FontWeight.w700,
                color: isPrimary ? Colors.white : AppColors.primaryPlum,
              ),
            ),
          ],
        ),
      ),
    );
  }

  /// The server sends each day's total as `sales` (older versions used `amount`).
  double _salesOf(Map<String, dynamic> day) => ((day['sales'] ?? day['amount']) as num?)?.toDouble() ?? 0.0;

  /// Chart height follows the data (with headroom) instead of a fixed Rs. 12,000.
  double _chartMax(List<Map<String, dynamic>> week) {
    final top = week.fold<double>(0.0, (m, d) => _salesOf(d) > m ? _salesOf(d) : m);
    return top > 0 ? top * 1.25 : 1000;
  }

  Future<void> _showRecordPaymentDialog(BuildContext context) async {
    final bloc = context.read<DashboardBloc>();
    final recorded = await showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (ctx) => const RecordPaymentSheet(),
    );
    if (recorded != null && context.mounted) {
      AppToast.showSuccess(context, recorded, title: 'Payment recorded');
      bloc.add(RefreshDashboard());
    }
  }
}
