import 'package:flutter/material.dart';

/// Lets the owner choose an order's due date, then its time. Returns null if either step is cancelled.
/// [initial] pre-fills the pickers (e.g. a day mentioned in the customer's message).
Future<DateTime?> pickDeadline(BuildContext context, {DateTime? initial}) async {
  final now = DateTime.now();
  final today = DateTime(now.year, now.month, now.day);
  final suggested = initial ?? today.add(const Duration(days: 1));

  final date = await showDatePicker(
    context: context,
    helpText: 'Order due date',
    initialDate: suggested.isBefore(today) ? today : suggested,
    firstDate: today,
    lastDate: today.add(const Duration(days: 365)),
  );
  if (date == null || !context.mounted) return null;

  final time = await showTimePicker(
    context: context,
    helpText: 'Order due time',
    initialTime: initial != null && (initial.hour != 0 || initial.minute != 0)
        ? TimeOfDay.fromDateTime(initial)
        : const TimeOfDay(hour: 17, minute: 0),
  );
  if (time == null) return null;

  return DateTime(date.year, date.month, date.day, time.hour, time.minute);
}
