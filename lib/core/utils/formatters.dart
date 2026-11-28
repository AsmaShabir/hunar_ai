import 'package:intl/intl.dart';

class AppFormatters {
  static final NumberFormat _currencyFormat = NumberFormat('#,##0', 'en_US');
  static final DateFormat _dateFormat = DateFormat('EEE, MMM d');
  static final DateFormat _timeFormat = DateFormat('h:mm a');
  static final DateFormat _fullDateTimeFormat = DateFormat('MMM d, yyyy • h:mm a');

  static String formatCurrency(num amount, {String currency = 'Rs.'}) {
    return '$currency ${_currencyFormat.format(amount)}';
  }

  static String formatDate(DateTime dateTime) {
    return _dateFormat.format(dateTime.toLocal());
  }

  static String formatTime(DateTime dateTime) {
    return _timeFormat.format(dateTime.toLocal());
  }

  static String formatDateTime(DateTime dateTime) {
    return _fullDateTimeFormat.format(dateTime.toLocal());
  }
}
