import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../core/utils/formatters.dart';
import '../../../../core/widgets/app_toast.dart';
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

  static const List<String> _expenseCategories = ['Ingredients', 'Packaging', 'Utilities', 'Delivery', 'Labour', 'Other'];

  void _showAddExpenseDialog(BuildContext context) {
    final bloc = context.read<FinanceBloc>();
    final titleCtrl = TextEditingController();
    final amountCtrl = TextEditingController();
    final notesCtrl = TextEditingController();
    String category = _expenseCategories.first;
    String? titleError;
    String? amountError;

    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: const Text('Add Expense', style: TextStyle(fontWeight: FontWeight.bold)),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: titleCtrl,
                  textCapitalization: TextCapitalization.sentences,
                  decoration: InputDecoration(labelText: 'What was it for? *', hintText: 'e.g. Gas cylinder', errorText: titleError),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: amountCtrl,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: InputDecoration(labelText: 'Amount (Rs.) *', errorText: amountError),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  initialValue: category,
                  decoration: const InputDecoration(labelText: 'Category'),
                  items: _expenseCategories.map((c) => DropdownMenuItem(value: c, child: Text(c))).toList(),
                  onChanged: (v) => setDialogState(() => category = v ?? category),
                ),
                const SizedBox(height: 10),
                TextField(controller: notesCtrl, decoration: const InputDecoration(labelText: 'Notes (optional)')),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
            ElevatedButton(
              style: ElevatedButton.styleFrom(backgroundColor: AppColors.primaryPlum),
              onPressed: () {
                final title = titleCtrl.text.trim();
                final amount = double.tryParse(amountCtrl.text.trim());
                setDialogState(() {
                  titleError = title.isEmpty ? 'Please enter a title' : null;
                  amountError = (amount == null || amount <= 0) ? 'Enter an amount above 0' : null;
                });
                if (title.isEmpty || amount == null || amount <= 0) return;
                bloc.add(AddExpenseEvent(
                  title: title,
                  category: category,
                  amount: amount,
                  notes: notesCtrl.text.trim().isEmpty ? null : notesCtrl.text.trim(),
                ));
                Navigator.pop(ctx);
              },
              child: const Text('Add Expense', style: TextStyle(color: Colors.white)),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return BlocListener<FinanceBloc, FinanceState>(
      listenWhen: (previous, current) =>
          current is FinanceLoaded &&
          current.notice != null &&
          (previous is! FinanceLoaded || previous.notice != current.notice),
      listener: (context, state) {
        final notice = (state as FinanceLoaded).notice!;
        if (notice.isError) {
          AppToast.showError(context, notice.error, title: 'Could not save expense');
        } else {
          AppToast.showSuccess(context, notice.message, title: 'Expense added');
        }
      },
      child: _buildScaffold(context),
    );
  }

  Widget _buildScaffold(BuildContext context) {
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
      floatingActionButton: BlocBuilder<FinanceBloc, FinanceState>(
        builder: (context, state) => state is FinanceLoaded
            ? FloatingActionButton.extended(
                backgroundColor: AppColors.primaryPlum,
                onPressed: () => _showAddExpenseDialog(context),
                icon: const Icon(Icons.add, color: Colors.white),
                label: const Text('Add Expense', style: TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
              )
            : const SizedBox.shrink(),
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
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 96),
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
                            Flexible(
                              child: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Container(width: 10, height: 10, decoration: const BoxDecoration(color: AppColors.successEmerald, shape: BoxShape.circle)),
                                  const SizedBox(width: 6),
                                  Flexible(
                                    child: Text(
                                      'Received: ${AppFormatters.formatCurrency(s.cashReceived)}',
                                      overflow: TextOverflow.ellipsis,
                                      style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                            const SizedBox(width: 8),
                            Flexible(
                              child: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Container(width: 10, height: 10, decoration: const BoxDecoration(color: AppColors.warningAmber, shape: BoxShape.circle)),
                                  const SizedBox(width: 6),
                                  Flexible(
                                    child: Text(
                                      'Outstanding: ${AppFormatters.formatCurrency(s.outstandingBalance)}',
                                      overflow: TextOverflow.ellipsis,
                                      style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
                                    ),
                                  ),
                                ],
                              ),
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
                  if (state.expenses.isEmpty)
                    const Padding(
                      padding: EdgeInsets.symmetric(vertical: 8),
                      child: Text(
                        'No expenses recorded yet. Tap "Add Expense" to track gas, packaging, deliveries and more.',
                        style: TextStyle(fontSize: 13, color: AppColors.textMuted),
                      ),
                    ),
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
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(e.title, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.bold)),
                                  const SizedBox(height: 2),
                                  Text(e.category, style: const TextStyle(fontSize: 12, color: AppColors.textSecondary)),
                                ],
                              ),
                            ),
                            const SizedBox(width: 12),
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
