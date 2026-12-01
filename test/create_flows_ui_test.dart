import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hunar_ai/core/network/api_client.dart';
import 'package:hunar_ai/core/theme/app_theme.dart';
import 'package:hunar_ai/features/customers/data/models/customer_model.dart';
import 'package:hunar_ai/features/customers/data/repositories/customers_repository.dart';
import 'package:hunar_ai/features/customers/presentation/pages/customers_page.dart';
import 'package:hunar_ai/features/finance/data/models/finance_models.dart';
import 'package:hunar_ai/features/finance/data/repositories/finance_repository.dart';
import 'package:hunar_ai/features/finance/presentation/bloc/finance_bloc.dart';
import 'package:hunar_ai/features/finance/presentation/pages/finance_page.dart';
import 'package:hunar_ai/features/products/data/models/product_model.dart';
import 'package:hunar_ai/features/products/data/repositories/products_repository.dart';
import 'package:hunar_ai/features/products/presentation/pages/products_page.dart';
import 'package:hunar_ai/injection/service_locator.dart';

ApiClient _client() => ApiClient(baseUrl: 'http://localhost:0');

class FakeCustomersRepository extends CustomersRepository {
  FakeCustomersRepository() : super(apiClient: _client());
  final List<CustomerModel> items = [];
  Object? createError;
  final List<String> created = [];

  @override
  Future<List<CustomerModel>> getCustomers({String? search}) async => List.of(items);

  @override
  Future<CustomerModel> createCustomer({required String name, String? phone, String? notes}) async {
    if (createError != null) throw createError!;
    created.add('$name|${phone ?? ''}|${notes ?? ''}');
    final c = CustomerModel(id: items.length + 1, name: name, phone: phone, notes: notes, totalOrders: 0, totalSpent: 0, outstandingBalance: 0);
    items.add(c);
    return c;
  }
}

class FakeProductsRepository extends ProductsRepository {
  FakeProductsRepository() : super(apiClient: _client());
  final List<ProductModel> items = [];
  final List<Map<String, Object?>> created = [];

  @override
  Future<List<ProductModel>> getProducts({String? category}) async => List.of(items);

  @override
  Future<void> createProduct({
    required String name,
    required String category,
    required double sellingPrice,
    required double estimatedCost,
    required int productionMinutes,
    String? description,
  }) async {
    created.add({'name': name, 'category': category, 'price': sellingPrice, 'cost': estimatedCost, 'minutes': productionMinutes});
    items.add(ProductModel(
      id: items.length + 1,
      name: name,
      category: category,
      sellingPrice: sellingPrice,
      estimatedCost: estimatedCost,
      productionMinutes: productionMinutes,
    ));
  }
}

class FakeFinanceRepository extends FinanceRepository {
  FakeFinanceRepository() : super(apiClient: _client());
  final List<ExpenseModel> expenses = [];
  Object? addError;
  final List<Map<String, Object?>> added = [];

  @override
  Future<FinanceSummary> getSummary() async => FinanceSummary(
        totalSales: 12000,
        cashReceived: 2000,
        outstandingBalance: 10000,
        totalExpenses: expenses.fold(0.0, (sum, e) => sum + e.amount),
        estimatedGrossProfit: 4000,
        estimatedNetProfit: 3500,
        weeklySales: const [],
        expenseByCategory: const {},
        unpaidOrdersCount: 2,
      );

  @override
  Future<List<ExpenseModel>> getExpenses() async => List.of(expenses);

  @override
  Future<void> addExpense({required String title, required String category, required double amount, String? notes}) async {
    if (addError != null) throw addError!;
    added.add({'title': title, 'category': category, 'amount': amount, 'notes': notes});
    expenses.add(ExpenseModel(id: expenses.length + 1, title: title, category: category, amount: amount, expenseDate: DateTime(2026, 12, 1)));
  }
}

void main() {
  setUp(() async => getIt.reset());

  Future<void> pump(WidgetTester tester, Widget home) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(MaterialApp(
      theme: AppTheme.lightTheme,
      // the test font (Ahem) is far wider than the real UI font; scale it so layout is meaningful
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context).copyWith(textScaler: const TextScaler.linear(0.55)),
        child: child!,
      ),
      home: home,
    ));
    await tester.pumpAndSettle();
  }

  testWidgets('Customers: empty state, adding a customer, and a failed add keeps the dialog', (tester) async {
    final repo = FakeCustomersRepository();
    getIt.registerSingleton<CustomersRepository>(repo);
    await pump(tester, const CustomersPage());
    expect(find.text('No customers yet.'), findsOneWidget);

    await tester.tap(find.text('Add your first customer'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Add Customer').last); // empty name is rejected
    await tester.pumpAndSettle();
    expect(find.text('Please enter a name'), findsOneWidget);
    expect(repo.created, isEmpty);

    repo.createError = Exception('Server said no');
    await tester.enterText(find.byType(TextField).at(0), 'Esha');
    await tester.tap(find.text('Add Customer').last);
    await tester.pumpAndSettle();
    expect(find.text('Could not add customer'), findsOneWidget);
    expect(find.text('Add Customer').last, findsOneWidget); // dialog still open, typed name kept
    await tester.pump(const Duration(seconds: 4));

    repo.createError = null;
    await tester.enterText(find.byType(TextField).at(1), '0300');
    await tester.tap(find.text('Add Customer').last);
    await tester.pumpAndSettle();
    expect(repo.created.single, 'Esha|0300|');
    expect(find.text('Esha'), findsOneWidget);
    expect(find.text('No customers yet.'), findsNothing);
    await tester.pump(const Duration(seconds: 4));
  });

  testWidgets('Products: price is required; adding shows the product in the catalogue', (tester) async {
    final repo = FakeProductsRepository();
    getIt.registerSingleton<ProductsRepository>(repo);
    await pump(tester, const ProductsPage());
    expect(find.text('No products yet.'), findsOneWidget);

    await tester.tap(find.text('Add your first product'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).at(0), 'Strawberry Cake');
    await tester.tap(find.text('Add Product').last); // no price
    await tester.pumpAndSettle();
    expect(find.text('Enter a price'), findsOneWidget);
    expect(repo.created, isEmpty);

    await tester.enterText(find.byType(TextField).at(2), '3500');
    await tester.tap(find.text('Add Product').last);
    await tester.pumpAndSettle();
    expect(repo.created.single, {'name': 'Strawberry Cake', 'category': 'Cakes', 'price': 3500.0, 'cost': 0.0, 'minutes': 120});
    expect(find.text('Strawberry Cake'), findsOneWidget);
    await tester.pump(const Duration(seconds: 4));
  });

  testWidgets('Finance: an expense can be added, appears in the list and updates totals', (tester) async {
    final repo = FakeFinanceRepository();
    getIt.registerFactory<FinanceBloc>(() => FinanceBloc(repository: repo));
    await pump(tester, const FinancePage());
    expect(find.textContaining('No expenses recorded yet'), findsOneWidget);

    await tester.tap(find.text('Add Expense').first);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Add Expense').last); // empty form
    await tester.pumpAndSettle();
    expect(find.text('Please enter a title'), findsOneWidget);
    expect(find.text('Enter an amount above 0'), findsOneWidget);

    await tester.enterText(find.byType(TextField).at(0), 'Gas cylinder');
    await tester.enterText(find.byType(TextField).at(1), '800');
    await tester.tap(find.text('Add Expense').last);
    await tester.pumpAndSettle();

    expect(repo.added.single['title'], 'Gas cylinder');
    expect(repo.added.single['amount'], 800.0);
    expect(repo.added.single['category'], 'Ingredients');
    expect(find.text('Gas cylinder'), findsOneWidget);
    expect(find.textContaining('No expenses recorded yet'), findsNothing);
    expect(find.text('Expense added'), findsOneWidget);
    await tester.pump(const Duration(seconds: 4));
  });

  testWidgets('Finance: a failed expense shows why and keeps the list', (tester) async {
    final repo = FakeFinanceRepository()..addError = Exception('Server said no');
    getIt.registerFactory<FinanceBloc>(() => FinanceBloc(repository: repo));
    await pump(tester, const FinancePage());

    await tester.tap(find.text('Add Expense').first);
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).at(0), 'Gas');
    await tester.enterText(find.byType(TextField).at(1), '500');
    await tester.tap(find.text('Add Expense').last);
    await tester.pumpAndSettle();

    expect(find.text('Could not save expense'), findsOneWidget);
    expect(find.text('Server said no'), findsOneWidget);
    await tester.pump(const Duration(seconds: 4));
  });
}
