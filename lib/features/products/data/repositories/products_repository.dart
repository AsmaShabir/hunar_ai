import '../../../../core/network/api_client.dart';
import '../../../../core/network/api_endpoints.dart';
import '../models/product_model.dart';

class ProductsRepository {
  final ApiClient apiClient;

  ProductsRepository({required this.apiClient});

  Future<List<ProductModel>> getProducts({String? category}) async {
    final response = await apiClient.get(
      ApiEndpoints.products,
      queryParameters: {if (category != null && category != 'All') 'category': category},
    );
    return (response.data as List)
        .map((e) => ProductModel.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }
}
