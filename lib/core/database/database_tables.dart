class DatabaseTables {
  static const String orders = 'orders';
  static const String customers = 'customers';
  static const String products = 'products';
  static const String inventory = 'inventory';
  static const String dashboardCache = 'dashboard_cache';
  static const String syncQueue = 'sync_queue';

  static const String createOrdersTable = '''
    CREATE TABLE $orders (
      id TEXT PRIMARY KEY,
      order_number TEXT,
      customer_id INTEGER,
      customer_name TEXT,
      customer_phone TEXT,
      deadline TEXT,
      status TEXT,
      total_amount REAL,
      cost_estimate REAL,
      customization TEXT,
      delivery_method TEXT,
      notes TEXT,
      paid_amount REAL,
      remaining_balance REAL,
      payment_status TEXT,
      sync_status TEXT DEFAULT 'synced',
      items_json TEXT,
      payments_json TEXT,
      created_at TEXT,
      updated_at TEXT
    )
  ''';

  static const String createCustomersTable = '''
    CREATE TABLE $customers (
      id TEXT PRIMARY KEY,
      name TEXT NOT NULL,
      phone TEXT,
      notes TEXT,
      total_orders INTEGER DEFAULT 0,
      total_spent REAL DEFAULT 0.0,
      outstanding_balance REAL DEFAULT 0.0,
      sync_status TEXT DEFAULT 'synced',
      updated_at TEXT
    )
  ''';

  static const String createProductsTable = '''
    CREATE TABLE $products (
      id TEXT PRIMARY KEY,
      name TEXT NOT NULL,
      category TEXT,
      description TEXT,
      selling_price REAL,
      estimated_cost REAL,
      production_minutes INTEGER,
      materials_json TEXT,
      sync_status TEXT DEFAULT 'synced',
      updated_at TEXT
    )
  ''';

  static const String createInventoryTable = '''
    CREATE TABLE $inventory (
      id TEXT PRIMARY KEY,
      name TEXT NOT NULL,
      unit TEXT,
      quantity REAL,
      reserved_quantity REAL,
      cost_per_unit REAL,
      low_stock_threshold REAL,
      available_unreserved REAL,
      sync_status TEXT DEFAULT 'synced',
      updated_at TEXT
    )
  ''';

  static const String createDashboardCacheTable = '''
    CREATE TABLE $dashboardCache (
      cache_key TEXT PRIMARY KEY,
      data_json TEXT NOT NULL,
      updated_at TEXT NOT NULL
    )
  ''';

  static const String createSyncQueueTable = '''
    CREATE TABLE $syncQueue (
      operation_id TEXT PRIMARY KEY,
      entity_id TEXT NOT NULL,
      entity_type TEXT NOT NULL,
      operation_type TEXT NOT NULL,
      user_id TEXT,
      business_id TEXT,
      payload_json TEXT NOT NULL,
      sync_status TEXT DEFAULT 'pending',
      retry_count INTEGER DEFAULT 0,
      created_at TEXT NOT NULL,
      last_attempt_at TEXT,
      last_error TEXT
    )
  ''';
}
