import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../core/utils/formatters.dart';
import '../../../../core/widgets/app_toast.dart';
import '../../../../injection/service_locator.dart';
import '../../data/repositories/inventory_repository.dart';
import '../../data/models/inventory_models.dart';

class ShoppingListPage extends StatefulWidget {
  const ShoppingListPage({super.key});

  @override
  State<ShoppingListPage> createState() => _ShoppingListPageState();
}

class _ShoppingListPageState extends State<ShoppingListPage> {
  ShoppingListModel? _shoppingList;
  bool _isLoading = true;
  bool _loadFailed = false;

  @override
  void initState() {
    super.initState();
    _fetchShoppingList();
  }

  /// Refreshes the list from confirmed orders and low stock. Items added by hand are kept by the server.
  Future<void> _fetchShoppingList() async {
    setState(() {
      _isLoading = true;
      _loadFailed = false;
    });
    try {
      final res = await getIt<InventoryRepository>().generateShoppingList();
      if (!mounted) return;
      setState(() {
        _shoppingList = res;
        _isLoading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _isLoading = false;
        _loadFailed = _shoppingList == null;
      });
      AppToast.showError(context, e, title: 'Could not refresh shopping list');
    }
  }

  void _shareList() {
    final list = _shoppingList;
    if (list == null || list.items.isEmpty) {
      AppToast.showInfo(context, 'Your shopping list is empty - add a material first.');
      return;
    }
    final buffer = StringBuffer();
    buffer.writeln('🛒 *Smart Shopping List — Hunar AI*');
    buffer.writeln('Generated for upcoming confirmed orders & inventory shortages:\n');
    for (final it in list.items) {
      buffer.writeln('• ${it.materialName}: ${it.shortageQuantity > 0 ? it.shortageQuantity : it.requiredQuantity} ${it.unit} (Est: Rs. ${it.estimatedCost.toInt()})');
    }
    Share.share(buffer.toString());
  }

  Future<void> _removeItem(ShoppingListItemModel item) async {
    try {
      final updated = await getIt<InventoryRepository>().removeManualShoppingItem(item.id);
      if (!mounted) return;
      setState(() => _shoppingList = updated);
    } catch (e) {
      if (mounted) AppToast.showError(context, e, title: 'Could not remove item');
    }
  }

  void _showAddItemDialog() {
    final nameCtrl = TextEditingController();
    final qtyCtrl = TextEditingController(text: '1');
    final unitCtrl = TextEditingController(text: 'kg');
    final costCtrl = TextEditingController(text: '0');

    showDialog(
      context: context,
      builder: (ctx) {
        String? nameError;
        bool saving = false;
        return StatefulBuilder(
          builder: (ctx, setDialogState) => AlertDialog(
            title: const Text('Add Shopping Item', style: TextStyle(fontWeight: FontWeight.bold)),
            content: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  TextField(
                    controller: nameCtrl,
                    textCapitalization: TextCapitalization.sentences,
                    decoration: InputDecoration(
                      labelText: 'Material / Ingredient Name *',
                      hintText: 'e.g. Baking Paper, Ribbon, Flour',
                      errorText: nameError,
                    ),
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: qtyCtrl,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          decoration: const InputDecoration(labelText: 'Quantity *'),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: TextField(
                          controller: unitCtrl,
                          decoration: const InputDecoration(labelText: 'Unit (kg, pcs, rolls)'),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: costCtrl,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    decoration: const InputDecoration(labelText: 'Estimated Cost (Rs.)'),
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
                        if (name.isEmpty) {
                          setDialogState(() => nameError = 'Please enter a name');
                          return;
                        }
                        final qty = double.tryParse(qtyCtrl.text.trim()) ?? 1.0;
                        final unit = unitCtrl.text.trim().isNotEmpty ? unitCtrl.text.trim() : 'units';
                        final cost = double.tryParse(costCtrl.text.trim()) ?? 0.0;
                        setDialogState(() => saving = true);

                        try {
                          final updated = await getIt<InventoryRepository>()
                              .addManualShoppingItem(name: name, quantity: qty, unit: unit, cost: cost);
                          if (ctx.mounted) Navigator.pop(ctx);
                          if (!mounted) return;
                          setState(() {
                            _shoppingList = updated;
                            _loadFailed = false;
                          });
                          AppToast.showSuccess(context, '$name added to your shopping list.', title: 'Item added');
                        } catch (e) {
                          // Keep the dialog open so nothing the user typed is lost
                          setDialogState(() => saving = false);
                          if (mounted) AppToast.showError(context, e, title: 'Could not add item');
                        }
                      },
                child: saving
                    ? const SizedBox(height: 18, width: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                    : const Text('Add Item', style: TextStyle(color: Colors.white)),
              ),
            ],
          ),
        );
      },
    );
  }

  Widget _buildEmptyState() {
    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.symmetric(horizontal: 24),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Icon(Icons.shopping_cart_outlined, size: 56, color: AppColors.textMuted),
            const SizedBox(height: 12),
            const Text(
              'No materials currently in shopping list.',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: AppColors.textSecondary),
            ),
            const SizedBox(height: 6),
            const Text(
              'Items are added automatically from confirmed orders & low stock, or tap below to add items manually.',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 13, color: AppColors.textMuted),
            ),
            const SizedBox(height: 20),
            SizedBox(
              width: double.infinity,
              child: ElevatedButton.icon(
                style: ElevatedButton.styleFrom(backgroundColor: AppColors.primaryPlum),
                onPressed: _showAddItemDialog,
                icon: const Icon(Icons.add, color: Colors.white),
                label: const Text('Add Material to List', style: TextStyle(color: Colors.white)),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildErrorState() {
    return Center(
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.cloud_off_outlined, size: 52, color: AppColors.textMuted),
            const SizedBox(height: 12),
            const Text(
              "Couldn't load your shopping list.",
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: AppColors.textSecondary),
            ),
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: ElevatedButton.icon(
                style: ElevatedButton.styleFrom(backgroundColor: AppColors.primaryPlum),
                onPressed: _fetchShoppingList,
                icon: const Icon(Icons.refresh, color: Colors.white),
                label: const Text('Try again', style: TextStyle(color: Colors.white)),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildItemCard(ShoppingListItemModel item) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: AppColors.border),
      ),
      child: Row(
        children: [
          const Icon(Icons.shopping_bag_outlined, color: AppColors.primaryPlum),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(item.materialName, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
                const SizedBox(height: 3),
                Text(
                  item.isManual
                      ? 'Added by you'
                      : 'Need: ${item.requiredQuantity} ${item.unit} | Stock: ${item.availableQuantity} ${item.unit}',
                  style: const TextStyle(fontSize: 12, color: AppColors.textSecondary),
                ),
              ],
            ),
          ),
          Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Text(
                '${item.shortageQuantity} ${item.unit}',
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15, color: AppColors.primaryPlum),
              ),
              Text(
                AppFormatters.formatCurrency(item.estimatedCost),
                style: const TextStyle(fontSize: 12, color: AppColors.textSecondary),
              ),
            ],
          ),
          if (item.isManual)
            IconButton(
              tooltip: 'Remove',
              visualDensity: VisualDensity.compact,
              icon: const Icon(Icons.delete_outline, color: AppColors.errorRed, size: 20),
              onPressed: () => _removeItem(item),
            ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final items = _shoppingList?.items ?? const <ShoppingListItemModel>[];
    return Scaffold(
      backgroundColor: AppColors.backgroundCream,
      appBar: AppBar(
        title: const Text('Smart Shopping List', style: TextStyle(fontWeight: FontWeight.bold)),
        actions: [
          IconButton(
            icon: const Icon(Icons.share_outlined, color: AppColors.primaryPlum),
            onPressed: _shareList,
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        backgroundColor: AppColors.primaryPlum,
        onPressed: _showAddItemDialog,
        icon: const Icon(Icons.add, color: Colors.white),
        label: const Text('Add Material', style: TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
      ),
      body: _isLoading && _shoppingList == null
          ? const Center(child: CircularProgressIndicator(color: AppColors.primaryPlum))
          : _loadFailed
              ? _buildErrorState()
              : items.isEmpty
                  ? _buildEmptyState()
                  : RefreshIndicator(
                      color: AppColors.primaryPlum,
                      onRefresh: _fetchShoppingList,
                      child: ListView.separated(
                        physics: const AlwaysScrollableScrollPhysics(),
                        // Extra bottom space so the floating button never covers the last item
                        padding: const EdgeInsets.fromLTRB(20, 14, 20, 96),
                        itemCount: items.length,
                        separatorBuilder: (context, index) => const SizedBox(height: 10),
                        itemBuilder: (context, index) => _buildItemCard(items[index]),
                      ),
                    ),
    );
  }
}
