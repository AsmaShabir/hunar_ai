import 'dart:io';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:image_picker/image_picker.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../core/utils/formatters.dart';
import '../../../../core/widgets/app_toast.dart';
import '../../../../core/widgets/deadline_picker.dart';
import '../../../../injection/service_locator.dart';
import '../../../assistant/data/repositories/assistant_repository.dart';
import '../../data/repositories/orders_repository.dart';

class SmartScannerPage extends StatefulWidget {
  const SmartScannerPage({super.key});

  @override
  State<SmartScannerPage> createState() => _SmartScannerPageState();
}

class _SmartScannerPageState extends State<SmartScannerPage> {
  final TextEditingController _messageController = TextEditingController();
  File? _selectedImage;
  bool _isAnalyzing = false;
  Map<String, dynamic>? _extractedData;
  String? _actionProposalId;
  List<String> _warnings = const [];
  DateTime? _deadline; // only what the message stated, or what the owner picked - never guessed

  Future<void> _pickImage() async {
    final picker = ImagePicker();
    final picked = await picker.pickImage(source: ImageSource.gallery);
    if (picked != null) {
      setState(() {
        _selectedImage = File(picked.path);
      });
      if (mounted) {
        AppToast.showInfo(context, 'Screenshot attached. Tap "Extract with Hunar AI".');
      }
    }
  }

  void _loadDemoSample() {
    setState(() {
      _messageController.text =
          "Assalam o Alaikum, mujhe 2 pound fresh pineapple cake chahiye Saturday sham 6 bje. Customer: Ali Raza 03217654321.";
    });
    AppToast.showInfo(context, 'Sample inquiry loaded into text field.');
  }

  Future<void> _analyzeMessage() async {
    final text = _messageController.text.trim();
    if (text.isEmpty && _selectedImage == null) {
      AppToast.showInfo(context, 'Please enter a customer message or attach a screenshot first.');
      return;
    }

    setState(() => _isAnalyzing = true);
    try {
      String? imageBase64;
      if (_selectedImage != null) {
        final bytes = await _selectedImage!.readAsBytes();
        imageBase64 = base64Encode(bytes);
      }
      final repo = getIt<AssistantRepository>();
      final reply = await repo.analyzeOrder(
        message: text.isNotEmpty ? text : 'Extract customer inquiry details from this screenshot',
        imageBase64: imageBase64,
      );
      final data = reply.cardData ?? reply.pendingAction?.payload;
      
      if (data == null) {
        // The assistant explains why (e.g. it cannot read screenshots right now); show that, not a generic error
        final why = reply.text.trim();
        throw Exception(why.isNotEmpty ? why : 'Could not extract order details. Please ensure item name and details are mentioned.');
      }

      setState(() {
        _extractedData = Map<String, dynamic>.from(data);
        _actionProposalId = reply.pendingAction?.id;
        _warnings = reply.pendingAction?.warnings ?? const [];
        _deadline = DateTime.tryParse(data['deadline']?.toString() ?? '')?.toLocal();
        _isAnalyzing = false;
      });
      if (mounted) {
        AppToast.showSuccess(context, 'Customer requirements extracted successfully!');
      }
    } catch (e) {
      setState(() {
        _isAnalyzing = false;
      });
      if (mounted) {
        AppToast.showError(context, e);
      }
    }
  }

  Future<void> _chooseDeadline() async {
    final hint = DateTime.tryParse(_extractedData?['deadline_hint']?.toString() ?? '');
    final picked = await pickDeadline(context, initial: _deadline ?? hint);
    if (picked != null && mounted) setState(() => _deadline = picked);
  }

  Future<void> _confirmAndCreateOrder() async {
    if (_extractedData == null) return;
    final deadline = _deadline;
    if (deadline == null) {
      AppToast.showInfo(context, 'Please set the order\'s due date and time first.', title: 'Due date needed');
      return;
    }
    setState(() => _isAnalyzing = true);

    try {
      bool handled = false;
      if (_actionProposalId != null) {
        // If approval fails, tell the owner. Quietly creating a different order from default values here
        // could duplicate an order the server may already have saved.
        final repo = getIt<AssistantRepository>();
        await repo.approveAction(_actionProposalId!, deadline: deadline);
        handled = true;
      }

      if (!handled) {
        final ordersRepo = getIt<OrdersRepository>();
        final createdOrder = await ordersRepo.createOrder(
          customerName: _extractedData!['customer_name'] ?? 'Customer',
          deadline: deadline,
          items: [
            {
              'product_id': 1,
              'quantity': (_extractedData!['quantity'] as num?)?.toDouble() ?? 1.0,
              'unit_price': (_extractedData!['total_price'] as num?)?.toDouble() ?? 3000.0,
              'estimated_unit_cost': (_extractedData!['cost_estimate'] as num?)?.toDouble() ?? 1500.0,
              'notes': _extractedData!['customization'] ?? 'Custom order',
            }
          ],
          customization: _extractedData!['customization'],
          deliveryMethod: 'Pickup',
          advancePayment: (_extractedData!['advance_payment'] as num?)?.toDouble() ?? 0.0,
        );

        if (mounted) {
          if (createdOrder.syncStatus == 'pending_sync') {
            AppToast.showInfo(
              context,
              'Offline: Order draft saved locally in SQLite! It will sync automatically when online.',
              title: 'Draft Saved Offline',
            );
          } else {
            AppToast.showSuccess(
              context,
              'Order confirmed and saved to database! Materials reserved.',
              title: 'Order Confirmed',
            );
          }
          context.go('/orders');
        }
        return;
      }

      if (mounted) {
        AppToast.showSuccess(
          context,
          'Order confirmed and saved to database! Materials reserved.',
          title: 'Order Confirmed',
        );
        context.go('/orders');
      }
    } catch (e) {
      if (mounted) {
        AppToast.showError(context, e, title: 'Could not create order');
      }
    } finally {
      if (mounted) setState(() => _isAnalyzing = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.backgroundCream,
      appBar: AppBar(
        title: const Text(
          'Scan order',
          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 18),
        ),
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Extract customer order upload area (Matching Image 1)
            InkWell(
              onTap: _pickImage,
              borderRadius: BorderRadius.circular(22),
              child: Container(
                width: double.infinity,
                padding: const EdgeInsets.symmetric(vertical: 36, horizontal: 20),
                decoration: BoxDecoration(
                  color: AppColors.lightLavender.withValues(alpha: 0.6),
                  borderRadius: BorderRadius.circular(22),
                  border: Border.all(
                    color: AppColors.secondaryOrchid.withValues(alpha: 0.4),
                    style: BorderStyle.solid,
                    width: 1.5,
                  ),
                ),
                child: Column(
                  children: [
                    if (_selectedImage != null) ...[
                      ClipRRect(
                        borderRadius: BorderRadius.circular(12),
                        child: Image.file(_selectedImage!, height: 120, fit: BoxFit.cover),
                      ),
                      const SizedBox(height: 12),
                    ] else ...[
                      const Icon(
                        Icons.filter_center_focus_rounded,
                        size: 38,
                        color: AppColors.secondaryOrchid,
                      ),
                      const SizedBox(height: 12),
                    ],
                    const Text(
                      'Extract customer order',
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w700,
                        color: AppColors.primaryPlum,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      _selectedImage != null ? 'Tap to change screenshot' : 'Upload screenshot or inquiry photo',
                      style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),

            // Demo prompt button
            Align(
              alignment: Alignment.centerRight,
              child: TextButton.icon(
                onPressed: _loadDemoSample,
                icon: const Icon(Icons.bolt, color: AppColors.accentGold, size: 18),
                label: const Text(
                  'Load WhatsApp Demo Inquiry',
                  style: TextStyle(color: AppColors.primaryPlum, fontWeight: FontWeight.bold, fontSize: 13),
                ),
              ),
            ),
            const SizedBox(height: 8),

            // Customer message box (Matching Image 1: Soft green / pastel pill)
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: const Color(0xFFE8F5E9),
                borderRadius: BorderRadius.circular(18),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Customer message',
                    style: TextStyle(
                      fontSize: 12.5,
                      fontWeight: FontWeight.w600,
                      color: Color(0xFF2E7D32),
                    ),
                  ),
                  const SizedBox(height: 6),
                  TextField(
                    controller: _messageController,
                    maxLines: 3,
                    style: const TextStyle(fontSize: 14, color: AppColors.textPrimary, height: 1.35),
                    decoration: const InputDecoration(
                      // The theme gives fields a white fill and outline; here the green card is the field
                      filled: false,
                      border: InputBorder.none,
                      enabledBorder: InputBorder.none,
                      focusedBorder: InputBorder.none,
                      contentPadding: EdgeInsets.zero,
                      isDense: true,
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 18),

            // Action button to extract
            if (_extractedData == null)
              ElevatedButton(
                onPressed: _isAnalyzing ? null : _analyzeMessage,
                child: _isAnalyzing
                    ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2))
                    : const Text('Extract with Hunar AI'),
              ),

            // Extracted Information Card (Matching Image 1 & 2)
            if (_extractedData != null) ...[
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(22),
                  border: Border.all(color: AppColors.border),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(
                          'Extracted information',
                          style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: AppColors.primaryPlum),
                        ),
                        Icon(Icons.check_circle_rounded, color: AppColors.successEmerald, size: 18),
                      ],
                    ),
                    const SizedBox(height: 14),
                    _buildExtractedRow('Product', _extractedData!['product_name']?.toString() ?? 'Custom Item'),
                    _buildExtractedRow('Quantity / Units', '${_extractedData!['quantity'] ?? 1}'),
                    _buildExtractedRow('Customization / Note', _extractedData!['customization']?.toString() ?? 'Standard'),
                    _buildDeadlineRow(),
                    _buildExtractedRow('Customer', _extractedData!['customer_name']?.toString() ?? 'Customer'),
                    _buildExtractedRow(
                      'Recommended Price',
                      AppFormatters.formatCurrency((_extractedData!['total_price'] as num?)?.toDouble() ?? 0.0),
                    ),
                    const SizedBox(height: 14),
                    const Divider(color: AppColors.border, height: 1),
                    const SizedBox(height: 14),
                    if (_warnings.isEmpty)
                      const Row(
                        children: [
                          Icon(Icons.check_circle_outline, color: AppColors.successEmerald, size: 16),
                          SizedBox(width: 6),
                          Text(
                            'Parsed dynamically from live message text',
                            style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: AppColors.successEmerald),
                          ),
                        ],
                      )
                    else
                      // Anything the assistant is unsure about (estimated price, extra items) is shown, not hidden
                      for (final w in _warnings)
                        Padding(
                          padding: const EdgeInsets.only(bottom: 6),
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Icon(Icons.info_outline, color: AppColors.warningAmber, size: 16),
                              const SizedBox(width: 6),
                              Expanded(
                                child: Text(
                                  w,
                                  style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: AppColors.warningAmber),
                                ),
                              ),
                            ],
                          ),
                        ),
                  ],
                ),
              ),
              const SizedBox(height: 24),

              // Review order / Confirm Button (Matching Image 2)
              ElevatedButton(
                onPressed: _isAnalyzing ? null : _confirmAndCreateOrder,
                style: ElevatedButton.styleFrom(
                  backgroundColor: AppColors.primaryPlum,
                  minimumSize: const Size.fromHeight(54),
                ),
                child: _isAnalyzing
                    ? const CircularProgressIndicator(color: Colors.white)
                    : const Text(
                        'Review & Confirm Order',
                        style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                      ),
              ),
            ],
            const SizedBox(height: 30),
          ],
        ),
      ),
    );
  }

  Widget _buildDeadlineRow() {
    final deadline = _deadline;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 5),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Deadline',
                  style: TextStyle(fontSize: 12, color: AppColors.textSecondary, fontWeight: FontWeight.w500),
                ),
                const SizedBox(height: 2),
                Text(
                  deadline != null ? AppFormatters.formatDateTime(deadline) : 'Not set - please choose',
                  style: TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w700,
                    color: deadline != null ? AppColors.textPrimary : AppColors.errorRed,
                  ),
                ),
              ],
            ),
          ),
          TextButton(
            onPressed: _chooseDeadline,
            child: Text(
              deadline == null ? 'Set date & time' : 'Change',
              style: const TextStyle(fontWeight: FontWeight.w700, color: AppColors.primaryPlum),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildExtractedRow(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 5),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            style: const TextStyle(fontSize: 12, color: AppColors.textSecondary, fontWeight: FontWeight.w500),
          ),
          const SizedBox(height: 2),
          Text(
            value,
            style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
          ),
        ],
      ),
    );
  }
}
