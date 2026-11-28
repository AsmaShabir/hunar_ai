class ScheduleSlotModel {
  final String date;
  final String dayName;
  final int dailyCapacity;
  final int ordersCount;
  final int workloadMinutes;
  final double capacityUsedPercent;
  final bool hasConflict;
  final List<Map<String, dynamic>> orders;

  ScheduleSlotModel({
    required this.date,
    required this.dayName,
    required this.dailyCapacity,
    required this.ordersCount,
    required this.workloadMinutes,
    required this.capacityUsedPercent,
    required this.hasConflict,
    required this.orders,
  });

  factory ScheduleSlotModel.fromJson(Map<String, dynamic> json) {
    return ScheduleSlotModel(
      date: json['date'] ?? '',
      dayName: json['day_name'] ?? '',
      dailyCapacity: json['daily_capacity'] ?? 5,
      ordersCount: json['orders_count'] ?? 0,
      workloadMinutes: json['workload_minutes'] ?? 0,
      capacityUsedPercent: (json['capacity_used_percent'] as num?)?.toDouble() ?? 0.0,
      hasConflict: json['has_conflict'] ?? false,
      orders: (json['orders'] as List?)?.map((e) => Map<String, dynamic>.from(e)).toList() ?? [],
    );
  }
}
