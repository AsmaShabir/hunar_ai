import '../../../../core/network/api_client.dart';
import '../../../../core/network/api_endpoints.dart';
import '../models/customer_model.dart';

class CustomersRepository {
  final ApiClient apiClient;

  CustomersRepository({required this.apiClient});

  Future<List<CustomerModel>> getCustomers({String? search}) async {
    final Map<String, dynamic> params = {};
    if (search != null) {
      params['search'] = search;
    }
    final response = await apiClient.get(
      ApiEndpoints.customers,
      queryParameters: params,
    );
    return (response.data as List)
        .map((e) => CustomerModel.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }

  Future<CustomerModel> createCustomer({
    required String name,
    String? phone,
    String? notes,
  }) async {
    final response = await apiClient.post(
      ApiEndpoints.customers,
      data: {
        'name': name,
        'phone_optional': phone,
        'notes': notes,
      },
    );
    return CustomerModel.fromJson(response.data);
  }
}
