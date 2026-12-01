import 'package:flutter_test/flutter_test.dart';
import 'package:hunar_ai/core/database/local_database.dart';
import 'package:hunar_ai/features/customers/data/repositories/customers_repository.dart';
import 'package:hunar_ai/features/dashboard/data/repositories/dashboard_repository.dart';
import 'package:hunar_ai/features/inventory/data/repositories/inventory_repository.dart';
import 'package:hunar_ai/features/orders/data/repositories/orders_repository.dart';
import 'package:hunar_ai/features/products/data/repositories/products_repository.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'support/sqlite_test_support.dart';

Map<String, dynamic> inventoryJson(int id, String name, double qty) => {
      'id': id, 'name': name, 'unit': 'kg', 'quantity': qty, 'reserved_quantity': 0.0, 'cost_per_unit': 300.0,
      'low_stock_threshold': 10.0, 'available_unreserved': qty, 'is_low_stock': qty <= 10.0, 'updated_at': '2026-12-01T10:47:50Z',
    };

Map<String, dynamic> orderJson(int id, String number, String customer) => {
      'id': id, 'order_number': number, 'customer_id': 1, 'customer_name': customer, 'customer_phone': null,
      'deadline': '2026-12-05T17:00:00+05:00', 'status': 'Confirmed', 'subtotal': 8000.0, 'total_amount': 8000.0,
      'cost_estimate': 4800.0, 'customization': 'Frozen theme', 'delivery_method': 'Pickup', 'notes': null,
      'items': [{'id': 1, 'product_id': null, 'product_name': 'Frozen Themed Cake', 'quantity': 3.0, 'unit_price': 2666.67, 'estimated_unit_cost': 1600.0, 'notes': null}],
      'payments': [], 'tasks': [], 'paid_amount': 0.0, 'remaining_balance': 8000.0, 'payment_status': 'Unpaid',
      'created_at': '2026-12-01T10:00:00+00:00', 'sync_status': 'synced',
    };

void main() {
  late StubAdapter http;

  setUp(() async {
    await useFreshSqlite();
    http = StubAdapter();
  });

  tearDown(() async => LocalDatabase.instance.close());

  group('the exact failure from the app: server data must reach the screen and be cached', () {
    test('inventory: add an item, then reload the list', () async {
      final items = [inventoryJson(1, 'Flour', 1.0)];
      http.on('GET', '/inventory', (_) => items);
      http.on('POST', '/inventory', (_) => inventoryJson(1, 'Flour', 1.0));
      final repo = InventoryRepository(apiClient: stubbedClient(http));

      await repo.addInventoryItem(name: 'Flour', unit: 'kg', quantity: 1, costPerUnit: 300, lowStockThreshold: 10);
      final list = await repo.getInventory();
      expect(list.single.name, 'Flour');
      expect(list.single.isLowStock, isTrue);

      // and the offline copy was written, so it is available without a connection
      http.offline = true;
      final offline = await repo.getInventory();
      expect(offline.single.name, 'Flour');
      expect(offline.single.isLowStock, isTrue, reason: 'offline view must still flag low stock');
    });

    test('products: the catalogue loads and is cached', () async {
      http.on('GET', '/products', (_) => [
            {'id': 1, 'name': 'Chocolate Cake', 'category': 'Cakes', 'description': 'd', 'selling_price': 4500.0, 'estimated_cost': 2200.0, 'production_minutes': 180, 'materials': []},
          ]);
      final repo = ProductsRepository(apiClient: stubbedClient(http));
      expect((await repo.getProducts()).single.name, 'Chocolate Cake');
      http.offline = true;
      expect((await repo.getProducts()).single.name, 'Chocolate Cake');
    });

    test('customers: create then list', () async {
      final created = {'id': 1, 'name': 'Esha', 'phone_optional': '0300', 'notes': null, 'total_orders': 0, 'total_spent': 0.0, 'outstanding_balance': 0.0};
      http.on('POST', '/customers', (_) => created);
      http.on('GET', '/customers', (_) => [created]);
      final repo = CustomersRepository(apiClient: stubbedClient(http));
      expect((await repo.createCustomer(name: 'Esha', phone: '0300')).name, 'Esha');
      expect((await repo.getCustomers()).single.name, 'Esha');
      http.offline = true;
      expect((await repo.getCustomers()).single.name, 'Esha');
    });

    test('orders: list, detail and status change', () async {
      http.on('GET', '/orders', (_) => [orderJson(7, 'HN-0001', 'Esha')]);
      http.on('GET', '/orders/7', (_) => orderJson(7, 'HN-0001', 'Esha'));
      http.on('POST', '/orders/7/status', (_) => {...orderJson(7, 'HN-0001', 'Esha'), 'status': 'In Progress'});
      final repo = OrdersRepository(apiClient: stubbedClient(http));
      expect((await repo.getOrders()).single.customerName, 'Esha');
      expect((await repo.getOrderById(7)).orderNumber, 'HN-0001');
      expect((await repo.updateOrderStatus(7, 'In Progress')).status, 'In Progress');
      http.offline = true;
      expect((await repo.getOrders()).single.customerName, 'Esha');
    });

    test('dashboard: loads and is cached', () async {
      http.on('GET', '/business/dashboard', (_) => {
            'business_name': 'Jhumka shop', 'owner_name': 'Eman', 'currency': 'PKR', 'monthly_revenue': 21000.0, 'monthly_profit': 8000.0,
            'revenue_growth_pct': 0.0, 'today_orders_count': 0, 'pending_orders_count': 4, 'unpaid_amount': 21000.0, 'low_stock_count': 1,
            'weekly_sales': [{'day': 'Tue', 'amount': 21000.0, 'date': '2026-12-01'}], 'hunar_briefing': 'hi', 'upcoming_priorities': [],
          });
      final repo = DashboardRepository(apiClient: stubbedClient(http));
      expect((await repo.getDashboardData()).monthlyRevenue, 21000.0);
      http.offline = true;
      expect((await repo.getDashboardData()).monthlyRevenue, 21000.0);
    });
  });

  group('a broken cache must never change what the user sees or create duplicates', () {
    test('creating an order is not repeated as an offline draft when only the cache write fails', () async {
      http.on('POST', '/orders', (_) => orderJson(9, 'HN-0002', 'Esha'));
      final repo = OrdersRepository(apiClient: stubbedClient(http));
      final db = await LocalDatabase.instance.database;
      await db.execute('DROP TABLE orders'); // simulate a damaged/mismatched local cache

      final order = await repo.createOrder(
        customerName: 'Esha',
        deadline: DateTime(2026, 12, 5, 17),
        items: [{'product_id': null, 'quantity': 3.0, 'unit_price': 2666.67}],
      );
      expect(order.orderNumber, 'HN-0002'); // the server's order, not a local draft
      expect(order.syncStatus, isNot('pending_sync'));
      expect(await LocalDatabase.instance.getPendingSyncCount(), 0, reason: 'nothing may be queued: the server already has the order');
    });

    test('a failing cache does not turn a successful inventory load into an error', () async {
      http.on('GET', '/inventory', (_) => [inventoryJson(1, 'Flour', 25.0)]);
      final repo = InventoryRepository(apiClient: stubbedClient(http));
      final db = await LocalDatabase.instance.database;
      await db.execute('DROP TABLE inventory');
      expect((await repo.getInventory()).single.name, 'Flour');
    });
  });

  group('upgrading an app that already has an older local database', () {
    test('tables created by the previous schema gain the missing column', () async {
      final dir = await useFreshSqlite();
      final old = await databaseFactoryFfi.openDatabase('$dir/hunar_local.db', options: OpenDatabaseOptions(
        version: 1,
        onCreate: (db, v) async {
          await db.execute('CREATE TABLE inventory (id TEXT PRIMARY KEY, name TEXT NOT NULL, unit TEXT, quantity REAL, reserved_quantity REAL, cost_per_unit REAL, low_stock_threshold REAL, available_unreserved REAL, updated_at TEXT)');
          await db.execute('CREATE TABLE products (id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT, description TEXT, selling_price REAL, estimated_cost REAL, production_minutes INTEGER, materials_json TEXT, updated_at TEXT)');
          await db.execute("CREATE TABLE orders (id TEXT PRIMARY KEY, order_number TEXT, customer_id INTEGER, customer_name TEXT, customer_phone TEXT, deadline TEXT, status TEXT, total_amount REAL, cost_estimate REAL, customization TEXT, delivery_method TEXT, notes TEXT, paid_amount REAL, remaining_balance REAL, payment_status TEXT, sync_status TEXT DEFAULT 'synced', items_json TEXT, payments_json TEXT, created_at TEXT, updated_at TEXT)");
          await db.execute("CREATE TABLE customers (id TEXT PRIMARY KEY, name TEXT NOT NULL, phone TEXT, notes TEXT, total_orders INTEGER DEFAULT 0, total_spent REAL DEFAULT 0.0, outstanding_balance REAL DEFAULT 0.0, sync_status TEXT DEFAULT 'synced', updated_at TEXT)");
          await db.execute('CREATE TABLE dashboard_cache (cache_key TEXT PRIMARY KEY, data_json TEXT NOT NULL, updated_at TEXT NOT NULL)');
          await db.execute("CREATE TABLE sync_queue (operation_id TEXT PRIMARY KEY, entity_id TEXT NOT NULL, entity_type TEXT NOT NULL, operation_type TEXT NOT NULL, user_id TEXT, business_id TEXT, payload_json TEXT NOT NULL, sync_status TEXT DEFAULT 'pending', retry_count INTEGER DEFAULT 0, created_at TEXT NOT NULL, last_attempt_at TEXT, last_error TEXT)");
          await db.insert('inventory', {'id': '5', 'name': 'Old row', 'unit': 'kg', 'quantity': 3.0});
        },
      ));
      await old.close();

      // opening through the app's database class migrates it in place and keeps existing rows
      http.on('GET', '/inventory', (_) => [inventoryJson(1, 'Flour', 25.0)]);
      http.on('GET', '/products', (_) => [
            {'id': 1, 'name': 'Cake', 'category': 'Cakes', 'selling_price': 100.0, 'estimated_cost': 50.0, 'production_minutes': 60, 'materials': []},
          ]);
      expect((await InventoryRepository(apiClient: stubbedClient(http)).getInventory()).single.name, 'Flour');
      expect((await ProductsRepository(apiClient: stubbedClient(http)).getProducts()).single.name, 'Cake');
      http.offline = true;
      final cachedNames = (await InventoryRepository(apiClient: stubbedClient(http)).getInventory()).map((i) => i.name);
      expect(cachedNames, containsAll(['Old row', 'Flour']));
    });
  });
}
