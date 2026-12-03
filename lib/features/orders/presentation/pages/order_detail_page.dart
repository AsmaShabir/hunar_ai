import 'package:flutter/material.dart';
import 'package:printing/printing.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import '../../../../core/constants/app_colors.dart';
import '../../../../core/network/api_client.dart';
import '../../../../core/utils/formatters.dart';
import '../../../../core/widgets/app_toast.dart';
import '../../../../injection/service_locator.dart';
import '../../data/models/order_model.dart';
import '../../data/repositories/orders_repository.dart';
import '../../../finance/data/repositories/finance_repository.dart';

class OrderDetailPage extends StatefulWidget {
  final int orderId;

  const OrderDetailPage({super.key, required this.orderId});

  @override
  State<OrderDetailPage> createState() => _OrderDetailPageState();
}

class _OrderDetailPageState extends State<OrderDetailPage> {
  OrderModel? _order;
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _fetchOrder();
  }

  Future<void> _fetchOrder() async {
    setState(() => _isLoading = true);
    try {
      final repo = getIt<OrdersRepository>();
      final data = await repo.getOrderById(widget.orderId);
      setState(() {
        _order = data;
        _isLoading = false;
      });
    } catch (e) {
      setState(() => _isLoading = false);
    }
  }

  Future<void> _updateStatus(String status) async {
    try {
      final repo = getIt<OrdersRepository>();
      final updated = await repo.updateOrderStatus(widget.orderId, status);
      setState(() => _order = updated);
      if (mounted) {
        AppToast.showSuccess(context, 'Order status updated to $status');
      }
    } catch (e) {
      if (mounted) {
        AppToast.showError(context, e);
      }
    }
  }

  Future<void> _generateAndPrintPdf() async {
    if (_order == null) return;
    final pdf = pw.Document();
    // The invoice carries the owner's own business name; offline or on any failure it falls back to "Invoice".
    var businessName = 'Invoice';
    try {
      final res = await getIt<ApiClient>().get('/business/profile');
      final name = res.data?['business_name']?.toString().trim();
      if (name != null && name.isNotEmpty && name != 'My Business') businessName = name;
    } catch (_) {}

    pdf.addPage(
      pw.Page(
        pageFormat: PdfPageFormat.a4,
        build: (pw.Context context) {
          return pw.Padding(
            padding: const pw.EdgeInsets.all(32),
            child: pw.Column(
              crossAxisAlignment: pw.CrossAxisAlignment.start,
              children: [
                pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Column(
                      crossAxisAlignment: pw.CrossAxisAlignment.start,
                      children: [
                        pw.Text(businessName, style: pw.TextStyle(fontSize: 22, fontWeight: pw.FontWeight.bold, color: PdfColors.purple900)),
                        pw.Text('Your talent. Our intelligence.', style: const pw.TextStyle(fontSize: 11, color: PdfColors.grey700)),
                      ],
                    ),
                    pw.Column(
                      crossAxisAlignment: pw.CrossAxisAlignment.end,
                      children: [
                        pw.Text('INVOICE / RECEIPT', style: pw.TextStyle(fontSize: 16, fontWeight: pw.FontWeight.bold)),
                        pw.Text('#${_order!.orderNumber}', style: const pw.TextStyle(fontSize: 12, color: PdfColors.grey700)),
                        pw.Text(AppFormatters.formatDate(_order!.deadline), style: const pw.TextStyle(fontSize: 10, color: PdfColors.grey700)),
                      ],
                    ),
                  ],
                ),
                pw.SizedBox(height: 24),
                pw.Divider(color: PdfColors.grey400),
                pw.SizedBox(height: 12),
                pw.Text('Billed To: ${_order!.customerName}', style: pw.TextStyle(fontSize: 14, fontWeight: pw.FontWeight.bold)),
                if (_order!.customerPhone != null) pw.Text('Phone: ${_order!.customerPhone!}'),
                if (_order!.customization != null) pw.Text('Notes: ${_order!.customization!}'),
                pw.SizedBox(height: 20),
                pw.TableHelper.fromTextArray(
                  headers: ['Item', 'Qty', 'Unit Price', 'Total'],
                  data: _order!.items.map((it) => [
                    it.productName,
                    it.quantity.toString(),
                    AppFormatters.formatCurrency(it.unitPrice),
                    AppFormatters.formatCurrency(it.unitPrice * it.quantity),
                  ]).toList(),
                  headerStyle: pw.TextStyle(fontWeight: pw.FontWeight.bold, color: PdfColors.white),
                  headerDecoration: const pw.BoxDecoration(color: PdfColors.purple900),
                  cellHeight: 30,
                  cellAlignments: {
                    0: pw.Alignment.centerLeft,
                    1: pw.Alignment.center,
                    2: pw.Alignment.centerRight,
                    3: pw.Alignment.centerRight,
                  },
                ),
                pw.SizedBox(height: 20),
                pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.end,
                  children: [
                    pw.Column(
                      crossAxisAlignment: pw.CrossAxisAlignment.end,
                      children: [
                        pw.Text('Subtotal: ${AppFormatters.formatCurrency(_order!.totalAmount)}', style: pw.TextStyle(fontWeight: pw.FontWeight.bold)),
                        pw.Text('Paid: ${AppFormatters.formatCurrency(_order!.paidAmount)}', style: const pw.TextStyle(color: PdfColors.green800)),
                        pw.Text('Balance Due: ${AppFormatters.formatCurrency(_order!.remainingBalance)}', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 14, color: _order!.remainingBalance > 0 ? PdfColors.red800 : PdfColors.green800)),
                      ],
                    ),
                  ],
                ),
                pw.Spacer(),
                pw.Center(
                  child: pw.Text('Thank you for supporting homemade craftsmanship!', style: const pw.TextStyle(fontSize: 10, color: PdfColors.grey600)),
                ),
              ],
            ),
          );
        },
      ),
    );

    await Printing.layoutPdf(
      onLayout: (PdfPageFormat format) async => pdf.save(),
      name: 'Invoice-${_order!.orderNumber}.pdf',
    );
  }

  void _showRecordPaymentSheet() {
    final amtController = TextEditingController(text: _order?.remainingBalance.toInt().toString());
    String method = 'Cash';
    String? amountError;

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(24))),
      builder: (ctx) {
        return StatefulBuilder(
          builder: (ctx, setSheetState) {
            return Padding(
              padding: EdgeInsets.only(
                left: 24,
                right: 24,
                top: 24,
                bottom: MediaQuery.of(ctx).viewInsets.bottom + 24,
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Record Payment for ${_order?.orderNumber}', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
                  const SizedBox(height: 8),
                  Text('Remaining balance: ${AppFormatters.formatCurrency(_order?.remainingBalance ?? 0)}', style: const TextStyle(color: AppColors.primaryPlum, fontWeight: FontWeight.w600)),
                  const SizedBox(height: 18),
                  TextField(
                    controller: amtController,
                    keyboardType: TextInputType.number,
                    decoration: InputDecoration(labelText: 'Amount (PKR)', prefixText: 'Rs. ', errorText: amountError),
                  ),
                  const SizedBox(height: 14),
                  DropdownButtonFormField<String>(
                    initialValue: method,
                    decoration: const InputDecoration(labelText: 'Payment Method'),
                    items: ['Cash', 'Easypaisa', 'JazzCash', 'Bank Transfer', 'Other'].map((m) => DropdownMenuItem(value: m, child: Text(m))).toList(),
                    onChanged: (val) {
                      if (val != null) setSheetState(() => method = val);
                    },
                  ),
                  const SizedBox(height: 22),
                  ElevatedButton(
                    onPressed: () async {
                      final amt = double.tryParse(amtController.text.trim()) ?? 0.0;
                      final remaining = _order?.remainingBalance ?? 0;
                      if (amt <= 0) {
                        setSheetState(() => amountError = 'Enter an amount above 0');
                        return;
                      }
                      if (amt > remaining + 0.01) {
                        setSheetState(() => amountError = 'More than the remaining ${AppFormatters.formatCurrency(remaining)}');
                        return;
                      }
                      Navigator.pop(ctx);
                      try {
                        final finRepo = getIt<FinanceRepository>();
                        await finRepo.recordPayment(orderId: widget.orderId, amount: amt, method: method);
                        if (mounted) AppToast.showSuccess(context, 'Payment of ${AppFormatters.formatCurrency(amt)} recorded.');
                      } catch (e) {
                        if (mounted) AppToast.showError(context, e);
                      }
                      _fetchOrder();
                    },
                    child: const Text('Save Payment Record'),
                  ),
                ],
              ),
            );
          },
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    if (_isLoading) {
      return const Scaffold(body: Center(child: CircularProgressIndicator(color: AppColors.primaryPlum)));
    }
    if (_order == null) {
      return Scaffold(
        appBar: AppBar(),
        body: const Center(child: Text('Order not found')),
      );
    }

    final o = _order!;

    return Scaffold(
      backgroundColor: AppColors.backgroundCream,
      appBar: AppBar(
        title: Text(o.orderNumber, style: const TextStyle(fontWeight: FontWeight.bold)),
        actions: [
          IconButton(
            icon: const Icon(Icons.picture_as_pdf_outlined, color: AppColors.primaryPlum),
            tooltip: 'Generate PDF Invoice',
            onPressed: _generateAndPrintPdf,
          ),
        ],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Status and Customer Card
            Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(22),
                border: Border.all(color: AppColors.border),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(o.customerName, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.bold)),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                        decoration: BoxDecoration(
                          color: AppColors.primaryPlum.withValues(alpha: 0.12),
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: Text(o.status, style: const TextStyle(color: AppColors.primaryPlum, fontWeight: FontWeight.bold)),
                      ),
                    ],
                  ),
                  if (o.customerPhone != null) ...[
                    const SizedBox(height: 4),
                    Text(o.customerPhone!, style: const TextStyle(color: AppColors.textSecondary, fontSize: 13)),
                  ],
                  if (o.customization != null) ...[
                    const SizedBox(height: 10),
                    Text('Customization: ${o.customization}', style: const TextStyle(fontSize: 13, color: AppColors.textPrimary)),
                  ],
                  const SizedBox(height: 14),
                  Row(
                    children: [
                      const Icon(Icons.calendar_today, size: 14, color: AppColors.textMuted),
                      const SizedBox(width: 6),
                      Text('Due: ${AppFormatters.formatDateTime(o.deadline)}', style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 16),

            // Financial Summary Card
            Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(22),
                border: Border.all(color: AppColors.border),
              ),
              child: Column(
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text('Total Amount', style: TextStyle(color: AppColors.textSecondary)),
                      Text(AppFormatters.formatCurrency(o.totalAmount), style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text('Amount Received', style: TextStyle(color: AppColors.textSecondary)),
                      Text(AppFormatters.formatCurrency(o.paidAmount), style: const TextStyle(fontWeight: FontWeight.bold, color: AppColors.successEmerald)),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Divider(color: AppColors.border),
                  const SizedBox(height: 8),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text('Remaining Balance', style: TextStyle(fontWeight: FontWeight.bold)),
                      Text(AppFormatters.formatCurrency(o.remainingBalance), style: const TextStyle(fontWeight: FontWeight.bold, color: AppColors.primaryPlum, fontSize: 16)),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 20),

            // Quick Status Changer
            const Text('Update Order Status', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
            const SizedBox(height: 10),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: ['Confirmed', 'In Progress', 'Ready', 'Delivered', 'Cancelled'].map((s) {
                final isCurrent = s == o.status;
                return ChoiceChip(
                  label: Text(s),
                  selected: isCurrent,
                  selectedColor: AppColors.primaryPlum,
                  labelStyle: TextStyle(color: isCurrent ? Colors.white : AppColors.textPrimary, fontWeight: FontWeight.w600, fontSize: 12),
                  onSelected: (val) {
                    if (val && !isCurrent) _updateStatus(s);
                  },
                );
              }).toList(),
            ),
            const SizedBox(height: 24),

            // Action Buttons
            Row(
              children: [
                Expanded(
                  child: ElevatedButton.icon(
                    onPressed: _showRecordPaymentSheet,
                    icon: const Icon(Icons.payment, size: 18),
                    label: const Text('Record Payment'),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: _generateAndPrintPdf,
                    icon: const Icon(Icons.print, size: 18),
                    label: const Text('Print Invoice'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 30),
          ],
        ),
      ),
    );
  }
}
