import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hunar_ai/core/network/api_client.dart';
import 'package:hunar_ai/core/theme/app_theme.dart';
import 'package:hunar_ai/features/dashboard/data/models/dashboard_model.dart';
import 'package:hunar_ai/features/dashboard/data/repositories/dashboard_repository.dart';
import 'package:hunar_ai/features/dashboard/presentation/bloc/dashboard_bloc.dart';
import 'package:hunar_ai/features/dashboard/presentation/pages/dashboard_page.dart';
import 'package:hunar_ai/features/dashboard/presentation/widgets/record_payment_sheet.dart';
import 'package:hunar_ai/features/finance/data/repositories/finance_repository.dart';
import 'package:hunar_ai/features/orders/data/models/order_model.dart';
import 'package:hunar_ai/features/orders/data/repositories/orders_repository.dart';
import 'package:hunar_ai/injection/service_locator.dart';

ApiClient _client() => ApiClient(baseUrl: 'http://localhost:0');

OrderModel order(int id, String number, String customer, {double total = 8000, double paid = 0, String status = 'Confirmed'}) =>
    OrderModel.fromJson({
      'id': id, 'order_number': number, 'customer_id': 1, 'customer_name': customer, 'deadline': '2026-12-05T17:00:00+05:00',
      'status': status, 'total_amount': total, 'cost_estimate': 0.0, 'delivery_method': 'Pickup', 'items': [], 'payments': [],
      'paid_amount': paid, 'remaining_balance': total - paid, 'payment_status': paid > 0 ? 'Partial' : 'Unpaid',
    });

class FakeOrdersRepository extends OrdersRepository {
  FakeOrdersRepository(this.orders) : super(apiClient: _client());
  final List<OrderModel> orders;
  @override
  Future<List<OrderModel>> getOrders({String? status, String? search}) async => orders;
}

class FakeFinanceRepository extends FinanceRepository {
  FakeFinanceRepository() : super(apiClient: _client());
  final List<Map<String, Object?>> payments = [];
  Object? error;

  @override
  Future<void> recordPayment({required int orderId, required double amount, required String method, String? reference, String? notes}) async {
    if (error != null) throw error!;
    payments.add({'order': orderId, 'amount': amount, 'method': method});
  }
}

class FakeDashboardRepository extends DashboardRepository {
  FakeDashboardRepository(this.weeklySales) : super(apiClient: _client());
  final List<Map<String, dynamic>> weeklySales;

  @override
  Future<DashboardData> getDashboardData() async => DashboardData(
        businessName: 'Jhumka shop', ownerName: 'Eman', currency: 'PKR', monthlyRevenue: 21000, monthlyProfit: 8000,
        revenueGrowthPct: 0, todayOrdersCount: 0, ordersCount: 4, pendingOrdersCount: 4, unpaidAmount: 21000, lowStockCount: 1,
        weeklySales: weeklySales, hunarBriefing: 'hi', upcomingPriorities: const [],
      );
}

void main() {
  setUp(() async => getIt.reset());

  void phoneView(WidgetTester tester) {
    tester.view.physicalSize = const Size(390, 1200);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);
  }

  Widget app(Widget home) => MaterialApp(
        theme: AppTheme.lightTheme,
        // the test font (Ahem) is far wider than the real UI font; scale it so layout is meaningful
        builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context).copyWith(textScaler: const TextScaler.linear(0.55)),
          child: child!,
        ),
        home: home,
      );

  Widget sheetHost() => app(Scaffold(
        body: Builder(
          builder: (context) => Center(
            child: TextButton(
              onPressed: () async {
                final msg = await showModalBottomSheet<String>(context: context, isScrollControlled: true, builder: (_) => const RecordPaymentSheet());
                if (msg != null) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
              },
              child: const Text('open'),
            ),
          ),
        ),
      ));

  group('Record Payment sheet', () {
    testWidgets('records the chosen amount against the chosen order', (tester) async {
      phoneView(tester);
      final finance = FakeFinanceRepository();
      getIt.registerSingleton<FinanceRepository>(finance);
      getIt.registerSingleton<OrdersRepository>(FakeOrdersRepository([
        order(1, 'HN-0001', 'Esha', total: 8000),
        order(2, 'HN-0002', 'Settled', total: 5000, paid: 5000), // nothing owed: not offered
        order(3, 'HN-0003', 'Gone', status: 'Cancelled'),        // cancelled: not offered
      ]));
      await tester.pumpWidget(sheetHost());
      await tester.tap(find.text('open'));
      await tester.pumpAndSettle();

      expect(find.text('Record Payment'), findsWidgets);
      expect(find.textContaining('Esha'), findsOneWidget);
      expect(find.textContaining('Settled'), findsNothing);
      expect(find.textContaining('Gone'), findsNothing);
      // the amount is pre-filled with what is still owed; change it to an advance
      await tester.enterText(find.byType(TextField), '2000');
      await tester.tap(find.widgetWithText(ElevatedButton, 'Record Payment'));
      await tester.pumpAndSettle();

      expect(finance.payments.single, {'order': 1, 'amount': 2000.0, 'method': 'Cash'});
      expect(find.textContaining('recorded for Esha'), findsOneWidget);
      await tester.pump(const Duration(seconds: 5));
    });

    testWidgets('rejects an amount above the balance and a server failure keeps the sheet open', (tester) async {
      phoneView(tester);
      final finance = FakeFinanceRepository();
      getIt.registerSingleton<FinanceRepository>(finance);
      getIt.registerSingleton<OrdersRepository>(FakeOrdersRepository([order(1, 'HN-0001', 'Esha', total: 8000)]));
      await tester.pumpWidget(sheetHost());
      await tester.tap(find.text('open'));
      await tester.pumpAndSettle();

      await tester.enterText(find.byType(TextField), '9000');
      await tester.tap(find.widgetWithText(ElevatedButton, 'Record Payment'));
      await tester.pumpAndSettle();
      expect(find.textContaining('is still owed on this order'), findsOneWidget);
      expect(finance.payments, isEmpty);

      finance.error = Exception('Server said no');
      await tester.enterText(find.byType(TextField), '1000');
      await tester.tap(find.widgetWithText(ElevatedButton, 'Record Payment'));
      await tester.pumpAndSettle();
      expect(find.text('Could not record payment'), findsOneWidget);
      expect(find.widgetWithText(ElevatedButton, 'Record Payment'), findsOneWidget); // still open to retry
      await tester.pump(const Duration(seconds: 5));
    });

    testWidgets('says so when every order is paid', (tester) async {
      phoneView(tester);
      getIt.registerSingleton<FinanceRepository>(FakeFinanceRepository());
      getIt.registerSingleton<OrdersRepository>(FakeOrdersRepository([order(2, 'HN-0002', 'Settled', total: 5000, paid: 5000)]));
      await tester.pumpWidget(sheetHost());
      await tester.tap(find.text('open'));
      await tester.pumpAndSettle();
      expect(find.textContaining('fully paid'), findsOneWidget);
      expect(find.widgetWithText(ElevatedButton, 'Record Payment'), findsNothing);
    });
  });

  group('Weekly sales chart', () {
    Future<List<BarChartRodData>> pumpChart(WidgetTester tester, List<Map<String, dynamic>> week) async {
      phoneView(tester);
      getIt.registerSingleton<DashboardRepository>(FakeDashboardRepository(week));
      getIt.registerFactory<DashboardBloc>(() => DashboardBloc(repository: getIt<DashboardRepository>()));
      await tester.pumpWidget(app(const DashboardPage()));
      await tester.pumpAndSettle();
      final chart = tester.widget<BarChart>(find.byType(BarChart));
      return chart.data.barGroups.map((g) => g.barRods.single).toList();
    }

    List<Map<String, dynamic>> week(String key, List<double> values) =>
        [for (var i = 0; i < 7; i++) {'day': 'D$i', key: values[i], 'date': '2026-12-0${i + 1}'}];

    testWidgets('draws bars from the `sales` values the server sends', (tester) async {
      final rods = await pumpChart(tester, week('sales', [0, 0, 3000, 0, 0, 0, 21000]));
      final heights = rods.map((r) => r.toY).toList();
      expect(heights.last, 21000);
      expect(heights[2], 3000);
      expect(heights[0], lessThan(1000)); // empty days are only a small stub
      expect(find.textContaining('No sales booked'), findsNothing);
    });

    testWidgets('still works with the older `amount` key', (tester) async {
      final rods = await pumpChart(tester, week('amount', [0, 0, 0, 0, 0, 0, 7000]));
      expect(rods.last.toY, 7000);
    });

    testWidgets('an empty week says so instead of looking broken', (tester) async {
      await pumpChart(tester, week('sales', [0, 0, 0, 0, 0, 0, 0]));
      expect(find.textContaining('No sales booked'), findsOneWidget);
    });
  });
}
