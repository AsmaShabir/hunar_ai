import 'dart:async';
import 'package:flutter_test/flutter_test.dart';
import 'package:hunar_ai/core/network/api_client.dart';
import 'package:hunar_ai/features/assistant/data/datasources/assistant_local_store.dart';
import 'package:hunar_ai/features/assistant/data/models/chat_message.dart';
import 'package:hunar_ai/features/assistant/data/repositories/assistant_repository.dart';
import 'package:hunar_ai/features/assistant/presentation/bloc/assistant_bloc.dart';
import 'package:hunar_ai/features/inventory/data/models/inventory_models.dart';

class FakeAssistantRepository extends AssistantRepository {
  FakeAssistantRepository() : super(apiClient: ApiClient(baseUrl: 'http://localhost:0'));

  final List<String?> sessionIdsSeen = [];
  Completer<ChatMessage>? pendingReply;
  Object? approveError;
  DateTime? approvedDeadline;
  final Map<String, ChatHistory> stored = {}; // stands in for the on-device store, keyed by account

  @override
  Future<ChatHistory?> loadHistory(String uid) async => stored[uid];

  @override
  Future<void> saveHistory(String uid, ChatHistory history) async => stored[uid] = history;

  @override
  Future<ChatMessage> sendMessage({required String message, String? sessionId, String? imageBase64}) {
    sessionIdsSeen.add(sessionId);
    if (pendingReply != null) return pendingReply!.future;
    return Future.value(ChatMessage(sender: 'assistant', text: 'reply to: $message', sessionId: 'sess_1'));
  }

  @override
  Future<Map<String, dynamic>> approveAction(String actionId, {DateTime? deadline}) async {
    if (approveError != null) throw approveError!;
    approvedDeadline = deadline;
    return {
      'status': 'success',
      'message': "Action 'CREATE_ORDER' successfully approved and executed.",
      'result': {'order_number': 'HN-0007', 'total': 4000.0},
    };
  }

  @override
  Future<Map<String, dynamic>> rejectAction(String actionId) async => {'status': 'success'};
}

ChatMessage proposalMessage({String? deadline}) => ChatMessage(
      sender: 'assistant',
      text: 'proposal',
      cardType: 'OrderDraftCard',
      cardData: {'product_name': 'Cake', 'deadline': deadline},
      pendingAction: ActionProposal(
        id: 'act_1',
        actionType: 'CREATE_ORDER',
        status: 'pending',
        summary: 's',
        payload: {'deadline': deadline},
      ),
    );

/// Lets a test start from a conversation that already contains a proposal.
class SeededAssistantBloc extends AssistantBloc {
  SeededAssistantBloc({required super.repository, required List<ChatMessage> seed})
      : super(currentUid: () => 'user_a', uidChanges: const Stream<String?>.empty()) {
    // ignore: invalid_use_of_visible_for_testing_member
    emit(AssistantIdle(messages: seed));
  }
}

void main() {
  late FakeAssistantRepository repo;
  late StreamController<String?> auth;
  late String? uid;
  late AssistantBloc bloc;

  setUp(() {
    repo = FakeAssistantRepository();
    auth = StreamController<String?>.broadcast();
    uid = 'user_a';
    bloc = AssistantBloc(repository: repo, currentUid: () => uid, uidChanges: auth.stream);
  });

  tearDown(() async {
    await bloc.close();
    await auth.close();
  });

  Future<void> settle() => Future<void>.delayed(const Duration(milliseconds: 20));

  test('typing indicator state reports isSending', () {
    expect(const AssistantSending(messages: []).isSending, isTrue);
    expect(const AssistantIdle(messages: []).isSending, isFalse);
  });

  test('conversation is kept across tab changes for the same account', () async {
    bloc.add(LoadInitialBriefing());
    await settle();
    bloc.add(SendAssistantMessage(text: 'show orders'));
    await settle();
    expect(bloc.state.messages.length, 3); // greeting, user, reply

    bloc.add(LoadInitialBriefing()); // user comes back to the tab
    await settle();
    expect(bloc.state.messages.length, 3);
    // the same backend session is reused for follow-up messages
    expect(repo.sessionIdsSeen.last, 'sess_1');
  });

  test('a different account never sees the previous account\'s chat', () async {
    bloc.add(LoadInitialBriefing());
    await settle();
    bloc.add(SendAssistantMessage(text: 'secret query from account A'));
    await settle();
    expect(bloc.state.messages.any((m) => m.text.contains('secret query')), isTrue);

    // Account B signs in (auth stream fires and uid changes)
    uid = 'user_b';
    auth.add('user_b');
    await settle();
    expect(bloc.state.messages, isEmpty);

    bloc.add(LoadInitialBriefing());
    await settle();
    expect(bloc.state.messages.any((m) => m.text.contains('secret query')), isFalse);
    expect(bloc.state.messages.length, 1); // fresh greeting only
    expect(repo.sessionIdsSeen.last, isNull); // and a fresh backend session
  });

  test('even without an auth event, opening the tab as another account starts fresh', () async {
    bloc.add(LoadInitialBriefing());
    await settle();
    bloc.add(SendAssistantMessage(text: 'query from A'));
    await settle();

    uid = 'user_b'; // e.g. sign-out path that never notified the bloc
    bloc.add(LoadInitialBriefing());
    await settle();
    expect(bloc.state.messages.any((m) => m.text.contains('query from A')), isFalse);
  });

  test('a reply that arrives after switching account is dropped', () async {
    bloc.add(LoadInitialBriefing());
    await settle();
    repo.pendingReply = Completer<ChatMessage>();
    bloc.add(SendAssistantMessage(text: 'slow question'));
    await settle();
    expect(bloc.state.isSending, isTrue);

    uid = 'user_b';
    auth.add('user_b');
    await settle();
    repo.pendingReply!.complete(ChatMessage(sender: 'assistant', text: 'late reply for A'));
    await settle();
    expect(bloc.state.messages, isEmpty);
    expect(bloc.state.isSending, isFalse);
  });

  test('approving a proposal hides its button and confirms with the real order number', () async {
    final seeded = SeededAssistantBloc(repository: repo, seed: [proposalMessage()]);
    addTearDown(seeded.close);

    seeded.add(ApproveProposalAction(actionId: 'act_1'));
    await settle();
    expect(seeded.state.messages.first.pendingAction!.status, 'executed');
    expect(seeded.state.messages.last.text, contains('HN-0007'));
    expect(seeded.state.messages.last.text, contains('4000'));
  });

  test('a failed approval keeps the button so it can be retried', () async {
    final seeded = SeededAssistantBloc(repository: repo, seed: [proposalMessage()]);
    addTearDown(seeded.close);
    repo.approveError = Exception('offline');

    seeded.add(ApproveProposalAction(actionId: 'act_1'));
    await settle();
    expect(seeded.state.messages.first.pendingAction!.status, 'pending');
    expect(seeded.state.messages.last.text, contains("couldn't save"));
  });

  test('rejecting a proposal hides its button', () async {
    final seeded = SeededAssistantBloc(repository: repo, seed: [proposalMessage()]);
    addTearDown(seeded.close);
    seeded.add(RejectProposalAction(actionId: 'act_1'));
    await settle();
    expect(seeded.state.messages.first.pendingAction!.status, 'rejected');
  });

  test('the chat comes back after signing out and signing in again as the same account', () async {
    bloc.add(LoadInitialBriefing());
    await settle();
    bloc.add(SendAssistantMessage(text: 'my question'));
    await settle();
    expect(bloc.state.messages.length, 3);
    final callsBefore = repo.sessionIdsSeen.length;

    // sign out
    uid = null;
    auth.add(null);
    await settle();
    expect(bloc.state.messages, isEmpty);
    // the saved conversation must survive the sign-out
    expect(repo.stored['user_a']!.messages.length, 3);

    // sign in again as the same account and open the assistant tab
    uid = 'user_a';
    auth.add('user_a');
    await settle();
    bloc.add(LoadInitialBriefing());
    await settle();
    expect(bloc.state.messages.map((m) => m.text), contains('reply to: my question'));
    expect(bloc.state.messages.length, 3);
    expect(repo.sessionIdsSeen.length, callsBefore); // restored, not greeted again
  });

  test('another account never receives the first account\'s saved chat', () async {
    bloc.add(LoadInitialBriefing());
    await settle();
    bloc.add(SendAssistantMessage(text: 'private question'));
    await settle();

    uid = 'user_b';
    auth.add('user_b');
    await settle();
    bloc.add(LoadInitialBriefing());
    await settle();
    expect(bloc.state.messages.any((m) => m.text.contains('private question')), isFalse);
    expect(repo.stored['user_a']!.messages.any((m) => m.text.contains('private question')), isTrue);
    expect(repo.stored['user_b']!.messages.length, 1); // only its own greeting
  });

  test('choosing a due date updates the proposal and is sent when confirming', () async {
    final seeded = SeededAssistantBloc(repository: repo, seed: [proposalMessage()]);
    addTearDown(seeded.close);
    final due = DateTime.utc(2030, 1, 15, 12, 30);

    seeded.add(SetProposalDeadline(actionId: 'act_1', deadline: due));
    await settle();
    final msg = seeded.state.messages.first;
    expect(msg.cardData!['deadline'], due.toIso8601String());
    expect(msg.pendingAction!.payload['deadline'], due.toIso8601String());

    seeded.add(ApproveProposalAction(actionId: 'act_1'));
    await settle();
    expect(repo.approvedDeadline, due);
    expect(seeded.state.messages.first.pendingAction!.status, 'executed');
  });

  test('chat messages survive a JSON round trip including proposals and cards', () {
    final original = ChatMessage(
      sender: 'assistant',
      text: 'hello',
      cardType: 'OrderDraftCard',
      cardData: const {'product_name': 'Cake', 'deadline': null},
      executedTools: [ToolSummary(toolName: 't', summary: 'did a thing')],
      pendingAction: ActionProposal(id: 'a', actionType: 'CREATE_ORDER', status: 'pending', summary: 's', payload: const {'x': 1}),
      suggestions: const ['one'],
      sessionId: 'sess_1',
    );
    final copy = ChatMessage.fromJson(original.toJson());
    expect(copy.text, 'hello');
    expect(copy.cardData!['product_name'], 'Cake');
    expect(copy.executedTools.single.summary, 'did a thing');
    expect(copy.pendingAction!.id, 'a');
    expect(copy.pendingAction!.payload['x'], 1);
    expect(copy.sessionId, 'sess_1');
  });

  test('ChatMessage parses session id and shopping list items parse manual flag', () {
    final msg = ChatMessage.fromAssistantResponse({'reply': 'hi', 'session_id': 'sess_9'});
    expect(msg.sessionId, 'sess_9');
    final list = ShoppingListModel.fromJson({
      'id': 1,
      'name': 'List',
      'created_at': '2026-12-01T10:00:00+00:00',
      'items': [
        {'id': 1, 'material_name': 'Flour', 'unit': 'kg', 'is_manual': false},
        {'id': 2, 'material_name': 'Ribbon', 'unit': 'rolls', 'is_manual': true},
      ],
    });
    expect(list.items.map((i) => i.isManual), [false, true]);
  });
}
