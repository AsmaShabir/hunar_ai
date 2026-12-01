import 'package:flutter/material.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../core/utils/formatters.dart';
import '../../../../core/widgets/app_toast.dart';
import '../../../../core/widgets/empty_state.dart';
import '../../../../injection/service_locator.dart';
import '../../data/repositories/products_repository.dart';
import '../../data/models/product_model.dart';

class ProductsPage extends StatefulWidget {
  const ProductsPage({super.key});

  @override
  State<ProductsPage> createState() => _ProductsPageState();
}

class _ProductsPageState extends State<ProductsPage> {
  List<ProductModel> _products = [];
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _fetch();
  }

  Future<void> _fetch() async {
    setState(() => _isLoading = true);
    try {
      final repo = getIt<ProductsRepository>();
      final res = await repo.getProducts();
      setState(() {
        _products = res;
        _isLoading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _isLoading = false);
      AppToast.showError(context, e, title: 'Could not load products');
    }
  }

  void _showAddProductDialog() {
    final nameCtrl = TextEditingController();
    final categoryCtrl = TextEditingController(text: 'Cakes');
    final priceCtrl = TextEditingController();
    final costCtrl = TextEditingController();
    final minutesCtrl = TextEditingController(text: '120');
    String? nameError;
    String? priceError;
    bool saving = false;

    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: const Text('Add Product', style: TextStyle(fontWeight: FontWeight.bold)),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: nameCtrl,
                  textCapitalization: TextCapitalization.words,
                  decoration: InputDecoration(labelText: 'Product name *', hintText: 'e.g. Strawberry Cake', errorText: nameError),
                ),
                const SizedBox(height: 10),
                TextField(controller: categoryCtrl, decoration: const InputDecoration(labelText: 'Category')),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: priceCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: InputDecoration(labelText: 'Selling price *', errorText: priceError),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextField(
                        controller: costCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: const InputDecoration(labelText: 'Est. cost'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: minutesCtrl,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Prep time (minutes)'),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: saving ? null : () => Navigator.pop(ctx), child: const Text('Cancel')),
            ElevatedButton(
              style: ElevatedButton.styleFrom(backgroundColor: AppColors.primaryPlum),
              onPressed: saving
                  ? null
                  : () async {
                      final name = nameCtrl.text.trim();
                      final price = double.tryParse(priceCtrl.text.trim());
                      setDialogState(() {
                        nameError = name.isEmpty ? 'Please enter a name' : null;
                        priceError = (price == null || price <= 0) ? 'Enter a price' : null;
                      });
                      if (name.isEmpty || price == null || price <= 0) return;
                      setDialogState(() => saving = true);
                      try {
                        await getIt<ProductsRepository>().createProduct(
                          name: name,
                          category: categoryCtrl.text.trim().isEmpty ? 'Cakes' : categoryCtrl.text.trim(),
                          sellingPrice: price,
                          estimatedCost: double.tryParse(costCtrl.text.trim()) ?? 0,
                          productionMinutes: int.tryParse(minutesCtrl.text.trim()) ?? 120,
                        );
                        if (ctx.mounted) Navigator.pop(ctx);
                        if (!mounted) return;
                        AppToast.showSuccess(context, '$name added to your catalogue.', title: 'Product added');
                        await _fetch();
                      } catch (e) {
                        setDialogState(() => saving = false);
                        if (mounted) AppToast.showError(context, e, title: 'Could not add product');
                      }
                    },
              child: saving
                  ? const SizedBox(height: 18, width: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                  : const Text('Add Product', style: TextStyle(color: Colors.white)),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.backgroundCream,
      appBar: AppBar(
        title: const Text('Products & Catalogue', style: TextStyle(fontWeight: FontWeight.bold)),
      ),
      floatingActionButton: FloatingActionButton.extended(
        backgroundColor: AppColors.primaryPlum,
        onPressed: _showAddProductDialog,
        icon: const Icon(Icons.add, color: Colors.white),
        label: const Text('Add Product', style: TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator(color: AppColors.primaryPlum))
          : _products.isEmpty
              ? EmptyState(
                  icon: Icons.cake_outlined,
                  title: 'No products yet.',
                  message: 'Add what you sell, with its price, so the assistant can quote orders from your catalogue.',
                  actionLabel: 'Add your first product',
                  onAction: _showAddProductDialog,
                )
              : ListView.separated(
              // Extra bottom space so the floating button never covers the last product
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 96),
              itemCount: _products.length,
              separatorBuilder: (context, index) => const SizedBox(height: 12),
              itemBuilder: (context, index) {
                final p = _products[index];
                return Container(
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
                          Expanded(
                            child: Text(p.name, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
                          ),
                          Text(
                            AppFormatters.formatCurrency(p.sellingPrice),
                            style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 16, color: AppColors.primaryPlum),
                          ),
                        ],
                      ),
                      if (p.description != null) ...[
                        const SizedBox(height: 6),
                        Text(p.description!, style: const TextStyle(fontSize: 13, color: AppColors.textSecondary)),
                      ],
                      const SizedBox(height: 12),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text('Est. Cost: ${AppFormatters.formatCurrency(p.estimatedCost)}', style: const TextStyle(fontSize: 12, color: AppColors.textSecondary)),
                          Text('Prep Time: ${p.productionMinutes} mins', style: const TextStyle(fontSize: 12, color: AppColors.textSecondary)),
                        ],
                      ),
                    ],
                  ),
                );
              },
            ),
    );
  }
}
