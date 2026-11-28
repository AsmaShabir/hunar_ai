import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../core/utils/formatters.dart';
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

  @override
  void initState() {
    super.initState();
    _fetchShoppingList();
  }

  Future<void> _fetchShoppingList() async {
    setState(() => _isLoading = true);
    try {
      final repo = getIt<InventoryRepository>();
      final res = await repo.generateShoppingList();
      setState(() {
        _shoppingList = res;
        _isLoading = false;
      });
    } catch (e) {
      setState(() => _isLoading = false);
    }
  }

  void _shareList() {
    if (_shoppingList == null) return;
    final buffer = StringBuffer();
    buffer.writeln('🛒 *Smart Shopping List — Hunar AI*');
    buffer.writeln('Generated for upcoming confirmed orders:\n');
    for (final it in _shoppingList!.items) {
      if (it.shortageQuantity > 0) {
        buffer.writeln('• ${it.materialName}: ${it.shortageQuantity} ${it.unit} (Est: Rs. ${it.estimatedCost.toInt()})');
      }
    }
    Share.share(buffer.toString());
  }

  @override
  Widget build(BuildContext context) {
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
      body: _isLoading
          ? const Center(child: CircularProgressIndicator(color: AppColors.primaryPlum))
          : _shoppingList == null || _shoppingList!.items.isEmpty
              ? const Center(child: Text('No material shortages for upcoming orders.'))
              : ListView.separated(
                  padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
                  itemCount: _shoppingList!.items.length,
                  separatorBuilder: (context, index) => const SizedBox(height: 10),
                  itemBuilder: (context, index) {
                    final item = _shoppingList!.items[index];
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
                                  'Need: ${item.requiredQuantity} ${item.unit} | Stock: ${item.availableQuantity} ${item.unit}',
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
                        ],
                      ),
                    );
                  },
                ),
    );
  }
}
