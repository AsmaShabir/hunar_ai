import 'package:flutter/material.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../core/utils/formatters.dart';
import '../../../../injection/service_locator.dart';
import '../../data/repositories/finance_repository.dart';
import '../../data/models/finance_models.dart';

class PricingCalculatorPage extends StatefulWidget {
  const PricingCalculatorPage({super.key});

  @override
  State<PricingCalculatorPage> createState() => _PricingCalculatorPageState();
}

class _PricingCalculatorPageState extends State<PricingCalculatorPage> {
  final _ingredientsController = TextEditingController(text: '1800');
  final _packagingController = TextEditingController(text: '200');
  final _utilitiesController = TextEditingController(text: '150');
  final _labourController = TextEditingController(text: '150');
  double _desiredMargin = 40.0;

  PricingResult? _result;

  @override
  void initState() {
    super.initState();
    _calculate();
  }

  Future<void> _calculate() async {
    final ing = double.tryParse(_ingredientsController.text) ?? 0.0;
    final pkg = double.tryParse(_packagingController.text) ?? 0.0;
    final utl = double.tryParse(_utilitiesController.text) ?? 0.0;
    final lbr = double.tryParse(_labourController.text) ?? 0.0;
    if (ing < 0 || pkg < 0 || utl < 0 || lbr < 0) {
      // A cost below zero makes no sense; the fields show the message and no price is calculated
      if (mounted) setState(() => _result = null);
      return;
    }

    try {
      final repo = getIt<FinanceRepository>();
      final res = await repo.calculatePrice(
        ingredientsCost: ing,
        packagingCost: pkg,
        utilitiesCost: utl,
        labourCost: lbr,
        desiredMargin: _desiredMargin,
      );
      if (!mounted) return;
      setState(() {
        _result = res;
      });
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.backgroundCream,
      appBar: AppBar(
        title: const Text('Smart Pricing Calculator', style: TextStyle(fontWeight: FontWeight.bold)),
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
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
                  const Text('Production Costs', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                  const SizedBox(height: 16),
                  _buildInputField('Ingredients Cost', _ingredientsController),
                  const SizedBox(height: 12),
                  _buildInputField('Packaging (Boxes & Ribbons)', _packagingController),
                  const SizedBox(height: 12),
                  _buildInputField('Electricity & Gas Allocation', _utilitiesController),
                  const SizedBox(height: 12),
                  _buildInputField('Labour & Effort Compensation', _labourController),
                  const SizedBox(height: 18),
                  Text('Desired Profit Margin: ${_desiredMargin.toInt()}%', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13.5)),
                  Slider(
                    value: _desiredMargin,
                    min: 15.0,
                    max: 70.0,
                    divisions: 11,
                    activeColor: AppColors.primaryPlum,
                    onChanged: (val) {
                      setState(() => _desiredMargin = val);
                      _calculate();
                    },
                  ),
                ],
              ),
            ),
            const SizedBox(height: 20),

            if (_result != null) ...[
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(22),
                decoration: BoxDecoration(
                  gradient: AppColors.plumGradient,
                  borderRadius: BorderRadius.circular(24),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Recommended Selling Price', style: TextStyle(color: Colors.white70, fontSize: 13)),
                    const SizedBox(height: 6),
                    Text(
                      AppFormatters.formatCurrency(_result!.roundedPrice),
                      style: const TextStyle(fontSize: 34, fontWeight: FontWeight.w900, color: Colors.white, letterSpacing: -0.5),
                    ),
                    const SizedBox(height: 16),
                    Divider(color: Colors.white24),
                    const SizedBox(height: 12),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        _buildOutputMetric('Total Cost', _result!.totalCost),
                        _buildOutputMetric('Estimated Profit', _result!.estimatedProfit),
                        _buildOutputMetric('Actual Margin', '${_result!.actualMarginPercent.toInt()}%', isCurrency: false),
                      ],
                    ),
                  ],
                ),
              ),
            ],
            const SizedBox(height: 30),
          ],
        ),
      ),
    );
  }

  Widget _buildInputField(String label, TextEditingController controller) {
    return TextField(
      controller: controller,
      keyboardType: TextInputType.number,
      onChanged: (_) => _calculate(),
      decoration: InputDecoration(
        labelText: label,
        prefixText: 'Rs. ',
        isDense: true,
        errorText: (double.tryParse(controller.text) ?? 0) < 0 ? 'Cost cannot be negative' : null,
      ),
    );
  }

  Widget _buildOutputMetric(String label, dynamic val, {bool isCurrency = true}) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: const TextStyle(color: Colors.white70, fontSize: 11)),
        const SizedBox(height: 2),
        Text(
          isCurrency ? AppFormatters.formatCurrency(val as num) : val.toString(),
          style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold, fontSize: 14),
        ),
      ],
    );
  }
}
