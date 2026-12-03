import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hunar_ai/core/network/api_client.dart';
import 'package:hunar_ai/core/theme/app_theme.dart';
import 'package:hunar_ai/features/inventory/data/models/inventory_models.dart';
import 'package:hunar_ai/features/inventory/data/repositories/inventory_repository.dart';
import 'package:hunar_ai/features/inventory/presentation/bloc/inventory_bloc.dart';
import 'package:hunar_ai/features/inventory/presentation/pages/inventory_page.dart';
import 'package:hunar_ai/injection/service_locator.dart';

InventoryItemModel stock(int id, String name, double qty, {String unit = 'kg'}) => InventoryItemModel(
      id: id,
      name: name,
      unit: unit,
      quantity: qty,
      reservedQuantity: 0,
      costPerUnit: 100,
      lowStockThreshold: 2,
      availableUnreserved: qty,
      isLowStock: qty <= 2,
    );

class FakeInventoryRepository extends InventoryRepository {
  FakeInventoryRepository(this.items) : super(apiClient: ApiClient(baseUrl: 'http://localhost:0'));

  List<InventoryItemModel> items;
  Object? addError;
  final List<Map<String, Object>> added = [];
  final List<Map<String, Object>> adjustments = [];

  @override
  Future<List<InventoryItemModel>> getInventory({bool lowStockOnly = false}) async => List.of(items);

  @override
  Future<void> addInventoryItem({
    required String name,
    required String unit,
    required double quantity,
    required double costPerUnit,
    required double lowStockThreshold,
  }) async {
    if (addError != null) throw addError!;
    added.add({'name': name, 'unit': unit, 'quantity': quantity, 'cost': costPerUnit, 'threshold': lowStockThreshold});
    items = [...items, stock(items.length + 1, name, quantity, unit: unit)];
  }

  @override
  Future<void> adjustStock({
    required int itemId,
    required String movementType,
    required double quantity,
    String? reference,
  }) async {
    adjustments.add({'id': itemId, 'type': movementType, 'quantity': quantity});
    items = items.map((i) => i.id == itemId ? stock(i.id, i.name, i.quantity + quantity, unit: i.unit) : i).toList();
  }
}

void main() {
  setUp(() async => getIt.reset());

  Future<FakeInventoryRepository> pumpInventory(WidgetTester tester, List<InventoryItemModel> items) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);
    final repo = FakeInventoryRepository(items);
    getIt.registerFactory<InventoryBloc>(() => InventoryBloc(repository: repo));
    await tester.pumpWidget(MaterialApp(
      theme: AppTheme.lightTheme,
      // the test font (Ahem) is far wider than the real UI font; scale it so layout is meaningful
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context).copyWith(textScaler: const TextScaler.linear(0.55)),
        child: child!,
      ),
      home: const InventoryPage(),
    ));
    await tester.pumpAndSettle();
    return repo;
  }

  testWidgets('an empty inventory invites you to add the first item, and adding works', (tester) async {
    final repo = await pumpInventory(tester, []);
    expect(find.text('No inventory items yet.'), findsOneWidget);

    await tester.tap(find.text('Add your first item'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).at(0), 'Whipping cream');
    await tester.enterText(find.byType(TextField).at(1), '4');
    await tester.enterText(find.byType(TextField).at(2), 'litres');
    await tester.enterText(find.byType(TextField).at(3), '900');
    await tester.tap(find.text('Add Item').last);
    await tester.pumpAndSettle();

    expect(repo.added.single, {'name': 'Whipping cream', 'unit': 'litres', 'quantity': 4.0, 'cost': 900.0, 'threshold': 2.0});
    expect(find.text('Whipping cream'), findsOneWidget);
    expect(find.text('No inventory items yet.'), findsNothing);
    expect(find.text('Whipping cream added to your inventory.'), findsOneWidget);
    await tester.pump(const Duration(seconds: 4));
  });

  testWidgets('a negative quantity or cost is refused and nothing is added', (tester) async {
    final repo = await pumpInventory(tester, []);
    await tester.tap(find.text('Add your first item'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).at(0), 'Sugar');
    await tester.enterText(find.byType(TextField).at(1), '-5');
    await tester.enterText(find.byType(TextField).at(3), '-1');
    await tester.tap(find.text('Add Item').last);
    await tester.pumpAndSettle();

    expect(repo.added, isEmpty);
    expect(find.text('Enter 0 or more'), findsNWidgets(2));
  });

  testWidgets('adding stock to an item updates its quantity', (tester) async {
    final repo = await pumpInventory(tester, [stock(7, 'Flour', 1.0)]);
    expect(find.text('Low stock!'), findsOneWidget);

    await tester.tap(find.byIcon(Icons.add_circle_outline));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), '10');
    await tester.tap(find.text('Add Stock'));
    await tester.pumpAndSettle();

    expect(repo.adjustments.single, {'id': 7, 'type': 'PURCHASE', 'quantity': 10.0});
    expect(find.textContaining('In stock: 11.0'), findsOneWidget);
    expect(find.text('Low stock!'), findsNothing);
    await tester.pump(const Duration(seconds: 4));
  });

  testWidgets('a failed add tells the user and keeps the existing list', (tester) async {
    final repo = await pumpInventory(tester, [stock(1, 'Flour', 5.0)]);
    repo.addError = Exception('Server said no');

    await tester.tap(find.text('Add Item'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).at(0), 'Sugar');
    await tester.tap(find.text('Add Item').last);
    await tester.pumpAndSettle();

    expect(find.text('Could not update inventory'), findsOneWidget);
    expect(find.text('Server said no'), findsOneWidget);
    expect(find.text('Flour'), findsOneWidget);
    await tester.pump(const Duration(seconds: 4));
  });

  testWidgets('validation: a name is required and restock quantity must be positive', (tester) async {
    final repo = await pumpInventory(tester, [stock(1, 'Flour', 5.0)]);

    await tester.tap(find.text('Add Item'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Add Item').last);
    await tester.pumpAndSettle();
    expect(find.text('Please enter a name'), findsOneWidget);
    expect(repo.added, isEmpty);
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();

    await tester.tap(find.byIcon(Icons.add_circle_outline));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), '0');
    await tester.tap(find.text('Add Stock'));
    await tester.pumpAndSettle();
    expect(find.text('Enter a quantity above 0'), findsOneWidget);
    expect(repo.adjustments, isEmpty);
  });
}
