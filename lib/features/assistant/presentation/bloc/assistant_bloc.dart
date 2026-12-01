import 'dart:async';
import 'package:equatable/equatable.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import '../../data/models/chat_message.dart';
import '../../data/repositories/assistant_repository.dart';

abstract class AssistantEvent extends Equatable {
  @override
  List<Object?> get props => [];
}

class SendAssistantMessage extends AssistantEvent {
  final String text;
  final String? imageBase64;

  SendAssistantMessage({required this.text, this.imageBase64});

  @override
  List<Object?> get props => [text, imageBase64];
}

class ApproveProposalAction extends AssistantEvent {
  final String actionId;

  ApproveProposalAction({required this.actionId});

  @override
  List<Object?> get props => [actionId];
}

class RejectProposalAction extends AssistantEvent {
  final String actionId;

  RejectProposalAction({required this.actionId});

  @override
  List<Object?> get props => [actionId];
}

class LoadInitialBriefing extends AssistantEvent {}

class ResetAssistantSession extends AssistantEvent {}

abstract class AssistantState extends Equatable {
  final List<ChatMessage> messages;
  final bool isSending;
  final String? actionExecutionResult;

  const AssistantState({
    required this.messages,
    this.isSending = false,
    this.actionExecutionResult,
  });

  @override
  List<Object?> get props => [messages, isSending, actionExecutionResult];
}

class AssistantIdle extends AssistantState {
  const AssistantIdle({required super.messages, super.actionExecutionResult});
}

class AssistantSending extends AssistantState {
  const AssistantSending({required super.messages}) : super(isSending: true);
}

/// Chat state is kept while the user moves between tabs, but it belongs to exactly one account:
/// it is cleared whenever the signed-in user changes, and replies that arrive for a previous
/// account are dropped.
class AssistantBloc extends Bloc<AssistantEvent, AssistantState> {
  final AssistantRepository repository;
  final String? Function() _currentUid;
  StreamSubscription<String?>? _authSubscription;

  String? _ownerUid;
  String? _sessionId;
  int _epoch = 0; // bumped on every reset; in-flight requests from an older epoch are ignored

  AssistantBloc({
    required this.repository,
    String? Function()? currentUid,
    Stream<String?>? uidChanges,
  })  : _currentUid = currentUid ?? _firebaseUid,
        super(const AssistantIdle(messages: [])) {
    _ownerUid = _currentUid();

    _authSubscription = (uidChanges ?? _firebaseUidChanges()).listen((uid) {
      if (uid != _ownerUid && !isClosed) add(ResetAssistantSession());
    });

    on<ResetAssistantSession>((event, emit) {
      _resetForCurrentUser();
      emit(const AssistantIdle(messages: []));
    });

    on<LoadInitialBriefing>((event, emit) async {
      if (_ownerUid != _currentUid()) {
        // A different account is signed in than the one this conversation belongs to.
        _resetForCurrentUser();
        emit(const AssistantIdle(messages: []));
      }
      if (state.messages.isNotEmpty || state.isSending) {
        // Keep active conversation history across tab changes
        return;
      }
      final epoch = _epoch;
      emit(AssistantSending(messages: state.messages));
      try {
        final reply = await repository.sendMessage(message: "Assalam o Alaikum", sessionId: _sessionId);
        if (epoch != _epoch) return;
        _sessionId = reply.sessionId ?? _sessionId;
        emit(AssistantIdle(messages: [reply]));
      } catch (e) {
        if (epoch != _epoch) return;
        emit(AssistantIdle(messages: [
          ChatMessage(
            sender: 'assistant',
            text: "Assalam o Alaikum! I am Hunar AI. How may I assist your business today?",
            suggestions: [
              "What orders do I have tomorrow?",
              "Record a customer payment",
              "Check ingredients shopping list",
              "Calculate my selling price"
            ],
          )
        ]));
      }
    });

    on<SendAssistantMessage>((event, emit) async {
      final epoch = _epoch;
      final updatedList = List<ChatMessage>.from(state.messages)
        ..add(ChatMessage(sender: 'user', text: event.text));
      emit(AssistantSending(messages: updatedList));

      try {
        final reply = await repository.sendMessage(
          message: event.text,
          sessionId: _sessionId,
          imageBase64: event.imageBase64,
        );
        if (epoch != _epoch) return;
        _sessionId = reply.sessionId ?? _sessionId;
        emit(AssistantIdle(messages: List<ChatMessage>.from(updatedList)..add(reply)));
      } catch (e) {
        if (epoch != _epoch) return;
        emit(AssistantIdle(
          messages: List<ChatMessage>.from(updatedList)
            ..add(ChatMessage(
              sender: 'assistant',
              text: "I encountered a network issue reaching the backend server. Please check connection and try again.",
            )),
        ));
      }
    });

    on<ApproveProposalAction>((event, emit) async {
      final epoch = _epoch;
      final action = _findAction(event.actionId);
      emit(AssistantSending(messages: state.messages));
      try {
        final res = await repository.approveAction(event.actionId);
        if (epoch != _epoch) return;
        final confirmationMsg = ChatMessage(
          sender: 'assistant',
          text: _confirmationText(action, res),
          suggestions: ["View Dashboard", "View Orders", "Ask Hunar"],
        );
        emit(AssistantIdle(
          messages: _withActionStatus(event.actionId, 'executed')..add(confirmationMsg),
          actionExecutionResult: res['message']?.toString(),
        ));
      } catch (e) {
        if (epoch != _epoch) return;
        final detail = _errorDetail(e);
        final alreadyDone = detail.toLowerCase().contains('already been executed');
        final errorMsg = ChatMessage(
          sender: 'assistant',
          text: alreadyDone
              ? "This was already saved earlier, so nothing more was changed."
              : "❌ I couldn't save that: $detail",
        );
        emit(AssistantIdle(
          // Keep the button available for a retry unless the server says it is finished
          messages: (alreadyDone ? _withActionStatus(event.actionId, 'executed') : List<ChatMessage>.from(state.messages))
            ..add(errorMsg),
        ));
      }
    });

    on<RejectProposalAction>((event, emit) async {
      final epoch = _epoch;
      emit(AssistantSending(messages: state.messages));
      try {
        await repository.rejectAction(event.actionId);
        if (epoch != _epoch) return;
        final rejectMsg = ChatMessage(
          sender: 'assistant',
          text: "Action proposal cancelled. No changes were made to your records.",
          suggestions: ["Ask Hunar something else"],
        );
        emit(AssistantIdle(messages: _withActionStatus(event.actionId, 'rejected')..add(rejectMsg)));
      } catch (e) {
        if (epoch != _epoch) return;
        emit(AssistantIdle(messages: state.messages));
      }
    });
  }

  static String? _firebaseUid() {
    try {
      return FirebaseAuth.instance.currentUser?.uid;
    } catch (_) {
      return null; // Firebase not initialised (e.g. in unit tests)
    }
  }

  static Stream<String?> _firebaseUidChanges() {
    try {
      return FirebaseAuth.instance.authStateChanges().map((user) => user?.uid);
    } catch (_) {
      return const Stream<String?>.empty();
    }
  }

  void _resetForCurrentUser() {
    _epoch++;
    _sessionId = null;
    _ownerUid = _currentUid();
  }

  ActionProposal? _findAction(String actionId) {
    for (final m in state.messages) {
      if (m.pendingAction?.id == actionId) return m.pendingAction;
    }
    return null;
  }

  /// Copy of the conversation where the proposal's status is updated, so its buttons disappear.
  List<ChatMessage> _withActionStatus(String actionId, String status) {
    return state.messages.map((m) {
      final action = m.pendingAction;
      if (action != null && action.id == actionId) {
        return m.copyWith(pendingAction: action.copyWith(status: status));
      }
      return m;
    }).toList();
  }

  String _confirmationText(ActionProposal? action, Map<String, dynamic> res) {
    final result = res['result'];
    if (action?.actionType == 'CREATE_ORDER' && result is Map) {
      final number = result['order_number'];
      final total = result['total'];
      final totalText = total is num ? ' (Rs. ${total.toStringAsFixed(0)})' : '';
      return "✅ Done! Order ${number ?? ''}$totalText has been saved. You can find it in your Orders tab.";
    }
    if (action?.actionType == 'RECORD_PAYMENT' && result is Map) {
      final amount = result['amount'];
      final amountText = amount is num ? 'Rs. ${amount.toStringAsFixed(0)} ' : '';
      return "✅ Done! Payment of $amountText"
          "has been recorded.";
    }
    return "✅ Confirmed! ${res['message'] ?? 'The record has been updated and saved to your business database.'}";
  }

  String _errorDetail(Object e) {
    try {
      final data = (e as dynamic).response?.data;
      if (data is Map && data['detail'] != null) return data['detail'].toString();
    } catch (_) {}
    return 'Please check your connection and try again.';
  }

  @override
  Future<void> close() {
    _authSubscription?.cancel();
    return super.close();
  }
}
