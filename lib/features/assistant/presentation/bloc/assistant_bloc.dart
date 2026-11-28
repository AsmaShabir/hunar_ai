import 'package:equatable/equatable.dart';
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
  const AssistantSending({required super.messages});
}

class AssistantBloc extends Bloc<AssistantEvent, AssistantState> {
  final AssistantRepository repository;

  AssistantBloc({required this.repository})
      : super(const AssistantIdle(messages: [])) {
    on<LoadInitialBriefing>((event, emit) async {
      emit(AssistantSending(messages: state.messages));
      try {
        final reply = await repository.sendMessage(message: "Assalam o Alaikum");
        emit(AssistantIdle(messages: [reply]));
      } catch (e) {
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
      final updatedList = List<ChatMessage>.from(state.messages)
        ..add(ChatMessage(sender: 'user', text: event.text));
      emit(AssistantSending(messages: updatedList));

      try {
        final reply = await repository.sendMessage(
          message: event.text,
          imageBase64: event.imageBase64,
        );
        emit(AssistantIdle(messages: List<ChatMessage>.from(updatedList)..add(reply)));
      } catch (e) {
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
      emit(AssistantSending(messages: state.messages));
      try {
        final res = await repository.approveAction(event.actionId);
        final confirmationMsg = ChatMessage(
          sender: 'assistant',
          text: "✅ Confirmed! ${res['message'] ?? 'The record has been updated and saved to your business database.'}",
          suggestions: ["View Dashboard", "View Orders", "Ask Hunar"],
        );
        emit(AssistantIdle(
          messages: List<ChatMessage>.from(state.messages)..add(confirmationMsg),
          actionExecutionResult: res['message'],
        ));
      } catch (e) {
        final errorMsg = ChatMessage(
          sender: 'assistant',
          text: "❌ Error executing action: ${e.toString()}",
        );
        emit(AssistantIdle(messages: List<ChatMessage>.from(state.messages)..add(errorMsg)));
      }
    });

    on<RejectProposalAction>((event, emit) async {
      emit(AssistantSending(messages: state.messages));
      try {
        await repository.rejectAction(event.actionId);
        final rejectMsg = ChatMessage(
          sender: 'assistant',
          text: "Action proposal cancelled. No changes were made to your records.",
          suggestions: ["Ask Hunar something else"],
        );
        emit(AssistantIdle(messages: List<ChatMessage>.from(state.messages)..add(rejectMsg)));
      } catch (e) {
        emit(AssistantIdle(messages: state.messages));
      }
    });
  }
}
