import '../../../../core/network/api_client.dart';
import '../../../../core/network/api_endpoints.dart';
import '../models/dashboard_model.dart';

class DashboardRepository {
  final ApiClient apiClient;

  DashboardRepository({required this.apiClient});

  Future<DashboardData> getDashboardData() async {
    final response = await apiClient.get(ApiEndpoints.dashboard);
    return DashboardData.fromJson(response.data);
  }

  Future<void> seedDemo() async {
    await apiClient.post(ApiEndpoints.seedDemo);
  }
}
