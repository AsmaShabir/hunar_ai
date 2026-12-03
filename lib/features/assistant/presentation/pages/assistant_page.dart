import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../core/utils/formatters.dart';
import '../../../../injection/service_locator.dart';
import '../../../../core/network/connectivity_service.dart';
import '../../../../core/widgets/app_toast.dart';
import '../../../../core/widgets/deadline_picker.dart';
import '../bloc/assistant_bloc.dart';
import '../../data/models/chat_message.dart';
import 'package:speech_to_text/speech_to_text.dart' as stt;

class AssistantPage extends StatelessWidget {
  const AssistantPage({super.key});

  @override
  Widget build(BuildContext context) {
    return BlocProvider.value(
      value: getIt<AssistantBloc>(),
      child: const AssistantView(),
    );
  }
}

class AssistantView extends StatefulWidget {
  const AssistantView({super.key});

  @override
  State<AssistantView> createState() => _AssistantViewState();
}

class _AssistantViewState extends State<AssistantView> {
  final TextEditingController _textController = TextEditingController();
  final ScrollController _scrollController = ScrollController();
  final stt.SpeechToText _speech = stt.SpeechToText();
  bool _listening = false;
  bool _urdu = false; // long-press on the mic switches the spoken language

  @override
  void initState() {
    super.initState();
    // Starts (or keeps) the conversation for the signed-in account; the bloc ignores this when
    // a conversation for the same account already exists.
    context.read<AssistantBloc>().add(LoadInitialBriefing());
  }

  @override
  void dispose() {
    _speech.cancel();
    _textController.dispose();
    _scrollController.dispose();
    super.dispose();
  }

  /// Tap the mic, speak, and the words are sent to the assistant when you stop talking.
  Future<void> _toggleVoice() async {
    if (_listening) {
      await _speech.stop(); // the final words arrive in onResult and are sent from there
      return;
    }
    if (context.read<AssistantBloc>().state.isSending) return;
    if (!getIt<ConnectivityService>().isOnline) {
      AppToast.showInfo(context, 'The assistant needs an internet connection.', title: 'Offline Mode');
      return;
    }
    final ready = await _speech.initialize(
      onStatus: (status) {
        if (mounted && (status == 'done' || status == 'notListening')) setState(() => _listening = false);
      },
      onError: (error) {
        if (!mounted) return;
        setState(() => _listening = false);
        final denied = error.errorMsg.contains('permission');
        AppToast.showInfo(
          context,
          denied
              ? 'Allow the microphone for Hunar in your phone settings to talk to the assistant.'
              : 'I could not hear that. Tap the mic and try again.',
          title: 'Voice input',
        );
      },
    );
    if (!mounted) return;
    if (!ready) {
      AppToast.showInfo(
        context,
        'Voice input is not available on this phone. Allow the microphone, or type your message.',
        title: 'Voice input',
      );
      return;
    }
    String? localeId;
    if (_urdu) {
      final locales = await _speech.locales();
      for (final l in locales) {
        if (l.localeId.toLowerCase().startsWith('ur')) localeId = l.localeId;
      }
      if (localeId == null && mounted) {
        AppToast.showInfo(context, 'Urdu voice is not installed on this phone, so I will listen in your phone language.', title: 'Voice input');
      }
    }
    setState(() => _listening = true);
    _textController.clear();
    await _speech.listen(
      onResult: (result) {
        if (!mounted) return;
        _textController.text = result.recognizedWords;
        _textController.selection = TextSelection.collapsed(offset: _textController.text.length);
        if (result.finalResult) {
          setState(() => _listening = false);
          final words = result.recognizedWords.trim();
          if (words.isNotEmpty) _sendMessage(words);
        }
      },
      listenOptions: stt.SpeechListenOptions(
        localeId: localeId,
        listenFor: const Duration(seconds: 30),
        pauseFor: const Duration(seconds: 3),
        partialResults: true,
        cancelOnError: true,
      ),
    );
  }

  void _toggleVoiceLanguage() {
    setState(() => _urdu = !_urdu);
    AppToast.showInfo(
      context,
      _urdu ? 'Voice language: Urdu. Tap the mic and speak.' : 'Voice language: your phone language. Tap the mic and speak.',
      title: 'Voice input',
    );
  }

  void _scrollToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scrollController.hasClients) {
        _scrollController.animateTo(
          _scrollController.position.maxScrollExtent,
          duration: const Duration(milliseconds: 300),
          curve: Curves.easeOut,
        );
      }
    });
  }

  void _sendMessage(String text) {
    if (text.trim().isEmpty) return;
    if (context.read<AssistantBloc>().state.isSending) return;
    final isOnline = getIt<ConnectivityService>().isOnline;
    if (!isOnline) {
      AppToast.showInfo(
        context,
        'Hunar AI assistant requires an internet connection. Offline business management (orders, inventory, customers) remains fully functional.',
        title: 'Offline Mode',
      );
      return;
    }
    context.read<AssistantBloc>().add(SendAssistantMessage(text: text.trim()));
    _textController.clear();
    _scrollToBottom();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.backgroundCream,
      appBar: AppBar(
        title: const Row(
          children: [
            Icon(Icons.auto_awesome, color: AppColors.primaryPlum, size: 22),
            SizedBox(width: 8),
            Text(
              'Hunar Assistant',
              style: TextStyle(
                fontWeight: FontWeight.w800,
                color: AppColors.textPrimary,
                fontSize: 20,
              ),
            ),
          ],
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.document_scanner_outlined, color: AppColors.primaryPlum),
            tooltip: 'Smart Order Scanner',
            onPressed: () => context.push('/scan-order'),
          ),
        ],
      ),
      body: Column(
        children: [
          // Chat message list
          Expanded(
            child: BlocConsumer<AssistantBloc, AssistantState>(
              listener: (context, state) {
                _scrollToBottom();
              },
              builder: (context, state) {
                final messages = state.messages;
                return ListView.builder(
                  controller: _scrollController,
                  padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                  itemCount: messages.length + (state.isSending ? 1 : 0),
                  itemBuilder: (context, index) {
                    if (index == messages.length && state.isSending) {
                      return _buildTypingIndicator();
                    }
                    final msg = messages[index];
                    return _buildMessageItem(context, msg);
                  },
                );
              },
            ),
          ),

          // Suggested prompts chips
          _buildQuickSuggestions(),

          // Input Bar
          _buildInputBar(),
        ],
      ),
    );
  }

  Widget _buildTypingIndicator() {
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      alignment: Alignment.centerLeft,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(18),
          border: Border.all(color: AppColors.border),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.auto_awesome, size: 16, color: AppColors.secondaryOrchid),
            const SizedBox(width: 8),
            Text(
              'Hunar is thinking...',
              style: TextStyle(fontSize: 13, color: AppColors.textSecondary.withValues(alpha: 0.8)),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildMessageItem(BuildContext context, ChatMessage msg) {
    final isUser = msg.sender == 'user';
    if (isUser) {
      return Align(
        alignment: Alignment.centerRight,
        child: Container(
          margin: const EdgeInsets.only(bottom: 12, left: 48),
          padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 14),
          decoration: BoxDecoration(
            color: AppColors.lightLavender,
            borderRadius: const BorderRadius.only(
              topLeft: Radius.circular(20),
              topRight: Radius.circular(20),
              bottomLeft: Radius.circular(20),
              bottomRight: Radius.circular(4),
            ),
          ),
          child: Text(
            msg.text,
            style: const TextStyle(
              fontSize: 15,
              fontWeight: FontWeight.w500,
              color: AppColors.textPrimary,
              height: 1.35,
            ),
          ),
        ),
      );
    }

    // Assistant Message with Structured Card
    return Align(
      alignment: Alignment.centerLeft,
      child: Container(
        margin: const EdgeInsets.only(bottom: 16, right: 24),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Text reply
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 14),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: const BorderRadius.only(
                  topLeft: Radius.circular(4),
                  topRight: Radius.circular(20),
                  bottomLeft: Radius.circular(20),
                  bottomRight: Radius.circular(20),
                ),
                border: Border.all(color: AppColors.border),
              ),
              child: Text(
                msg.text,
                style: const TextStyle(
                  fontSize: 14.5,
                  color: AppColors.textPrimary,
                  height: 1.45,
                ),
              ),
            ),

            // Card content if present
            if (msg.cardType != null && msg.cardData != null) ...[
              const SizedBox(height: 10),
              _renderCard(context, msg.cardType!, msg.cardData!, msg.pendingAction),
            ],

            // Collapsible Agent Activity (Matching Inspiration UI Image 4)
            if (msg.executedTools.isNotEmpty) ...[
              const SizedBox(height: 8),
              _buildCollapsibleActivity(msg.executedTools),
            ],

            // Pending Action Confirmation Button (Human-in-the-loop)
            if (msg.pendingAction != null && msg.pendingAction!.status == 'pending') ...[
              const SizedBox(height: 12),
              _buildActionProposalButton(context, msg.pendingAction!),
            ],
          ],
        ),
      ),
    );
  }

  Widget _renderCard(BuildContext context, String cardType, Map<String, dynamic> data, ActionProposal? pendingAction) {
    if (cardType == 'PaymentCard') {
      return _buildPaymentCard(data);
    } else if (cardType == 'OrderDraftCard') {
      return _buildOrderDraftCard(context, data, pendingAction);
    } else if (cardType == 'PricingCard') {
      return _buildPricingCard(data);
    } else if (cardType == 'ShoppingListCard') {
      return _buildShoppingListCard(context, data);
    }
    return const SizedBox.shrink();
  }

  // Payment Card (Matching Image 3 & 4)
  Widget _buildPaymentCard(Map<String, dynamic> data) {
    final orderNum = data['order_number'] ?? 'Pending Order';
    final amount = (data['amount'] as num?)?.toDouble() ?? 0.0;
    final orderTotal = (data['order_total'] as num?)?.toDouble() ?? amount;
    final remaining = (data['remaining_after'] as num?)?.toDouble() ?? 0.0;

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Order #$orderNum',
            style: const TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w600,
              color: AppColors.textSecondary,
            ),
          ),
          const SizedBox(height: 6),
          Text(
            AppFormatters.formatCurrency(amount),
            style: const TextStyle(
              fontSize: 26,
              fontWeight: FontWeight.w900,
              color: AppColors.textPrimary,
              letterSpacing: -0.4,
            ),
          ),
          const SizedBox(height: 2),
          const Text(
            'Advance payment',
            style: TextStyle(
              fontSize: 13,
              color: AppColors.secondaryOrchid,
              fontWeight: FontWeight.w500,
            ),
          ),
          const SizedBox(height: 16),
          Divider(color: AppColors.border, height: 1),
          const SizedBox(height: 14),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text('Order total', style: TextStyle(color: AppColors.textSecondary, fontSize: 13)),
              Text(AppFormatters.formatCurrency(orderTotal), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
            ],
          ),
          const SizedBox(height: 6),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text('Remaining', style: TextStyle(color: AppColors.textSecondary, fontSize: 13)),
              Text(AppFormatters.formatCurrency(remaining), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13, color: AppColors.primaryPlum)),
            ],
          ),
        ],
      ),
    );
  }

  // Order Draft Card (Matching Image 1 & 2)
  Widget _buildOrderDraftCard(BuildContext context, Map<String, dynamic> data, ActionProposal? pendingAction) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            children: [
              Icon(Icons.cake_outlined, color: AppColors.primaryPlum, size: 20),
              SizedBox(width: 8),
              Text(
                'Extracted Order Proposal',
                style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: AppColors.primaryPlum),
              ),
            ],
          ),
          const SizedBox(height: 14),
          _buildInfoRow('Product', data['product_name'] ?? 'Custom item'),
          _buildInfoRow('Quantity', '${data['quantity'] ?? 1}'),
          _buildInfoRow('Customer', data['customer_name'] ?? 'Customer'),
          _buildInfoRow('Customization', data['customization'] ?? 'Standard'),
          _buildDueRow(context, data, pendingAction),
          _buildInfoRow('Quoted Price', AppFormatters.formatCurrency(data['total_price'] ?? 0)),
          if ((data['advance_payment'] as num? ?? 0) > 0)
            _buildInfoRow('Advance', AppFormatters.formatCurrency(data['advance_payment'] as num)),
        ],
      ),
    );
  }

  /// Due date/time of an order proposal. The assistant never guesses one: when the customer's
  /// message did not say, the owner sets it here before the order can be confirmed.
  Widget _buildDueRow(BuildContext context, Map<String, dynamic> data, ActionProposal? action) {
    final deadline = DateTime.tryParse('${data['deadline'] ?? ''}');
    final canEdit = action != null && action.status == 'pending';
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          const SizedBox(
            width: 110,
            child: Text('Due', style: TextStyle(fontSize: 13, color: AppColors.textSecondary)),
          ),
          Expanded(
            child: deadline != null
                ? Text(
                    AppFormatters.formatDateTime(deadline),
                    style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: AppColors.textPrimary),
                  )
                : const Text(
                    'Not set',
                    style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: AppColors.errorRed),
                  ),
          ),
          if (canEdit)
            TextButton(
              style: TextButton.styleFrom(
                visualDensity: VisualDensity.compact,
                padding: const EdgeInsets.symmetric(horizontal: 8),
                minimumSize: Size.zero,
                tapTargetSize: MaterialTapTargetSize.shrinkWrap,
              ),
              onPressed: () async {
                final hint = DateTime.tryParse('${data['deadline_hint'] ?? ''}');
                final picked = await pickDeadline(context, initial: deadline?.toLocal() ?? hint);
                if (picked != null && context.mounted) {
                  context.read<AssistantBloc>().add(SetProposalDeadline(actionId: action.id, deadline: picked));
                }
              },
              child: Text(
                deadline == null ? 'Set date & time' : 'Change',
                style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: AppColors.primaryPlum),
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildPricingCard(Map<String, dynamic> data) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Smart Pricing Analysis', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: AppColors.primaryPlum)),
          const SizedBox(height: 12),
          _buildInfoRow('Total Cost', AppFormatters.formatCurrency(data['total_cost'] ?? 0)),
          _buildInfoRow('Recommended Price', AppFormatters.formatCurrency(data['rounded_price'] ?? 0)),
          _buildInfoRow('Estimated Profit', AppFormatters.formatCurrency(data['estimated_profit'] ?? 0)),
          _buildInfoRow('Actual Margin', '${data['actual_margin_percent'] ?? 40}%'),
        ],
      ),
    );
  }

  Widget _buildShoppingListCard(BuildContext context, Map<String, dynamic> data) {
    final items = (data['items'] as List?) ?? [];
    final totalCost = (data['estimated_total_cost'] ?? data['total_estimated_cost'] ?? 0) as num;
    num shortageOf(dynamic it) => (it['shortage_quantity'] ?? it['shortage'] ?? 0) as num;
    String fmt(num n) => n % 1 == 0 ? n.toInt().toString() : n.toStringAsFixed(1);

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text('Required Ingredients', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
              if (totalCost > 0)
                Text(AppFormatters.formatCurrency(totalCost), style: const TextStyle(fontWeight: FontWeight.bold, color: AppColors.primaryPlum)),
            ],
          ),
          const SizedBox(height: 10),
          ...items.take(5).map((it) {
            final short = shortageOf(it);
            final unit = it['unit'] ?? '';
            final need = it['required_quantity'];
            return Padding(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: Text(
                      '• ${it['material_name'] ?? it['name'] ?? 'Item'}${need is num ? '  (need ${fmt(need)} $unit)' : ''}',
                      style: const TextStyle(fontSize: 13),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Text(
                    short > 0 ? 'Buy ${fmt(short)} $unit' : 'In stock ✓',
                    style: TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w600,
                      color: short > 0 ? AppColors.errorRed : AppColors.successEmerald,
                    ),
                  ),
                ],
              ),
            );
          }),
          if (items.length > 5)
            Padding(
              padding: const EdgeInsets.only(top: 2),
              child: Text('+ ${items.length - 5} more', style: const TextStyle(fontSize: 12, color: AppColors.textSecondary)),
            ),
          const SizedBox(height: 12),
          OutlinedButton(
            onPressed: () => context.push('/shopping-list'),
            child: const Text('View Full Shopping List'),
          ),
        ],
      ),
    );
  }

  Widget _buildInfoRow(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 110,
            child: Text(label, style: const TextStyle(fontSize: 13, color: AppColors.textSecondary)),
          ),
          Expanded(
            child: Text(value, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: AppColors.textPrimary)),
          ),
        ],
      ),
    );
  }

  // Collapsible Agent Activity (Matching Image 4)
  Widget _buildCollapsibleActivity(List<ToolSummary> tools) {
    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      child: Theme(
        data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
        child: ExpansionTile(
          initiallyExpanded: true,
          dense: true,
          leading: const Icon(Icons.hub_outlined, size: 18, color: AppColors.secondaryOrchid),
          title: const Text(
            'Agent activity',
            style: TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w700,
              color: AppColors.textPrimary,
            ),
          ),
          childrenPadding: const EdgeInsets.only(left: 16, right: 16, bottom: 12),
          children: tools.map((t) {
            return Padding(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Row(
                children: [
                  const Icon(Icons.check_circle_rounded, size: 16, color: AppColors.successEmerald),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      t.summary,
                      style: const TextStyle(
                        fontSize: 12.5,
                        color: AppColors.textPrimary,
                        fontWeight: FontWeight.w500,
                      ),
                    ),
                  ),
                ],
              ),
            );
          }).toList(),
        ),
      ),
    );
  }

  // Human-in-the-loop Confirmation Button (Matching Image 4)
  Widget _buildActionProposalButton(BuildContext context, ActionProposal action) {
    // An order cannot be confirmed until it has a due date and time
    final needsDeadline = action.actionType == 'CREATE_ORDER' &&
        DateTime.tryParse('${action.payload['deadline'] ?? ''}') == null;
    return Column(
      children: [
        ElevatedButton(
          onPressed: needsDeadline
              ? null
              : () {
                  context.read<AssistantBloc>().add(ApproveProposalAction(actionId: action.id));
                },
          style: ElevatedButton.styleFrom(
            backgroundColor: AppColors.primaryPlum,
            minimumSize: const Size.fromHeight(50),
          ),
          child: Text(
            action.actionType == 'RECORD_PAYMENT' ? 'Confirm payment record' : 'Confirm & Save Order',
            style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700),
          ),
        ),
        if (needsDeadline)
          const Padding(
            padding: EdgeInsets.only(top: 6),
            child: Text(
              'Set the due date & time above to confirm.',
              style: TextStyle(fontSize: 12, color: AppColors.textSecondary),
            ),
          ),
        const SizedBox(height: 6),
        TextButton(
          onPressed: () {
            context.read<AssistantBloc>().add(RejectProposalAction(actionId: action.id));
          },
          child: const Text('Cancel / Decline Proposal', style: TextStyle(color: AppColors.errorRed, fontSize: 13)),
        ),
      ],
    );
  }

  Widget _buildQuickSuggestions() {
    // Generic, business-category-agnostic quick prompts
    final suggestions = [
      "Show me today's orders",
      "Mera pending payment kya hai?",
      "Kal ke orders ke liye kya khareedna hoga?",
      "Calculate price for 2500 cost 40% margin",
    ];

    return Container(
      height: 40,
      margin: const EdgeInsets.only(bottom: 6),
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 16),
        itemCount: suggestions.length,
        separatorBuilder: (context, index) => const SizedBox(width: 8),
        itemBuilder: (context, index) {
          final s = suggestions[index];
          return ActionChip(
            label: Text(s, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w500)),
            backgroundColor: Colors.white,
            side: const BorderSide(color: AppColors.border),
            onPressed: () => _sendMessage(s),
          );
        },
      ),
    );
  }

  Widget _buildInputBar() {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      decoration: BoxDecoration(
        color: Colors.white,
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.04),
            blurRadius: 10,
            offset: const Offset(0, -2),
          ),
        ],
      ),
      child: SafeArea(
        child: Row(
          children: [
            IconButton(
              icon: const Icon(Icons.add_photo_alternate_outlined, color: AppColors.primaryPlum),
              onPressed: () => context.push('/scan-order'),
            ),
            Expanded(
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 14),
                decoration: BoxDecoration(
                  color: AppColors.backgroundCream,
                  borderRadius: BorderRadius.circular(24),
                ),
                child: TextField(
                  controller: _textController,
                  textInputAction: TextInputAction.send,
                  onSubmitted: _sendMessage,
                  decoration: InputDecoration(
                    hintText: _listening ? 'Listening... speak now' : 'Ask Hunar...',
                    hintStyle: const TextStyle(fontSize: 14, color: AppColors.textMuted),
                    // The app theme gives every field a white fill and outline; this one sits inside its own pill
                    filled: false,
                    border: InputBorder.none,
                    enabledBorder: InputBorder.none,
                    focusedBorder: InputBorder.none,
                    isDense: true,
                    contentPadding: const EdgeInsets.symmetric(vertical: 12),
                  ),
                ),
              ),
            ),
            const SizedBox(width: 6),
            GestureDetector(
              onLongPress: _toggleVoiceLanguage,
              child: Container(
                decoration: BoxDecoration(
                  color: _listening ? AppColors.errorRed : AppColors.primaryPlum,
                  shape: BoxShape.circle,
                ),
                child: IconButton(
                  tooltip: _listening ? 'Stop listening' : 'Speak to the assistant (hold to change language)',
                  icon: Icon(_listening ? Icons.stop_rounded : Icons.mic, color: Colors.white, size: 20),
                  onPressed: _toggleVoice,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
