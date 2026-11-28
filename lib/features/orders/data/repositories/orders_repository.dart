import '../../../../core/network/api_client.dart';
import '../../../../core/network/api_endpoints.dart';
import '../models/order_model.dart';

class OrdersRepository {
  final ApiClient apiClient;

  OrdersRepository({required this.apiClient});

  Future<List<OrderModel>> getOrders({String? status, String? search}) async {
    final response = await apiClient.get(
      ApiEndpoints.orders,
      queryParameters: {
        if (status != null && status != 'All') 'status': status,
        if (search != null && search.isNotEmpty) 'search': search,
      },
    );
    return (response.data as List)
        .map((e) => OrderModel.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }

  Future<OrderModel> getOrderById(int orderId) async {
    final response = await apiClient.get('${ApiEndpoints.orders}/$orderId');
    return OrderModel.fromJson(response.data);
  }

  Future<OrderModel> updateOrderStatus(int orderId, String newStatus) async {
    final endpoint = ApiEndpoints.orderStatus.replaceAll('{id}', orderId.toString());
    final response = await apiClient.post(endpoint, data: {'status': newStatus});
    return OrderModel.fromJson(response.data);
  }
}
