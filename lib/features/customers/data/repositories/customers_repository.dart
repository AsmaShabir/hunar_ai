import '../../../../core/network/api_client.dart';
import '../../../../core/network/api_endpoints.dart';
import '../../../../core/database/local_database.dart';
import '../models/customer_model.dart';

class CustomersRepository {
  final ApiClient apiClient;
  final LocalDatabase localDb = LocalDatabase.instance;

  CustomersRepository({required this.apiClient});

  Future<List<CustomerModel>> getCustomers({String? search}) async {
    // 1. Load from local SQLite cache first
    final cached = await localDb.getCachedCustomers();
    List<CustomerModel> localList = [];
    if (cached.isNotEmpty) {
      localList = cached.map((r) => CustomerModel.fromJson(r)).toList();
      if (search != null && search.isNotEmpty) {
        localList = localList
            .where((c) => c.name.toLowerCase().contains(search.toLowerCase()))
            .toList();
      }
    }

    // 2. Fetch latest from API if online
    try {
      final Map<String, dynamic> params = {};
      if (search != null && search.isNotEmpty) {
        params['search'] = search;
      }
      final response = await apiClient.get(
        ApiEndpoints.customers,
        queryParameters: params,
      );

      final serverList = (response.data as List)
          .map((e) => Map<String, dynamic>.from(e))
          .toList();

      // Cache into SQLite
      final rowsToCache = serverList.map((c) {
        return {
          'id': c['id']?.toString() ?? '',
          'name': c['name'] ?? '',
          'phone': c['phone_optional'] ?? c['phone'],
          'notes': c['notes'],
          'total_orders': c['total_orders'] ?? 0,
          'total_spent': (c['total_spent'] as num?)?.toDouble() ?? 0.0,
          'outstanding_balance': (c['outstanding_balance'] as num?)?.toDouble() ?? 0.0,
          'sync_status': 'synced',
          'updated_at': c['updated_at'] ?? DateTime.now().toUtc().toIso8601String(),
        };
      }).toList();

      await localDb.upsertCustomersBatch(rowsToCache);
      return serverList.map((e) => CustomerModel.fromJson(e)).toList();
    } catch (_) {
      // Return cached list if offline
      if (localList.isNotEmpty) {
        return localList;
      }
      rethrow;
    }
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
    final created = CustomerModel.fromJson(response.data);
    await localDb.upsertCustomersBatch([
      {
        'id': created.id.toString(),
        'name': created.name,
        'phone': created.phone,
        'notes': created.notes,
        'total_orders': created.totalOrders,
        'total_spent': created.totalSpent,
        'outstanding_balance': created.outstandingBalance,
        'sync_status': 'synced',
      }
    ]);
    return created;
  }
}
