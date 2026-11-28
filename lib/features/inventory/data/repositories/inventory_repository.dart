import '../../../../core/network/api_client.dart';
import '../../../../core/network/api_endpoints.dart';
import '../models/inventory_models.dart';

class InventoryRepository {
  final ApiClient apiClient;

  InventoryRepository({required this.apiClient});

  Future<List<InventoryItemModel>> getInventory({bool lowStockOnly = false}) async {
    final response = await apiClient.get(
      ApiEndpoints.inventory,
      queryParameters: {'low_stock_only': lowStockOnly},
    );
    return (response.data as List)
        .map((e) => InventoryItemModel.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }

  Future<ShoppingListModel> generateShoppingList() async {
    final response = await apiClient.post(ApiEndpoints.shoppingLists);
    return ShoppingListModel.fromJson(response.data);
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
