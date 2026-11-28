import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../core/utils/formatters.dart';
import '../../../../injection/service_locator.dart';
import '../bloc/finance_bloc.dart';

class FinancePage extends StatelessWidget {
  const FinancePage({super.key});

  @override
  Widget build(BuildContext context) {
    return BlocProvider(
      create: (context) => getIt<FinanceBloc>()..add(LoadFinanceSummary()),
      child: const FinanceView(),
    );
  }
}

class FinanceView extends StatelessWidget {
  const FinanceView({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.backgroundCream,
      appBar: AppBar(
        title: const Text('Business Finance', style: TextStyle(fontWeight: FontWeight.bold)),
        actions: [
          IconButton(
            icon: const Icon(Icons.calculate_outlined, color: AppColors.primaryPlum),
            tooltip: 'Pricing Calculator',
            onPressed: () => context.push('/pricing-calculator'),
          ),
        ],
      ),
      body: BlocBuilder<FinanceBloc, FinanceState>(
        builder: (context, state) {
          if (state is FinanceLoading) {
            return const Center(child: CircularProgressIndicator(color: AppColors.primaryPlum));
          }
          if (state is FinanceError) {
            return Center(child: Text(state.message));
          }
          if (state is FinanceLoaded) {
            final s = state.summary;
            return SingleChildScrollView(
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // Profit Summary Card (Matching Inspiration UI Image 3)
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(22),
                    decoration: BoxDecoration(
                      gradient: AppColors.plumGradient,
                      borderRadius: BorderRadius.circular(24),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('Estimated profit', style: TextStyle(color: Colors.white.withValues(alpha: 0.8), fontSize: 13)),
                        const SizedBox(height: 6),
                        Text(
                          AppFormatters.formatCurrency(s.estimatedGrossProfit),
                          style: const TextStyle(fontSize: 32, fontWeight: FontWeight.w900, color: Colors.white, letterSpacing: -0.4),
                        ),
                        const SizedBox(height: 16),
                        Divider(color: Colors.white.withValues(alpha: 0.15)),
                        const SizedBox(height: 12),
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            _buildMiniMetric('Total Sales', s.totalSales),
                            _buildMiniMetric('Cash Received', s.cashReceived),
                            _buildMiniMetric('Expenses', s.totalExpenses),
                          ],
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 20),

                  // Payment Breakdown Progress Bar (Matching Inspiration UI Image 4)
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
                        const Text('Payment breakdown', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
                        const SizedBox(height: 14),
                        ClipRRect(
                          borderRadius: BorderRadius.circular(8),
                          child: Row(
                            children: [
                              Expanded(
                                flex: s.cashReceived.toInt() > 0 ? s.cashReceived.toInt() : 1,
                                child: Container(height: 12, color: AppColors.successEmerald),
                              ),
                              Expanded(
                                flex: s.outstandingBalance.toInt() > 0 ? s.outstandingBalance.toInt() : 1,
                                child: Container(height: 12, color: AppColors.warningAmber),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(height: 12),
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Row(
                              children: [
                                Container(width: 10, height: 10, decoration: const BoxDecoration(color: AppColors.successEmerald, shape: BoxShape.circle)),
                                const SizedBox(width: 6),
                                Text('Received: ${AppFormatters.formatCurrency(s.cashReceived)}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                              ],
                            ),
                            Row(
                              children: [
                                Container(width: 10, height: 10, decoration: const BoxDecoration(color: AppColors.warningAmber, shape: BoxShape.circle)),
                                const SizedBox(width: 6),
                                Text('Outstanding: ${AppFormatters.formatCurrency(s.outstandingBalance)}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                              ],
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 20),

                  // Smart Pricing Calculator Banner (Matching Inspiration UI Image 4)
                  InkWell(
                    onTap: () => context.push('/pricing-calculator'),
                    borderRadius: BorderRadius.circular(20),
                    child: Container(
                      width: double.infinity,
                      padding: const EdgeInsets.all(18),
                      decoration: BoxDecoration(
                        color: AppColors.lightLavender,
                        borderRadius: BorderRadius.circular(20),
                        border: Border.all(color: AppColors.secondaryOrchid.withValues(alpha: 0.3)),
                      ),
                      child: const Row(
                        children: [
                          Icon(Icons.auto_awesome, color: AppColors.primaryPlum, size: 26),
                          SizedBox(width: 14),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text('Smart pricing calculator', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: AppColors.primaryPlum)),
                                SizedBox(height: 2),
                                Text('Know what your work is worth with true profit margins.', style: TextStyle(fontSize: 12.5, color: AppColors.textSecondary)),
                              ],
                            ),
                          ),
                          Icon(Icons.arrow_forward_ios_rounded, size: 14, color: AppColors.primaryPlum),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 20),

                  // Recent Expenses List
                  const Text('Recent Business Expenses', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                  const SizedBox(height: 12),
                  ...state.expenses.map((e) => Container(
                        margin: const EdgeInsets.only(bottom: 10),
                        padding: const EdgeInsets.all(16),
                        decoration: BoxDecoration(
                          color: Colors.white,
                          borderRadius: BorderRadius.circular(16),
                          border: Border.all(color: AppColors.border),
                        ),
                        child: Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(e.title, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.bold)),
                                const SizedBox(height: 2),
                                Text(e.category, style: const TextStyle(fontSize: 12, color: AppColors.textSecondary)),
                              ],
                            ),
                            Text(
                              '- ${AppFormatters.formatCurrency(e.amount)}',
                              style: const TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: AppColors.errorRed),
                            ),
                          ],
                        ),
                      )),
                ],
              ),
            );
          }
          return const SizedBox.shrink();
        },
      ),
    );
  }

  Widget _buildMiniMetric(String label, double val) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: TextStyle(color: Colors.white.withValues(alpha: 0.7), fontSize: 11)),
        const SizedBox(height: 2),
        Text(AppFormatters.formatCurrency(val), style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold, fontSize: 13.5)),
      ],
    );
  }
}
