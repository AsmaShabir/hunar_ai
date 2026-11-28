import '../../../../core/network/api_client.dart';
import '../../../../core/network/api_endpoints.dart';
import '../models/chat_message.dart';

class AssistantRepository {
  final ApiClient apiClient;

  AssistantRepository({required this.apiClient});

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

  Future<Map<String, dynamic>> approveAction(String actionId) async {
    final endpoint = ApiEndpoints.approveAction.replaceAll('{id}', actionId);
    final response = await apiClient.post(endpoint);
    return response.data;
  }

  Future<Map<String, dynamic>> rejectAction(String actionId) async {
    final endpoint = ApiEndpoints.rejectAction.replaceAll('{id}', actionId);
    final response = await apiClient.post(endpoint);
    return response.data;
  }
}
