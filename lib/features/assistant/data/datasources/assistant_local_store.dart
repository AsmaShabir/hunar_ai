import 'dart:convert';
import 'package:shared_preferences/shared_preferences.dart';
import '../models/chat_message.dart';

/// A saved conversation for one account.
class ChatHistory {
  final String? sessionId;
  final List<ChatMessage> messages;

  const ChatHistory({this.sessionId, required this.messages});
}

/// Keeps each account's assistant conversation on the device so it survives signing out and in
/// again (and app restarts). History is stored per user id, so accounts never see each other's chat.
class AssistantLocalStore {
  static const int maxMessages = 60;

  String _key(String uid) => 'hunar_assistant_chat_$uid';

  Future<ChatHistory?> load(String uid) async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(_key(uid));
    if (raw == null) return null;
    final json = jsonDecode(raw) as Map<String, dynamic>;
    final messages = (json['messages'] as List)
        .map((e) => ChatMessage.fromJson(Map<String, dynamic>.from(e)))
        .toList();
    return ChatHistory(sessionId: json['session_id']?.toString(), messages: messages);
  }

  Future<void> save(String uid, ChatHistory history) async {
    final prefs = await SharedPreferences.getInstance();
    final recent = history.messages.length > maxMessages
        ? history.messages.sublist(history.messages.length - maxMessages)
        : history.messages;
    await prefs.setString(
      _key(uid),
      jsonEncode({'session_id': history.sessionId, 'messages': recent.map((m) => m.toJson()).toList()}),
    );
  }
}
