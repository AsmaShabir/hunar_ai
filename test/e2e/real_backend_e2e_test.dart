// End-to-end check of the app's data layer against the REAL backend (FastAPI, in-memory Firestore stand-in)
// over real HTTP, with real SQLite. It is skipped unless HUNAR_E2E=1, because it starts the Python server:
//
//   HUNAR_E2E=1 flutter test test/e2e/real_backend_e2e_test.dart
//
import 'dart:io';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hunar_ai/core/database/local_database.dart';
import 'package:hunar_ai/core/network/api_client.dart';
import 'package:hunar_ai/features/assistant/data/repositories/assistant_repository.dart';
import 'package:hunar_ai/features/customers/data/repositories/customers_repository.dart';
import 'package:hunar_ai/features/dashboard/data/repositories/dashboard_repository.dart';
import 'package:hunar_ai/features/finance/data/repositories/finance_repository.dart';
import 'package:hunar_ai/features/inventory/data/repositories/inventory_repository.dart';
import 'package:hunar_ai/features/orders/data/repositories/orders_repository.dart';
import 'package:hunar_ai/features/products/data/repositories/products_repository.dart';
import '../support/sqlite_test_support.dart';

const int port = 8765;
final bool enabled = Platform.environment['HUNAR_E2E'] == '1';

Process? server;

Future<void> startServer() async {
  final root = Directory.current.path;
  server = await Process.start(
    '$root/backend/venv/bin/python',
    ['-m', 'uvicorn', 'app.main:app', '--port', '$port', '--log-level', 'warning'],
    workingDirectory: '$root/backend',
    environment: {
      'HUNAR_TEST_MOCK_FIRESTORE': '1', // never touch the real Firestore
      'APP_ENV': 'development',
      'GOOGLE_API_KEY': '',
    },
  );
  server!.stdout.drain();
  server!.stderr.drain();
  final client = HttpClient();
  for (var i = 0; i < 60; i++) {
    try {
      final req = await client.getUrl(Uri.parse('http://127.0.0.1:$port/health'));
      final res = await req.close();
      await res.drain();
      if (res.statusCode == 200) return;
    } catch (_) {}
    await Future<void>.delayed(const Duration(milliseconds: 500));
  }
  throw StateError('backend did not start');
}

String detailOf(Object e) => (e is DioException && e.response?.data is Map) ? '${e.response!.data['detail']}' : '$e';

void main() {
  late ApiClient api;

  setUpAll(() async {
    if (!enabled) return;
    await useFreshSqlite();
    await startServer();
    api = ApiClient(baseUrl: 'http://127.0.0.1:$port');
  });

  tearDownAll(() async {
    server?.kill();
    await LocalDatabase.instance.close();
  });

  test('a brand-new owner can run the whole business through the app', () async {
    final orders = OrdersRepository(apiClient: api);
    final customers = CustomersRepository(apiClient: api);
    final products = ProductsRepository(apiClient: api);
    final inventory = InventoryRepository(apiClient: api);
    final finance = FinanceRepository(apiClient: api);
    final dashboard = DashboardRepository(apiClient: api);
    final assistant = AssistantRepository(apiClient: api);

    // --- empty account: every screen's data loads without error
    expect((await dashboard.getDashboardData()).monthlyRevenue, 0);
    expect(await orders.getOrders(), isEmpty);
    expect(await customers.getCustomers(), isEmpty);
    expect(await products.getProducts(), isEmpty);
    expect(await inventory.getInventory(), isEmpty);
    expect((await finance.getSummary()).totalSales, 0);
    expect(await finance.getExpenses(), isEmpty);

    // --- inventory: the screenshot scenario (add an item, then reload) now works and is cached
    await inventory.addInventoryItem(name: 'Flour', unit: 'kg', quantity: 1, costPerUnit: 300, lowStockThreshold: 10);
    final stock = await inventory.getInventory();
    expect(stock.single.name, 'Flour');
    expect(stock.single.isLowStock, isTrue);
    expect((await LocalDatabase.instance.getCachedInventory()).single['name'], 'Flour');
    await inventory.adjustStock(itemId: stock.single.id, movementType: 'PURCHASE', quantity: 24);
    expect((await inventory.getInventory()).single.quantity, 25);

    // --- customers and products
    await customers.createCustomer(name: 'Ayesha Tariq', phone: '0300-1234567');
    await products.createProduct(name: 'Chocolate Cake', category: 'Cakes', sellingPrice: 4500, estimatedCost: 2200, productionMinutes: 180);
    expect((await products.getProducts()).single.name, 'Chocolate Cake');

    // --- the assistant, with the exact message from the screenshots
    final reply = await assistant.sendMessage(
      message: 'create an order . customer name is Esha . frozen themed cake , 3 pounds . price is 8 thousand',
    );
    final proposal = reply.pendingAction!;
    expect(proposal.actionType, 'CREATE_ORDER');
    expect(proposal.payload['customer_name'], 'Esha');          // not "Name", and not "Ayesha Tariq"
    expect(proposal.payload['customer_id'], isNull);
    expect(proposal.payload['product_name'], 'Frozen Themed Cake');
    expect(proposal.payload['total_price'], 8000);              // the price that was typed
    expect(proposal.payload['deadline'], isNull);               // no day/time given: nothing invented
    expect(reply.text, contains('Rs. 8,000'));

    // confirming without a due date is refused; with one it is saved
    await expectLater(assistant.approveAction(proposal.id), throwsA(predicate<Object>((e) => detailOf(e).contains('due date and time'))));
    final due = DateTime.now().add(const Duration(hours: 3));
    await assistant.approveAction(proposal.id, deadline: due);
    final saved = (await orders.getOrders()).single;
    expect(saved.customerName, 'Esha');
    expect(saved.totalAmount, 8000);
    expect(saved.deadline.difference(due).inSeconds.abs(), lessThan(2));
    final names = (await customers.getCustomers()).map((c) => c.name).toList()..sort();
    expect(names, ['Ayesha Tariq', 'Esha']);                    // Esha was not merged into Ayesha

    // a read-only question never produces a confirm button
    final question = await assistant.sendMessage(message: 'how many orders are in pipeline and what are the requirements?');
    expect(question.pendingAction, isNull);
    expect(question.text, contains('1 order(s) in your pipeline'));

    // --- order lifecycle and money
    expect((await orders.updateOrderStatus(saved.id, 'In Progress')).status, 'In Progress');
    await finance.recordPayment(orderId: saved.id, amount: 2000, method: 'Cash');   // an order created by the assistant
    final paid = await orders.getOrderById(saved.id);
    expect((paid.paidAmount, paid.remainingBalance), (2000, 6000));
    await expectLater(finance.recordPayment(orderId: saved.id, amount: 99999, method: 'Cash'), throwsA(isA<DioException>()));

    // --- a manual order for the same customer reuses the customer record
    await orders.createOrder(
      customerName: 'Esha',
      deadline: DateTime.now().add(const Duration(hours: 4)),
      items: [{'product_id': null, 'quantity': 1.0, 'unit_price': 3000.0, 'estimated_unit_cost': 1500.0}],
    );
    expect((await customers.getCustomers()).where((c) => c.name == 'Esha'), hasLength(1));
    expect(await LocalDatabase.instance.getPendingSyncCount(), 0);                  // nothing was queued as "offline"

    // --- expenses, shopping list, dashboard, finance
    await finance.addExpense(title: 'Gas cylinder', category: 'Utilities', amount: 800);
    expect((await finance.getExpenses()).single.title, 'Gas cylinder');
    await inventory.generateShoppingList();
    final withManual = await inventory.addManualShoppingItem(name: 'Whipping cream', quantity: 1, unit: 'kg', cost: 1000);
    expect(withManual.items.where((i) => i.isManual).map((i) => i.materialName), ['Whipping cream']);
    expect((await inventory.generateShoppingList()).items.any((i) => i.materialName == 'Whipping cream'), isTrue); // survives a refresh
    expect((await inventory.removeManualShoppingItem(withManual.items.firstWhere((i) => i.isManual).id)).items.any((i) => i.isManual), isFalse);

    final summary = await finance.getSummary();
    expect(summary.totalSales, 11000);
    expect(summary.cashReceived, 2000);
    expect(summary.outstandingBalance, 9000);
    expect(summary.totalExpenses, 800);

    final dash = await dashboard.getDashboardData();
    expect(dash.monthlyRevenue, 11000);
    expect(dash.monthlyProfit, greaterThan(0));
    expect(dash.weeklySales, hasLength(7));
    final today = dash.weeklySales.last;
    expect((today['sales'] as num).toDouble(), 11000);          // the chart gets real numbers

    // --- offline: everything read above is still available from the local cache
    api.dio.options.baseUrl = 'http://127.0.0.1:1'; // nothing listens here
    expect((await orders.getOrders()), hasLength(2));
    expect((await customers.getCustomers()), hasLength(2));
    expect((await inventory.getInventory()).single.name, 'Flour');
    expect((await dashboard.getDashboardData()).monthlyRevenue, 11000);
  }, skip: enabled ? false : 'set HUNAR_E2E=1 to run (starts the Python backend)', timeout: const Timeout(Duration(minutes: 3)));
}
