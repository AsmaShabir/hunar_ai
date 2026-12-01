import '../../../../core/network/api_client.dart';
import '../../../../core/network/api_endpoints.dart';
import '../../../../core/database/local_database.dart';
import '../models/inventory_models.dart';

class InventoryRepository {
  final ApiClient apiClient;
  final LocalDatabase localDb = LocalDatabase.instance;

  InventoryRepository({required this.apiClient});

  Future<List<InventoryItemModel>> getInventory({bool lowStockOnly = false}) async {
    // 1. What is cached locally (an unreadable cache counts as empty)
    final cached = await readCacheQuietly(localDb.getCachedInventory);
    List<InventoryItemModel> localList = cached.map((r) => InventoryItemModel.fromJson(r)).toList();
    if (lowStockOnly) {
      localList = localList.where((i) => i.isLowStock).toList();
    }

    // 2. Fetch the latest from the server; fall back to the cache only when that fails
    final List<Map<String, dynamic>> serverList;
    try {
      final response = await apiClient.get(
        ApiEndpoints.inventory,
        queryParameters: {'low_stock_only': lowStockOnly},
      );
      serverList = (response.data as List).map((e) => Map<String, dynamic>.from(e)).toList();
    } catch (_) {
      if (localList.isNotEmpty) {
        return localList;
      }
      rethrow;
    }

    // 3. Refresh the cache; this can never fail the load
    final rowsToCache = serverList.map((i) {
      return {
        'id': i['id']?.toString() ?? '',
        'name': i['name'] ?? '',
        'unit': i['unit'] ?? 'kg',
        'quantity': (i['quantity'] as num?)?.toDouble() ?? 0.0,
        'reserved_quantity': (i['reserved_quantity'] as num?)?.toDouble() ?? 0.0,
        'cost_per_unit': (i['cost_per_unit'] as num?)?.toDouble() ?? 0.0,
        'low_stock_threshold': (i['low_stock_threshold'] as num?)?.toDouble() ?? 0.0,
        'available_unreserved': (i['available_unreserved'] as num?)?.toDouble() ?? 0.0,
        'sync_status': 'synced',
        'updated_at': i['updated_at'] ?? DateTime.now().toUtc().toIso8601String(),
      };
    }).toList();
    await cacheQuietly(() => localDb.upsertInventoryBatch(rowsToCache));
    return serverList.map((e) => InventoryItemModel.fromJson(e)).toList();
  }

  Future<void> addInventoryItem({
    required String name,
    required String unit,
    required double quantity,
    required double costPerUnit,
    required double lowStockThreshold,
  }) async {
    await apiClient.post(
      ApiEndpoints.inventory,
      data: {
        'name': name,
        'unit': unit,
        'quantity': quantity,
        'cost_per_unit': costPerUnit,
        'low_stock_threshold': lowStockThreshold,
      },
    );
  }

  Future<ShoppingListModel> generateShoppingList() async {
    final response = await apiClient.post(ApiEndpoints.shoppingLists);
    return ShoppingListModel.fromJson(response.data);
  }

  /// Adds an item by hand and returns the refreshed list (manual items persist across refreshes).
  Future<ShoppingListModel> addManualShoppingItem({
    required String name,
    required double quantity,
    required String unit,
    double cost = 0.0,
  }) async {
    final response = await apiClient.post(
      '${ApiEndpoints.shoppingLists}/items',
      data: {
        'material_name': name,
        'quantity': quantity,
        'unit': unit,
        'estimated_cost': cost,
      },
    );
    return ShoppingListModel.fromJson(Map<String, dynamic>.from(response.data['shopping_list']));
  }

  Future<ShoppingListModel> removeManualShoppingItem(int itemId) async {
    final response = await apiClient.delete('${ApiEndpoints.shoppingLists}/items/$itemId');
    return ShoppingListModel.fromJson(Map<String, dynamic>.from(response.data['shopping_list']));
  }

  Future<void> adjustStock({
    required int itemId,
    required String movementType,
    required double quantity,
    String? reference,
  }) async {
    await apiClient.post(
      ApiEndpoints.stockAdjustments,
      data: {
        'inventory_item_id': itemId,
        'movement_type': movementType,
        'quantity': quantity,
        'reference': reference,
      },
    );
  }
}
