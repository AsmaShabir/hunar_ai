import 'package:flutter/material.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../injection/service_locator.dart';
import '../../data/repositories/schedule_repository.dart';
import '../../data/models/schedule_model.dart';

class SchedulePage extends StatefulWidget {
  const SchedulePage({super.key});

  @override
  State<SchedulePage> createState() => _SchedulePageState();
}

class _SchedulePageState extends State<SchedulePage> {
  List<ScheduleSlotModel> _slots = [];
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _fetchSchedule();
  }

  Future<void> _fetchSchedule() async {
    setState(() => _isLoading = true);
    try {
      final repo = getIt<ScheduleRepository>();
      final res = await repo.getSchedule(days: 7);
      setState(() {
        _slots = res;
        _isLoading = false;
      });
    } catch (e) {
      setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.backgroundCream,
      appBar: AppBar(
        title: const Text('Production Schedule', style: TextStyle(fontWeight: FontWeight.bold)),
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator(color: AppColors.primaryPlum))
          : ListView.separated(
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
              itemCount: _slots.length,
              separatorBuilder: (context, index) => const SizedBox(height: 12),
              itemBuilder: (context, index) {
                final slot = _slots[index];
                final isNearFull = slot.ordersCount >= slot.dailyCapacity;
                return Container(
                  padding: const EdgeInsets.all(18),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(
                      color: isNearFull ? AppColors.warningAmber.withValues(alpha: 0.6) : AppColors.border,
                    ),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text(
                            '${slot.dayName}, ${slot.date}',
                            style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16),
                          ),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                            decoration: BoxDecoration(
                              color: isNearFull
                                  ? AppColors.warningAmber.withValues(alpha: 0.12)
                                  : AppColors.successEmerald.withValues(alpha: 0.12),
                              borderRadius: BorderRadius.circular(10),
                            ),
                            child: Text(
                              '${slot.ordersCount}/${slot.dailyCapacity} Orders',
                              style: TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.bold,
                                color: isNearFull ? AppColors.warningAmber : AppColors.successEmerald,
                              ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      ClipRRect(
                        borderRadius: BorderRadius.circular(6),
                        child: LinearProgressIndicator(
                          value: (slot.ordersCount / slot.dailyCapacity).clamp(0.0, 1.0),
                          backgroundColor: AppColors.border,
                          color: isNearFull ? AppColors.warningAmber : AppColors.primaryPlum,
                          minHeight: 8,
                        ),
                      ),
                      if (slot.orders.isNotEmpty) ...[
                        const SizedBox(height: 12),
                        ...slot.orders.map((o) => Padding(
                              padding: const EdgeInsets.symmetric(vertical: 2),
                              child: Text(
                                '• ${o['order_number']}: ${o['customer']} due ${o['deadline']}',
                                style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary),
                              ),
                            )),
                      ],
                    ],
                  ),
                );
              },
            ),
    );
  }
}
