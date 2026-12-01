import 'package:flutter/material.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../core/utils/formatters.dart';
import '../../../../core/widgets/app_toast.dart';
import '../../../../injection/service_locator.dart';
import '../../../finance/data/repositories/finance_repository.dart';
import '../../../orders/data/models/order_model.dart';
import '../../../orders/data/repositories/orders_repository.dart';

/// Bottom sheet to record money received against an order that still has a balance.
/// Pops with a confirmation message once the payment is saved.
class RecordPaymentSheet extends StatefulWidget {
  const RecordPaymentSheet({super.key});

  @override
  State<RecordPaymentSheet> createState() => _RecordPaymentSheetState();
}

class _RecordPaymentSheetState extends State<RecordPaymentSheet> {
  static const List<String> _methods = ['Cash', 'Bank Transfer', 'Easypaisa', 'JazzCash'];

  final TextEditingController _amountController = TextEditingController();
  List<OrderModel> _orders = [];
  OrderModel? _selected;
  String _method = _methods.first;
  bool _loading = true;
  bool _loadFailed = false;
  bool _saving = false;
  String? _amountError;

  @override
  void initState() {
    super.initState();
    _loadOrders();
  }

  @override
  void dispose() {
    _amountController.dispose();
    super.dispose();
  }

  Future<void> _loadOrders() async {
    setState(() {
      _loading = true;
      _loadFailed = false;
    });
    try {
      final all = await getIt<OrdersRepository>().getOrders();
      final owing = all.where((o) => o.status != 'Cancelled' && o.remainingBalance > 0.01).toList()
        ..sort((a, b) => a.deadline.compareTo(b.deadline));
      if (!mounted) return;
      setState(() {
        _orders = owing;
        _loading = false;
        if (owing.isNotEmpty) _select(owing.first);
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _loadFailed = true;
      });
    }
  }

  void _select(OrderModel order) {
    _selected = order;
    _amountError = null;
    final remaining = order.remainingBalance;
    _amountController.text = remaining % 1 == 0 ? remaining.toInt().toString() : remaining.toStringAsFixed(2);
  }

  Future<void> _save() async {
    final order = _selected;
    final amount = double.tryParse(_amountController.text.trim());
    if (order == null) return;
    if (amount == null || amount <= 0) {
      setState(() => _amountError = 'Enter an amount above 0');
      return;
    }
    if (amount > order.remainingBalance + 0.01) {
      setState(() => _amountError = 'Only ${AppFormatters.formatCurrency(order.remainingBalance)} is still owed on this order');
      return;
    }
    setState(() {
      _saving = true;
      _amountError = null;
    });
    try {
      await getIt<FinanceRepository>().recordPayment(orderId: order.id, amount: amount, method: _method);
      if (!mounted) return;
      Navigator.pop(context, '${AppFormatters.formatCurrency(amount)} recorded for ${order.customerName} (#${order.orderNumber}).');
    } catch (e) {
      if (!mounted) return;
      setState(() => _saving = false);
      AppToast.showError(context, e, title: 'Could not record payment');
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(left: 24, right: 24, top: 24, bottom: MediaQuery.of(context).viewInsets.bottom + 24),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Record Payment', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
          const SizedBox(height: 6),
          const Text(
            'Choose the order and enter the money you received for it.',
            style: TextStyle(fontSize: 13, color: AppColors.textSecondary),
          ),
          const SizedBox(height: 18),
          if (_loading)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 24),
              child: Center(child: CircularProgressIndicator(color: AppColors.primaryPlum)),
            )
          else if (_loadFailed)
            Column(
              children: [
                const Text("Couldn't load your orders."),
                TextButton(onPressed: _loadOrders, child: const Text('Try again')),
              ],
            )
          else if (_orders.isEmpty)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 16),
              child: Text(
                'All your orders are fully paid. Nothing to record right now.',
                style: TextStyle(fontSize: 14, color: AppColors.textSecondary),
              ),
            )
          else ...[
            DropdownButtonFormField<OrderModel>(
              initialValue: _selected,
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Order'),
              items: _orders
                  .map((o) => DropdownMenuItem(
                        value: o,
                        child: Text(
                          '#${o.orderNumber} · ${o.customerName} — ${AppFormatters.formatCurrency(o.remainingBalance)} due',
                          overflow: TextOverflow.ellipsis,
                        ),
                      ))
                  .toList(),
              onChanged: _saving ? null : (o) => setState(() => _select(o!)),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _amountController,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              decoration: InputDecoration(labelText: 'Amount received (PKR)', prefixText: 'Rs. ', errorText: _amountError),
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
              initialValue: _method,
              decoration: const InputDecoration(labelText: 'Paid by'),
              items: _methods.map((m) => DropdownMenuItem(value: m, child: Text(m))).toList(),
              onChanged: _saving ? null : (m) => setState(() => _method = m ?? _method),
            ),
            const SizedBox(height: 20),
            ElevatedButton(
              onPressed: _saving ? null : _save,
              child: _saving
                  ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2))
                  : const Text('Record Payment'),
            ),
          ],
        ],
      ),
    );
  }
}
