class ToolSummary {
  final String toolName;
  final String summary;
  final String status;

  ToolSummary({
    required this.toolName,
    required this.summary,
    this.status = 'success',
  });

  factory ToolSummary.fromJson(Map<String, dynamic> json) {
    return ToolSummary(
      toolName: json['tool_name'] ?? '',
      summary: json['summary'] ?? '',
      status: json['status'] ?? 'success',
    );
  }

  Map<String, dynamic> toJson() => {'tool_name': toolName, 'summary': summary, 'status': status};
}

class ActionProposal {
  final String id;
  final String actionType;
  final String status;
  final String summary;
  final Map<String, dynamic> payload;
  final Map<String, dynamic>? supportingCalculations;
  final List<String>? warnings;

  ActionProposal({
    required this.id,
    required this.actionType,
    required this.status,
    required this.summary,
    required this.payload,
    this.supportingCalculations,
    this.warnings,
  });

  factory ActionProposal.fromJson(Map<String, dynamic> json) {
    return ActionProposal(
      id: json['id'] ?? '',
      actionType: json['action_type'] ?? '',
      status: json['status'] ?? 'pending',
      summary: json['summary'] ?? '',
      payload: Map<String, dynamic>.from(json['payload'] ?? {}),
      supportingCalculations: json['supporting_calculations'] != null ? Map<String, dynamic>.from(json['supporting_calculations']) : null,
      warnings: (json['warnings'] as List?)?.map((e) => e.toString()).toList(),
    );
  }

  ActionProposal copyWith({String? status, Map<String, dynamic>? payload}) {
    return ActionProposal(
      id: id,
      actionType: actionType,
      status: status ?? this.status,
      summary: summary,
      payload: payload ?? this.payload,
      supportingCalculations: supportingCalculations,
      warnings: warnings,
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'action_type': actionType,
        'status': status,
        'summary': summary,
        'payload': payload,
        'supporting_calculations': supportingCalculations,
        'warnings': warnings,
      };
}

class ChatMessage {
  final String sender; // 'user' or 'assistant'
  final String text;
  final String? cardType;
  final Map<String, dynamic>? cardData;
  final List<ToolSummary> executedTools;
  final ActionProposal? pendingAction;
  final List<String> suggestions;
  final DateTime timestamp;
  final String? sessionId;

  ChatMessage({
    required this.sender,
    required this.text,
    this.cardType,
    this.cardData,
    this.executedTools = const [],
    this.pendingAction,
    this.suggestions = const [],
    DateTime? timestamp,
    this.sessionId,
  }) : timestamp = timestamp ?? DateTime.now();

  ChatMessage copyWith({ActionProposal? pendingAction, Map<String, dynamic>? cardData}) {
    return ChatMessage(
      sender: sender,
      text: text,
      cardType: cardType,
      cardData: cardData ?? this.cardData,
      executedTools: executedTools,
      pendingAction: pendingAction ?? this.pendingAction,
      suggestions: suggestions,
      timestamp: timestamp,
      sessionId: sessionId,
    );
  }

  factory ChatMessage.fromAssistantResponse(Map<String, dynamic> json) {
    return ChatMessage(
      sender: 'assistant',
      text: json['reply'] ?? '',
      cardType: json['card_type'],
      cardData: json['card_data'] != null ? Map<String, dynamic>.from(json['card_data']) : null,
      executedTools: (json['executed_tools'] as List?)
              ?.map((e) => ToolSummary.fromJson(Map<String, dynamic>.from(e)))
              .toList() ??
          [],
      pendingAction: json['pending_action'] != null
          ? ActionProposal.fromJson(Map<String, dynamic>.from(json['pending_action']))
          : null,
      suggestions: (json['suggestions'] as List?)?.map((e) => e.toString()).toList() ?? [],
      sessionId: json['session_id']?.toString(),
    );
  }

  /// Local persistence format (the API response uses [ChatMessage.fromAssistantResponse]).
  Map<String, dynamic> toJson() => {
        'sender': sender,
        'text': text,
        'card_type': cardType,
        'card_data': cardData,
        'executed_tools': executedTools.map((t) => t.toJson()).toList(),
        'pending_action': pendingAction?.toJson(),
        'suggestions': suggestions,
        'timestamp': timestamp.toIso8601String(),
        'session_id': sessionId,
      };

  factory ChatMessage.fromJson(Map<String, dynamic> json) {
    return ChatMessage(
      sender: json['sender'] ?? 'assistant',
      text: json['text'] ?? '',
      cardType: json['card_type'],
      cardData: json['card_data'] != null ? Map<String, dynamic>.from(json['card_data']) : null,
      executedTools: (json['executed_tools'] as List?)
              ?.map((e) => ToolSummary.fromJson(Map<String, dynamic>.from(e)))
              .toList() ??
          [],
      pendingAction: json['pending_action'] != null
          ? ActionProposal.fromJson(Map<String, dynamic>.from(json['pending_action']))
          : null,
      suggestions: (json['suggestions'] as List?)?.map((e) => e.toString()).toList() ?? [],
      timestamp: DateTime.tryParse(json['timestamp']?.toString() ?? ''),
      sessionId: json['session_id']?.toString(),
    );
  }
}
