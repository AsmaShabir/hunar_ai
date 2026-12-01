import 'package:equatable/equatable.dart';

/// A one-off message a bloc hands to its page after an action (shown as a toast). Every instance is
/// distinct, so the page reacts once per action even when two messages look the same.
class ActionNotice extends Equatable {
  final String message;
  final Object? error;
  final int id = DateTime.now().microsecondsSinceEpoch;

  ActionNotice.success(this.message) : error = null;
  ActionNotice.failure(this.error) : message = '';

  bool get isError => error != null;

  @override
  List<Object?> get props => [id];
}
