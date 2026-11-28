import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hunar_ai/core/widgets/hunar_logo.dart';
import 'package:hunar_ai/core/utils/formatters.dart';
import 'package:hunar_ai/features/dashboard/data/models/dashboard_model.dart';
import 'package:hunar_ai/features/orders/data/models/order_model.dart';

void main() {
  testWidgets('HunarLogo renders correctly with sparkle and text', (WidgetTester tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: HunarLogo(size: 40),
        ),
      ),
    );
    expect(find.text('H'), findsOneWidget);
    expect(find.byIcon(Icons.auto_awesome), findsOneWidget);
  });

  test('AppFormatters formats Pakistani Rupee currency properly', () {
    expect(AppFormatters.formatCurrency(48500), 'Rs. 48,500');
    expect(AppFormatters.formatCurrency(2000), 'Rs. 2,000');
  });

  test('DashboardData model deserialization', () {
    final json = {
      'business_name': 'Sweet Studio by Hunar',
      'owner_name': 'Fatima Khan',
      'currency': 'PKR',
      'monthly_revenue': 48500.0,
      'monthly_profit': 18200.0,
      'revenue_growth_pct': 12.0,
      'today_orders_count': 12,
      'pending_orders_count': 4,
      'unpaid_amount': 8000.0,
      'low_stock_count': 3,
      'weekly_sales': [
        {'day': 'Mon', 'sales': 4500.0}
      ],
      'hunar_briefing': 'You have three orders tomorrow.',
      'upcoming_priorities': [],
    };

    final data = DashboardData.fromJson(json);
    expect(data.businessName, 'Sweet Studio by Hunar');
    expect(data.monthlyRevenue, 48500.0);
    expect(data.monthlyProfit, 18200.0);
    expect(data.pendingOrdersCount, 4);
    expect(data.unpaidAmount, 8000.0);
  });

  test('OrderModel deserialization and status validation', () {
    final json = {
      'id': 12,
      'order_number': 'HN-0012',
      'customer_id': 1,
      'customer_name': 'Ayesha Tariq',
      'deadline': '2026-11-30T17:00:00Z',
      'status': 'Confirmed',
      'total_amount': 4500.0,
      'cost_estimate': 2200.0,
      'customization': 'Pink theme Happy Birthday Ayesha',
      'delivery_method': 'Pickup',
      'items': [],
      'payments': [],
      'paid_amount': 2000.0,
      'remaining_balance': 2500.0,
      'payment_status': 'Partially Paid',
    };

    final order = OrderModel.fromJson(json);
    expect(order.orderNumber, 'HN-0012');
    expect(order.customerName, 'Ayesha Tariq');
    expect(order.totalAmount, 4500.0);
    expect(order.paidAmount, 2000.0);
    expect(order.remainingBalance, 2500.0);
    expect(order.paymentStatus, 'Partially Paid');
  });
}
