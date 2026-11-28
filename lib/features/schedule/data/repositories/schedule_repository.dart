import '../../../../core/network/api_client.dart';
import '../../../../core/network/api_endpoints.dart';
import '../models/schedule_model.dart';

class ScheduleRepository {
  final ApiClient apiClient;

  ScheduleRepository({required this.apiClient});

  Future<List<ScheduleSlotModel>> getSchedule({int days = 7}) async {
    final response = await apiClient.get(
      ApiEndpoints.schedule,
      queryParameters: {'days': days},
    );
    return (response.data as List)
        .map((e) => ScheduleSlotModel.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }
}
