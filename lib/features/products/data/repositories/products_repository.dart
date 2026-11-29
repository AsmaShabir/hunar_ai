import '../../../../core/network/api_client.dart';
import '../../../../core/network/api_endpoints.dart';
import '../../../../core/database/local_database.dart';
import '../models/product_model.dart';

class ProductsRepository {
  final ApiClient apiClient;
  final LocalDatabase localDb = LocalDatabase.instance;

  ProductsRepository({required this.apiClient});

  Future<List<ProductModel>> getProducts({String? category}) async {
    // 1. Load from SQLite cache first
    final cached = await localDb.getCachedProducts();
    List<ProductModel> localList = [];
    if (cached.isNotEmpty) {
      localList = cached.map((r) => ProductModel.fromJson(r)).toList();
      if (category != null && category != 'All') {
        localList = localList.where((p) => p.category == category).toList();
      }
    }

    // 2. Fetch latest from API if online
    try {
      final response = await apiClient.get(
        ApiEndpoints.products,
        queryParameters: {if (category != null && category != 'All') 'category': category},
      );
      final serverList = (response.data as List)
          .map((e) => Map<String, dynamic>.from(e))
          .toList();

      final rowsToCache = serverList.map((p) {
        return {
          'id': p['id']?.toString() ?? '',
          'name': p['name'] ?? '',
          'category': p['category'] ?? 'Cakes',
          'description': p['description'],
          'selling_price': (p['selling_price'] as num?)?.toDouble() ?? 0.0,
          'estimated_cost': (p['estimated_cost'] as num?)?.toDouble() ?? 0.0,
          'production_minutes': p['production_minutes'] ?? 120,
          'sync_status': 'synced',
          'updated_at': p['updated_at'] ?? DateTime.now().toUtc().toIso8601String(),
        };
      }).toList();

      await localDb.upsertProductsBatch(rowsToCache);
      return serverList.map((e) => ProductModel.fromJson(e)).toList();
    } catch (_) {
      if (localList.isNotEmpty) {
        return localList;
      }
      rethrow;
    }
  }
}
