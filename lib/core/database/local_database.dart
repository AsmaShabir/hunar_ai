import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';
import 'database_tables.dart';

/// The local database is an offline cache. Writing to it must never decide whether a server action
/// "worked" or hide data the server returned, so cache failures are logged and otherwise ignored.
Future<void> cacheQuietly(Future<void> Function() write) async {
  try {
    await write();
  } catch (e) {
    debugPrint('Local cache write skipped: $e');
  }
}

/// Reads from the cache; an unreadable cache behaves like an empty one.
Future<List<Map<String, dynamic>>> readCacheQuietly(Future<List<Map<String, dynamic>>> Function() read) async {
  try {
    return await read();
  } catch (e) {
    debugPrint('Local cache read skipped: $e');
    return [];
  }
}

class LocalDatabase {
  static final LocalDatabase instance = LocalDatabase._init();
  static Database? _database;

  LocalDatabase._init();

  Future<Database> get database async {
    if (_database != null) return _database!;
    _database = await _initDB('hunar_local.db');
    return _database!;
  }

  Future<Database> _initDB(String filePath) async {
    final dbPath = await getDatabasesPath();
    final path = p.join(dbPath, filePath);

    return await openDatabase(
      path,
      version: 2,
      onCreate: _createDB,
      onUpgrade: _upgradeDB,
    );
  }

  /// v2: the products and inventory caches gained `sync_status` (the repositories already write it, so
  /// databases created before this column existed rejected every cache write).
  Future<void> _upgradeDB(Database db, int oldVersion, int newVersion) async {
    if (oldVersion < 2) {
      for (final table in [DatabaseTables.products, DatabaseTables.inventory]) {
        try {
          await db.execute("ALTER TABLE $table ADD COLUMN sync_status TEXT DEFAULT 'synced'");
        } catch (e) {
          debugPrint('Migration: $table already has sync_status ($e)');
        }
      }
    }
  }

  Future<void> _createDB(Database db, int version) async {
    await db.execute(DatabaseTables.createOrdersTable);
    await db.execute(DatabaseTables.createCustomersTable);
    await db.execute(DatabaseTables.createProductsTable);
    await db.execute(DatabaseTables.createInventoryTable);
    await db.execute(DatabaseTables.createDashboardCacheTable);
    await db.execute(DatabaseTables.createSyncQueueTable);

    // Create helpful indices
    await db.execute('CREATE INDEX idx_orders_status ON ${DatabaseTables.orders} (status);');
    await db.execute('CREATE INDEX idx_orders_sync ON ${DatabaseTables.orders} (sync_status);');
    await db.execute('CREATE INDEX idx_sync_queue_status ON ${DatabaseTables.syncQueue} (sync_status);');
  }

  // ==========================================
  // ORDERS
  // ==========================================

  Future<List<Map<String, dynamic>>> getCachedOrders({String? statusFilter}) async {
    final db = await database;
    if (statusFilter != null && statusFilter != 'All') {
      return await db.query(
        DatabaseTables.orders,
        where: 'status = ?',
        whereArgs: [statusFilter],
        orderBy: 'deadline ASC',
      );
    }
    return await db.query(
      DatabaseTables.orders,
      orderBy: 'deadline ASC',
    );
  }

  Future<void> upsertOrder(Map<String, dynamic> orderRow) async {
    final db = await database;
    await db.insert(
      DatabaseTables.orders,
      orderRow,
      conflictAlgorithm: ConflictAlgorithm.replace,
    );
  }

  Future<void> syncServerOrders(List<Map<String, dynamic>> serverRows) async {
    final db = await database;
    await db.transaction((txn) async {
      await txn.delete(
        DatabaseTables.orders,
        where: "sync_status = 'synced'",
      );
      final batch = txn.batch();
      for (final row in serverRows) {
        batch.insert(
          DatabaseTables.orders,
          row,
          conflictAlgorithm: ConflictAlgorithm.replace,
        );
      }
      await batch.commit(noResult: true);
    });
  }

  Future<void> upsertOrdersBatch(List<Map<String, dynamic>> orderRows) async {
    final db = await database;
    final batch = db.batch();
    for (final row in orderRows) {
      batch.insert(
        DatabaseTables.orders,
        row,
        conflictAlgorithm: ConflictAlgorithm.replace,
      );
    }
    await batch.commit(noResult: true);
  }

  /// Saves an offline order draft AND its pending sync queue operation atomically.
  Future<void> saveOfflineOrderDraft({
    required Map<String, dynamic> orderRow,
    required Map<String, dynamic> syncOpRow,
  }) async {
    final db = await database;
    await db.transaction((txn) async {
      await txn.insert(
        DatabaseTables.orders,
        orderRow,
        conflictAlgorithm: ConflictAlgorithm.replace,
      );
      await txn.insert(
        DatabaseTables.syncQueue,
        syncOpRow,
        conflictAlgorithm: ConflictAlgorithm.replace,
      );
    });
  }

  Future<void> updateOrderStatusLocally(String orderId, String newStatus) async {
    final db = await database;
    await db.update(
      DatabaseTables.orders,
      {'status': newStatus, 'updated_at': DateTime.now().toUtc().toIso8601String()},
      where: 'id = ?',
      whereArgs: [orderId],
    );
  }

  // ==========================================
  // CUSTOMERS
  // ==========================================

  Future<List<Map<String, dynamic>>> getCachedCustomers() async {
    final db = await database;
    return await db.query(DatabaseTables.customers, orderBy: 'name ASC');
  }

  Future<void> upsertCustomersBatch(List<Map<String, dynamic>> customers) async {
    final db = await database;
    final batch = db.batch();
    for (final c in customers) {
      batch.insert(
        DatabaseTables.customers,
        c,
        conflictAlgorithm: ConflictAlgorithm.replace,
      );
    }
    await batch.commit(noResult: true);
  }

  // ==========================================
  // PRODUCTS
  // ==========================================

  Future<List<Map<String, dynamic>>> getCachedProducts() async {
    final db = await database;
    return await db.query(DatabaseTables.products, orderBy: 'name ASC');
  }

  Future<void> upsertProductsBatch(List<Map<String, dynamic>> products) async {
    final db = await database;
    final batch = db.batch();
    for (final p in products) {
      batch.insert(
        DatabaseTables.products,
        p,
        conflictAlgorithm: ConflictAlgorithm.replace,
      );
    }
    await batch.commit(noResult: true);
  }

  // ==========================================
  // INVENTORY
  // ==========================================

  Future<List<Map<String, dynamic>>> getCachedInventory() async {
    final db = await database;
    return await db.query(DatabaseTables.inventory, orderBy: 'name ASC');
  }

  Future<void> upsertInventoryBatch(List<Map<String, dynamic>> items) async {
    final db = await database;
    final batch = db.batch();
    for (final item in items) {
      batch.insert(
        DatabaseTables.inventory,
        item,
        conflictAlgorithm: ConflictAlgorithm.replace,
      );
    }
    await batch.commit(noResult: true);
  }

  // ==========================================
  // DASHBOARD CACHE
  // ==========================================

  Future<Map<String, dynamic>?> getDashboardCache(String key) async {
    final db = await database;
    final res = await db.query(
      DatabaseTables.dashboardCache,
      where: 'cache_key = ?',
      whereArgs: [key],
      limit: 1,
    );
    if (res.isNotEmpty) {
      final jsonStr = res.first['data_json'] as String;
      return jsonDecode(jsonStr) as Map<String, dynamic>;
    }
    return null;
  }

  Future<void> setDashboardCache(String key, Map<String, dynamic> data) async {
    final db = await database;
    await db.insert(
      DatabaseTables.dashboardCache,
      {
        'cache_key': key,
        'data_json': jsonEncode(data),
        'updated_at': DateTime.now().toUtc().toIso8601String(),
      },
      conflictAlgorithm: ConflictAlgorithm.replace,
    );
  }

  // ==========================================
  // SYNC QUEUE
  // ==========================================

  Future<List<Map<String, dynamic>>> getPendingSyncOperations() async {
    final db = await database;
    return await db.query(
      DatabaseTables.syncQueue,
      where: 'sync_status = ?',
      whereArgs: ['pending'],
      orderBy: 'created_at ASC',
    );
  }

  Future<int> getPendingSyncCount() async {
    final db = await database;
    final res = await db.rawQuery(
      'SELECT COUNT(*) as count FROM ${DatabaseTables.syncQueue} WHERE sync_status = ?',
      ['pending'],
    );
    return Sqflite.firstIntValue(res) ?? 0;
  }

  Future<void> markSyncOperationSuccess({
    required String operationId,
    required String entityId,
    String? serverId,
  }) async {
    final db = await database;
    await db.transaction((txn) async {
      await txn.update(
        DatabaseTables.syncQueue,
        {
          'sync_status': 'synced',
          'last_attempt_at': DateTime.now().toUtc().toIso8601String(),
        },
        where: 'operation_id = ?',
        whereArgs: [operationId],
      );

      // Also update order sync_status (and server id if provided)
      final updateMap = <String, dynamic>{
        'sync_status': 'synced',
        'updated_at': DateTime.now().toUtc().toIso8601String(),
      };
      if (serverId != null) {
        updateMap['id'] = serverId;
      }
      await txn.update(
        DatabaseTables.orders,
        updateMap,
        where: 'id = ?',
        whereArgs: [entityId],
      );
    });
  }

  Future<void> markSyncOperationFailed(String operationId, String error) async {
    final db = await database;
    await db.rawUpdate('''
      UPDATE ${DatabaseTables.syncQueue}
      SET sync_status = 'failed',
          retry_count = retry_count + 1,
          last_attempt_at = ?,
          last_error = ?
      WHERE operation_id = ?
    ''', [DateTime.now().toUtc().toIso8601String(), error, operationId]);
  }

  Future<void> clearAllData() async {
    final db = await database;
    await db.delete(DatabaseTables.orders);
    await db.delete(DatabaseTables.customers);
    await db.delete(DatabaseTables.products);
    await db.delete(DatabaseTables.inventory);
    await db.delete(DatabaseTables.dashboardCache);
    await db.delete(DatabaseTables.syncQueue);
  }

  Future<void> close() async {
    final db = _database;
    if (db != null) {
      await db.close();
      _database = null;
    }
  }
}
