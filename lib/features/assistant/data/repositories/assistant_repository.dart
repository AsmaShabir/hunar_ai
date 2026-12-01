import '../../../../core/network/api_client.dart';
import '../../../../core/network/api_endpoints.dart';
import '../datasources/assistant_local_store.dart';
import '../models/chat_message.dart';

class AssistantRepository {
  final ApiClient apiClient;
  final AssistantLocalStore localStore;

  AssistantRepository({required this.apiClient, AssistantLocalStore? localStore})
      : localStore = localStore ?? AssistantLocalStore();

  /// The saved conversation for [uid], or null when there is none (storage problems are not fatal).
  Future<ChatHistory?> loadHistory(String uid) async {
    try {
      return await localStore.load(uid);
    } catch (_) {
      return null;
    }
  }

  Future<void> saveHistory(String uid, ChatHistory history) async {
    try {
      await localStore.save(uid, history);
    } catch (_) {}
  }

  Future<ChatMessage> sendMessage({
    required String message,
    String? sessionId,
    String? imageBase64,
  }) async {
    final response = await apiClient.post(
      ApiEndpoints.agentChat,
      data: {
        'message': message,
        'session_id': sessionId,
        'image_base64': imageBase64,
      },
    );
    return ChatMessage.fromAssistantResponse(response.data);
  }

  Future<ChatMessage> analyzeOrder({
    String? message,
    String? imageBase64,
  }) async {
    final response = await apiClient.post(
      ApiEndpoints.analyzeOrder,
      data: {
        'message': message,
        'image_base64': imageBase64,
      },
    );
    return ChatMessage.fromAssistantResponse(response.data);
  }

  /// [deadline] is the due date/time the owner chose on the proposal (sent as UTC, unambiguous).
  Future<Map<String, dynamic>> approveAction(String actionId, {DateTime? deadline}) async {
    final endpoint = ApiEndpoints.approveAction.replaceAll('{id}', actionId);
    final response = await apiClient.post(
      endpoint,
      data: deadline == null ? null : {'deadline': deadline.toUtc().toIso8601String()},
    );
    return response.data;
  }

  Future<Map<String, dynamic>> rejectAction(String actionId) async {
    final endpoint = ApiEndpoints.rejectAction.replaceAll('{id}', actionId);
    final response = await apiClient.post(endpoint);
    return response.data;
  }
}
