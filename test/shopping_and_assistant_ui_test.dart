import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hunar_ai/core/network/api_client.dart';
import 'package:hunar_ai/core/theme/app_theme.dart';
import 'package:hunar_ai/features/assistant/data/datasources/assistant_local_store.dart';
import 'package:hunar_ai/features/assistant/data/models/chat_message.dart';
import 'package:hunar_ai/features/assistant/data/repositories/assistant_repository.dart';
import 'package:hunar_ai/features/assistant/presentation/bloc/assistant_bloc.dart';
import 'package:hunar_ai/features/assistant/presentation/pages/assistant_page.dart';
import 'package:hunar_ai/features/inventory/data/models/inventory_models.dart';
import 'package:hunar_ai/features/inventory/data/repositories/inventory_repository.dart';
import 'package:hunar_ai/features/inventory/presentation/pages/shopping_list_page.dart';
import 'package:hunar_ai/injection/service_locator.dart';

// ---------------------------------------------------------------- fakes

ShoppingListItemModel item(int id, String name, {bool manual = false, double shortage = 2}) => ShoppingListItemModel(
      id: id,
      materialName: name,
      requiredQuantity: 3,
      availableQuantity: 1,
      shortageQuantity: shortage,
      unit: 'kg',
      estimatedCost: 400,
      isPurchased: false,
      isManual: manual,
    );

ShoppingListModel listOf(List<ShoppingListItemModel> items) =>
    ShoppingListModel(id: 1, name: 'Shopping List', status: 'Pending', createdAt: DateTime(2026, 12, 1), items: items);

class FakeInventoryRepository extends InventoryRepository {
  FakeInventoryRepository(this.items) : super(apiClient: ApiClient(baseUrl: 'http://localhost:0'));

  List<ShoppingListItemModel> items;
  int generateCalls = 0;
  Object? generateError;
  Object? addError;
  final List<String> added = [];

  @override
  Future<ShoppingListModel> generateShoppingList() async {
    generateCalls++;
    if (generateError != null) throw generateError!;
    return listOf(List.of(items));
  }

  @override
  Future<ShoppingListModel> addManualShoppingItem({
    required String name,
    required double quantity,
    required String unit,
    double cost = 0.0,
  }) async {
    if (addError != null) throw addError!;
    added.add(name);
    items = [...items, item(items.length + 1, name, manual: true, shortage: quantity)];
    return listOf(List.of(items));
  }

  @override
  Future<ShoppingListModel> removeManualShoppingItem(int itemId) async {
    items = items.where((i) => i.id != itemId).toList();
    return listOf(List.of(items));
  }
}

class ScriptedAssistantRepository extends AssistantRepository {
  ScriptedAssistantRepository() : super(apiClient: ApiClient(baseUrl: 'http://localhost:0'));

  final Map<String, ChatMessage> replies = {};
  Completer<ChatMessage>? hold;
  DateTime? approvedDeadline;

  @override
  Future<ChatHistory?> loadHistory(String uid) async => null;

  @override
  Future<void> saveHistory(String uid, ChatHistory history) async {}

  @override
  Future<ChatMessage> sendMessage({required String message, String? sessionId, String? imageBase64}) {
    if (hold != null && message != 'Assalam o Alaikum') return hold!.future;
    return Future.value(replies[message] ?? ChatMessage(sender: 'assistant', text: 'Assalam o Alaikum! How can I help?'));
  }

  @override
  Future<Map<String, dynamic>> approveAction(String actionId, {DateTime? deadline}) async {
    approvedDeadline = deadline;
    return {
      'status': 'success',
      'message': 'ok',
      'result': {'order_number': 'HN-0042', 'total': 4000.0},
    };
  }
}

// ---------------------------------------------------------------- shopping list

void main() {
  setUp(() async {
    await getIt.reset();
  });

  Future<FakeInventoryRepository> pumpShoppingList(WidgetTester tester, List<ShoppingListItemModel> items) async {
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final repo = FakeInventoryRepository(items);
    getIt.registerSingleton<InventoryRepository>(repo);
    await tester.pumpWidget(MaterialApp(theme: AppTheme.lightTheme, home: const ShoppingListPage()));
    await tester.pumpAndSettle();
    return repo;
  }

  final addToListButton = find.ancestor(
    of: find.text('Add Material to List'),
    matching: find.byWidgetPredicate((w) => w is ElevatedButton),
  );

  testWidgets('empty state: the Add Material button has padding on both sides', (tester) async {
    await pumpShoppingList(tester, []);
    expect(find.text('No materials currently in shopping list.'), findsOneWidget);

    final button = tester.getRect(addToListButton);
    expect(button.left, greaterThanOrEqualTo(20));
    expect(390 - button.right, greaterThanOrEqualTo(20));

    final hint = tester.getRect(find.textContaining('Items are added automatically'));
    expect(hint.left, greaterThanOrEqualTo(20));
    expect(390 - hint.right, greaterThanOrEqualTo(20));
  });

  testWidgets('adding a material shows it immediately and does not regenerate (and lose) the list', (tester) async {
    final repo = await pumpShoppingList(tester, []);
    expect(repo.generateCalls, 1);

    await tester.tap(find.widgetWithText(FloatingActionButton, 'Add Material'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).at(0), 'Gold Ribbon');
    await tester.tap(find.text('Add Item'));
    await tester.pumpAndSettle();

    expect(repo.added, ['Gold Ribbon']);
    expect(find.text('Gold Ribbon'), findsOneWidget);
    expect(find.text('Added by you'), findsOneWidget);
    expect(find.text('No materials currently in shopping list.'), findsNothing);
    expect(repo.generateCalls, 1); // no second regenerate that would drop the new item
    await tester.pump(const Duration(seconds: 4)); // let the snackbar finish
  });

  testWidgets('a failed add keeps the dialog open and tells the user why', (tester) async {
    final repo = await pumpShoppingList(tester, []);
    repo.addError = Exception('Server said no');

    await tester.tap(find.widgetWithText(FloatingActionButton, 'Add Material'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).at(0), 'Ribbon');
    await tester.tap(find.text('Add Item'));
    await tester.pumpAndSettle();

    expect(find.text('Add Shopping Item'), findsOneWidget); // typed values are not lost
    expect(find.text('Could not add item'), findsOneWidget);
    expect(find.text('Server said no'), findsOneWidget);
    await tester.pump(const Duration(seconds: 4));
  });

  testWidgets('an empty name is rejected without calling the server', (tester) async {
    final repo = await pumpShoppingList(tester, []);
    await tester.tap(find.widgetWithText(FloatingActionButton, 'Add Material'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Add Item'));
    await tester.pumpAndSettle();
    expect(find.text('Please enter a name'), findsOneWidget);
    expect(repo.added, isEmpty);
  });

  testWidgets('manual items can be removed; generated items have no delete button', (tester) async {
    await pumpShoppingList(tester, [item(1, 'Flour'), item(2, 'Ribbon', manual: true)]);
    expect(find.byIcon(Icons.delete_outline), findsOneWidget);
    await tester.tap(find.byIcon(Icons.delete_outline));
    await tester.pumpAndSettle();
    expect(find.text('Ribbon'), findsNothing);
    expect(find.text('Flour'), findsOneWidget);
  });

  testWidgets('a load failure shows a retry state, not the misleading empty state', (tester) async {
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final repo = FakeInventoryRepository([item(1, 'Flour')])..generateError = Exception('offline');
    getIt.registerSingleton<InventoryRepository>(repo);
    await tester.pumpWidget(MaterialApp(theme: AppTheme.lightTheme, home: const ShoppingListPage()));
    await tester.pumpAndSettle();
    expect(find.text("Couldn't load your shopping list."), findsOneWidget);
    expect(find.text('No materials currently in shopping list.'), findsNothing);

    repo.generateError = null;
    await tester.pump(const Duration(seconds: 4));
    await tester.tap(find.text('Try again'));
    await tester.pumpAndSettle();
    expect(find.text('Flour'), findsOneWidget);
  });

  // ---------------------------------------------------------------- assistant

  Future<(AssistantBloc, ScriptedAssistantRepository)> pumpAssistant(WidgetTester tester) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);
    final repo = ScriptedAssistantRepository();
    final bloc = AssistantBloc(repository: repo, currentUid: () => 'user_a', uidChanges: const Stream<String?>.empty());
    addTearDown(bloc.close);
    await tester.pumpWidget(MaterialApp(
      // The test font (Ahem) is far wider than the real UI font; scale it so layout assertions are meaningful
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context).copyWith(textScaler: const TextScaler.linear(0.55)),
        child: child!,
      ),
      home: BlocProvider<AssistantBloc>.value(value: bloc, child: const AssistantView()),
    ));
    await tester.pumpAndSettle();
    return (bloc, repo);
  }

  testWidgets('an information answer shows its card but never a confirm/save button', (tester) async {
    final (bloc, repo) = await pumpAssistant(tester);
    repo.replies['requirements?'] = ChatMessage(
      sender: 'assistant',
      text: 'You have 4 order(s) in your pipeline.',
      cardType: 'ShoppingListCard',
      cardData: {
        'estimated_total_cost': 2400,
        'items': [
          {'material_name': 'All-Purpose Flour', 'required_quantity': 1.5, 'shortage_quantity': 0, 'unit': 'kg'},
          {'material_name': 'Cocoa Powder', 'required_quantity': 3, 'shortage_quantity': 2, 'unit': 'kg'},
        ],
      },
    );
    bloc.add(SendAssistantMessage(text: 'requirements?'));
    await tester.pumpAndSettle();

    expect(find.text('You have 4 order(s) in your pipeline.'), findsOneWidget);
    expect(find.textContaining('All-Purpose Flour'), findsOneWidget);
    expect(find.text('In stock ✓'), findsOneWidget);
    expect(find.text('Buy 2 kg'), findsOneWidget);
    expect(find.text('Rs. 2,400'), findsOneWidget);
    expect(find.textContaining('null'), findsNothing);
    expect(find.text('Confirm & Save Order'), findsNothing);
    expect(find.text('Cancel / Decline Proposal'), findsNothing);
  });

  testWidgets('an order proposal shows the due date and a button that disappears after confirming', (tester) async {
    final (bloc, repo) = await pumpAssistant(tester);
    repo.replies['tuesday order, strawberry cake'] = ChatMessage(
      sender: 'assistant',
      text: 'I reviewed the order inquiry for 2 × Fresh Strawberry Cake.',
      cardType: 'OrderDraftCard',
      cardData: {
        'product_name': 'Fresh Strawberry Cake',
        'quantity': 2.0,
        'customer_name': 'Walk-in Customer',
        'customization': 'Standard',
        'total_price': 4000,
        'deadline': '2026-12-08T17:00:00+05:00',
      },
      pendingAction: ActionProposal(
        id: 'act_9',
        actionType: 'CREATE_ORDER',
        status: 'pending',
        summary: 's',
        payload: const {'deadline': '2026-12-08T17:00:00+05:00'},
      ),
    );
    bloc.add(SendAssistantMessage(text: 'tuesday order, strawberry cake'));
    await tester.pumpAndSettle();

    expect(find.text('Fresh Strawberry Cake'), findsOneWidget);
    expect(find.text('Due'), findsOneWidget);
    expect(find.text('Confirm & Save Order'), findsOneWidget);

    await tester.tap(find.text('Confirm & Save Order'));
    await tester.pumpAndSettle();
    expect(find.text('Confirm & Save Order'), findsNothing);
    expect(find.textContaining('HN-0042'), findsOneWidget);
  });

  testWidgets('the thinking indicator is visible while waiting for a reply', (tester) async {
    final (bloc, repo) = await pumpAssistant(tester);
    repo.hold = Completer<ChatMessage>();
    bloc.add(SendAssistantMessage(text: 'slow one'));
    await tester.pump(const Duration(milliseconds: 50));
    expect(find.text('Hunar is thinking...'), findsOneWidget);

    repo.hold!.complete(ChatMessage(sender: 'assistant', text: 'done thinking'));
    await tester.pumpAndSettle();
    expect(find.text('Hunar is thinking...'), findsNothing);
    expect(find.text('done thinking'), findsOneWidget);
  });

  ChatMessage undatedProposal() => ChatMessage(
        sender: 'assistant',
        text: 'I reviewed the order inquiry for 2 × Fresh Strawberry Cake for Asma.',
        cardType: 'OrderDraftCard',
        cardData: {
          'product_name': 'Fresh Strawberry Cake',
          'quantity': 2.0,
          'customer_name': 'Asma',
          'customization': 'Standard',
          'total_price': 4000,
          'deadline': null,
        },
        pendingAction: ActionProposal(
          id: 'act_7',
          actionType: 'CREATE_ORDER',
          status: 'pending',
          summary: 's',
          payload: const {'deadline': null},
        ),
      );

  final confirmButton = find.ancestor(
    of: find.text('Confirm & Save Order'),
    matching: find.byWidgetPredicate((w) => w is ElevatedButton),
  );

  testWidgets('an order without a stated day/time shows Not set and cannot be confirmed until one is chosen', (tester) async {
    final (bloc, repo) = await pumpAssistant(tester);
    repo.replies['strawberry cake 2 pounds'] = undatedProposal();
    bloc.add(SendAssistantMessage(text: 'strawberry cake 2 pounds'));
    await tester.pumpAndSettle();

    expect(find.text('Not set'), findsOneWidget);
    expect(find.text('Set date & time'), findsOneWidget);
    expect(tester.widget<ElevatedButton>(confirmButton).onPressed, isNull);
    expect(find.text('Set the due date & time above to confirm.'), findsOneWidget);

    // Choose a date and time with the real pickers
    await tester.tap(find.text('Set date & time'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('OK')); // date dialog, pre-selected suggestion
    await tester.pumpAndSettle();
    await tester.tap(find.text('OK')); // time dialog
    await tester.pumpAndSettle();

    expect(find.text('Not set'), findsNothing);
    expect(find.text('Change'), findsOneWidget);
    expect(tester.widget<ElevatedButton>(confirmButton).onPressed, isNotNull);

    await tester.tap(confirmButton);
    await tester.pumpAndSettle();
    expect(repo.approvedDeadline, isNotNull);
    // the picker's default time (17:00), chosen by the owner; sent as UTC so compare in local time
    expect(repo.approvedDeadline!.toLocal().hour, 17);
    expect(find.text('Confirm & Save Order'), findsNothing);
  });

  testWidgets('cancelling the picker leaves the order without a due date', (tester) async {
    final (bloc, repo) = await pumpAssistant(tester);
    repo.replies['x'] = undatedProposal();
    bloc.add(SendAssistantMessage(text: 'x'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Set date & time'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    expect(find.text('Not set'), findsOneWidget);
    expect(tester.widget<ElevatedButton>(confirmButton).onPressed, isNull);
  });

  testWidgets('the assistant input field has no clashing outline or fill', (tester) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);
    final repo = ScriptedAssistantRepository();
    final bloc = AssistantBloc(repository: repo, currentUid: () => 'user_a', uidChanges: const Stream<String?>.empty());
    addTearDown(bloc.close);
    await tester.pumpWidget(MaterialApp(
      theme: AppTheme.lightTheme, // the real theme is what used to add the white fill + outline
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context).copyWith(textScaler: const TextScaler.linear(0.55)),
        child: child!,
      ),
      home: BlocProvider<AssistantBloc>.value(value: bloc, child: const AssistantView()),
    ));
    await tester.pumpAndSettle();

    final field = tester.widget<TextField>(find.byType(TextField));
    final decoration = field.decoration!;
    expect(decoration.filled, isFalse);
    expect(decoration.enabledBorder, InputBorder.none);
    expect(decoration.focusedBorder, InputBorder.none);
  });
}
