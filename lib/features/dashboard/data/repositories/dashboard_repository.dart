import '../../../../core/network/api_client.dart';
import '../../../../core/network/api_endpoints.dart';
import '../../../../core/database/local_database.dart';
import '../models/dashboard_model.dart';

class DashboardRepository {
  final ApiClient apiClient;
  final LocalDatabase localDb = LocalDatabase.instance;

  DashboardRepository({required this.apiClient});

  Future<DashboardData> getDashboardData() async {
    // 1. Check local SQLite cache first
    Map<String, dynamic>? cached;
    try {
      cached = await localDb.getDashboardCache('summary');
    } catch (_) {}

    // 2. Try online fetch
    try {
      final response = await apiClient.get(ApiEndpoints.dashboard);
      if (response.data is Map<String, dynamic>) {
        await cacheQuietly(() => localDb.setDashboardCache('summary', response.data));
        return DashboardData.fromJson(response.data);
      }
    } catch (_) {
      // 3. Fallback to cached dashboard stats when offline
      if (cached != null) {
        return DashboardData.fromJson(cached);
      }
    }

    if (cached != null) {
      return DashboardData.fromJson(cached);
    }

    // Default empty dashboard if never loaded
    return DashboardData(
      businessName: 'My Business',
      ownerName: 'Owner',
      currency: 'PKR',
      monthlyRevenue: 0.0,
      monthlyProfit: 0.0,
      revenueGrowthPct: 0.0,
      todayOrdersCount: 0,
      ordersCount: 0,
      pendingOrdersCount: 0,
      unpaidAmount: 0.0,
      lowStockCount: 0,
      weeklySales: [],
      hunarBriefing: 'Offline mode active. Your business data is saved locally on your phone.',
      upcomingPriorities: [],
    );
  }

  Future<void> seedDemo() async {
    await apiClient.post(ApiEndpoints.seedDemo);
  }
}
