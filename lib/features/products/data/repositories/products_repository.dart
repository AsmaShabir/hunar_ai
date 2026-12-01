import '../../../../core/network/api_client.dart';
import '../../../../core/network/api_endpoints.dart';
import '../../../../core/database/local_database.dart';
import '../models/product_model.dart';

class ProductsRepository {
  final ApiClient apiClient;
  final LocalDatabase localDb = LocalDatabase.instance;

  ProductsRepository({required this.apiClient});

  Future<List<ProductModel>> getProducts({String? category}) async {
    // 1. What is cached locally (an unreadable cache counts as empty)
    final cached = await readCacheQuietly(localDb.getCachedProducts);
    List<ProductModel> localList = cached.map((r) => ProductModel.fromJson(r)).toList();
    if (category != null && category != 'All') {
      localList = localList.where((p) => p.category == category).toList();
    }

    // 2. Fetch the latest from the server; fall back to the cache only when that fails
    final List<Map<String, dynamic>> serverList;
    try {
      final response = await apiClient.get(
        ApiEndpoints.products,
        queryParameters: {if (category != null && category != 'All') 'category': category},
      );
      serverList = (response.data as List).map((e) => Map<String, dynamic>.from(e)).toList();
    } catch (_) {
      if (localList.isNotEmpty) {
        return localList;
      }
      rethrow;
    }

    // 3. Refresh the cache; this can never fail the load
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
    await cacheQuietly(() => localDb.upsertProductsBatch(rowsToCache));
    return serverList.map((e) => ProductModel.fromJson(e)).toList();
  }

  /// Adds a catalogue product (no recipe; ingredient tracking needs a recipe, which demo data includes).
  Future<void> createProduct({
    required String name,
    required String category,
    required double sellingPrice,
    required double estimatedCost,
    required int productionMinutes,
    String? description,
  }) async {
    await apiClient.post(
      ApiEndpoints.products,
      data: {
        'name': name,
        'category': category,
        'description': description,
        'selling_price': sellingPrice,
        'estimated_cost': estimatedCost,
        'production_minutes': productionMinutes,
        'materials': [],
      },
    );
  }
}
