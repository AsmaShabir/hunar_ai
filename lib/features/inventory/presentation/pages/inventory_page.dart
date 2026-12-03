import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../core/widgets/app_toast.dart';
import '../../../../core/widgets/empty_state.dart';
import '../../../../injection/service_locator.dart';
import '../../data/models/inventory_models.dart';
import '../bloc/inventory_bloc.dart';

class InventoryPage extends StatelessWidget {
  const InventoryPage({super.key});

  @override
  Widget build(BuildContext context) {
    return BlocProvider(
      create: (context) => getIt<InventoryBloc>()..add(LoadInventory()),
      child: const InventoryView(),
    );
  }
}

class InventoryView extends StatelessWidget {
  const InventoryView({super.key});

  void _showAddItemDialog(BuildContext context) {
    final bloc = context.read<InventoryBloc>();
    final nameCtrl = TextEditingController();
    final qtyCtrl = TextEditingController(text: '1');
    final unitCtrl = TextEditingController(text: 'kg');
    final costCtrl = TextEditingController(text: '0');
    final thresholdCtrl = TextEditingController(text: '2');
    String? nameError;
    String? qtyError;
    String? costError;
    String? thresholdError;

    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: const Text('Add Inventory Item', style: TextStyle(fontWeight: FontWeight.bold)),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: nameCtrl,
                  textCapitalization: TextCapitalization.sentences,
                  decoration: InputDecoration(
                    labelText: 'Item name *',
                    hintText: 'e.g. Flour, Whipping cream, Fabric',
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
                        decoration: InputDecoration(labelText: 'In stock *', errorText: qtyError),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextField(
                        controller: unitCtrl,
                        decoration: const InputDecoration(labelText: 'Unit (kg, pcs…)'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: costCtrl,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: InputDecoration(labelText: 'Cost per unit (Rs.)', errorText: costError),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: thresholdCtrl,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: InputDecoration(labelText: 'Warn me when stock falls to', errorText: thresholdError),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
            ElevatedButton(
              style: ElevatedButton.styleFrom(backgroundColor: AppColors.primaryPlum),
              onPressed: () {
                final name = nameCtrl.text.trim();
                // Empty means "use the default"; anything typed must be a number that is not negative.
                double? parse(String text, double fallback) =>
                    text.trim().isEmpty ? fallback : double.tryParse(text.trim());
                final qty = parse(qtyCtrl.text, 0);
                final cost = parse(costCtrl.text, 0);
                final threshold = parse(thresholdCtrl.text, 2);
                final nameBad = name.isEmpty;
                final qtyBad = qty == null || qty < 0;
                final costBad = cost == null || cost < 0;
                final thresholdBad = threshold == null || threshold < 0;
                if (nameBad || qtyBad || costBad || thresholdBad) {
                  setDialogState(() {
                    nameError = nameBad ? 'Please enter a name' : null;
                    qtyError = qtyBad ? 'Enter 0 or more' : null;
                    costError = costBad ? 'Enter 0 or more' : null;
                    thresholdError = thresholdBad ? 'Enter 0 or more' : null;
                  });
                  return;
                }
                bloc.add(AddInventoryItem(
                  name: name,
                  unit: unitCtrl.text.trim().isEmpty ? 'units' : unitCtrl.text.trim(),
                  quantity: qty,
                  costPerUnit: cost,
                  lowStockThreshold: threshold,
                ));
                Navigator.pop(ctx);
              },
              child: const Text('Add Item', style: TextStyle(color: Colors.white)),
            ),
          ],
        ),
      ),
    );
  }

  void _showRestockDialog(BuildContext context, InventoryItemModel item) {
    final bloc = context.read<InventoryBloc>();
    final qtyCtrl = TextEditingController();
    String? error;

    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: Text('Add stock: ${item.name}', style: const TextStyle(fontWeight: FontWeight.bold)),
          content: TextField(
            controller: qtyCtrl,
            autofocus: true,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: InputDecoration(labelText: 'Quantity bought (${item.unit})', errorText: error),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
            ElevatedButton(
              style: ElevatedButton.styleFrom(backgroundColor: AppColors.primaryPlum),
              onPressed: () {
                final qty = double.tryParse(qtyCtrl.text.trim());
                if (qty == null || qty <= 0) {
                  setDialogState(() => error = 'Enter a quantity above 0');
                  return;
                }
                bloc.add(RestockInventoryItem(item: item, quantity: qty));
                Navigator.pop(ctx);
              },
              child: const Text('Add Stock', style: TextStyle(color: Colors.white)),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildEmptyState(BuildContext context) {
    return EmptyState(
      icon: Icons.inventory_2_outlined,
      title: 'No inventory items yet.',
      message: 'Add your ingredients or materials to track stock and get low-stock alerts.',
      actionLabel: 'Add your first item',
      onAction: () => _showAddItemDialog(context),
    );
  }

  Widget _buildItemCard(BuildContext context, InventoryItemModel item) {
    return Container(
      padding: const EdgeInsets.fromLTRB(16, 16, 8, 16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
          color: item.isLowStock ? AppColors.warningAmber.withValues(alpha: 0.5) : AppColors.border,
        ),
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(
              color: item.isLowStock ? AppColors.warningAmber.withValues(alpha: 0.1) : AppColors.lightLavender,
              shape: BoxShape.circle,
            ),
            child: Icon(
              item.isLowStock ? Icons.warning_amber_rounded : Icons.inventory_2_outlined,
              color: item.isLowStock ? AppColors.warningAmber : AppColors.primaryPlum,
              size: 20,
            ),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(item.name, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
                const SizedBox(height: 3),
                Text(
                  'In stock: ${item.quantity} ${item.unit} (${item.reservedQuantity} reserved)',
                  style: const TextStyle(fontSize: 12, color: AppColors.textSecondary),
                ),
              ],
            ),
          ),
          Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Text(
                '${item.availableUnreserved.toStringAsFixed(1)} ${item.unit}',
                style: TextStyle(
                  fontSize: 15,
                  fontWeight: FontWeight.bold,
                  color: item.isLowStock ? AppColors.warningAmber : AppColors.textPrimary,
                ),
              ),
              Text(
                item.isLowStock ? 'Low stock!' : 'Available',
                style: TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w600,
                  color: item.isLowStock ? AppColors.warningAmber : AppColors.successEmerald,
                ),
              ),
            ],
          ),
          IconButton(
            tooltip: 'Add stock',
            visualDensity: VisualDensity.compact,
            icon: const Icon(Icons.add_circle_outline, color: AppColors.primaryPlum),
            onPressed: () => _showRestockDialog(context, item),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return BlocListener<InventoryBloc, InventoryState>(
      listenWhen: (previous, current) =>
          current is InventoryLoaded &&
          current.notice != null &&
          (previous is! InventoryLoaded || previous.notice != current.notice),
      listener: (context, state) {
        final notice = (state as InventoryLoaded).notice!;
        if (notice.isError) {
          AppToast.showError(context, notice.error, title: 'Could not update inventory');
        } else {
          AppToast.showSuccess(context, notice.message, title: 'Inventory updated');
        }
      },
      child: Scaffold(
        backgroundColor: AppColors.backgroundCream,
        appBar: AppBar(
          title: const Text('Inventory & Stock', style: TextStyle(fontWeight: FontWeight.bold)),
          actions: [
            IconButton(
              icon: const Icon(Icons.shopping_cart_outlined, color: AppColors.primaryPlum),
              tooltip: 'Smart Shopping List',
              onPressed: () => context.push('/shopping-list'),
            ),
          ],
        ),
        floatingActionButton: BlocBuilder<InventoryBloc, InventoryState>(
          builder: (context, state) => state is InventoryLoaded
              ? FloatingActionButton.extended(
                  backgroundColor: AppColors.primaryPlum,
                  onPressed: () => _showAddItemDialog(context),
                  icon: const Icon(Icons.add, color: Colors.white),
                  label: const Text('Add Item', style: TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
                )
              : const SizedBox.shrink(),
        ),
        body: BlocBuilder<InventoryBloc, InventoryState>(
          builder: (context, state) {
            if (state is InventoryLoading) {
              return const Center(child: CircularProgressIndicator(color: AppColors.primaryPlum));
            }
            if (state is InventoryError) {
              return Center(
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 24),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.cloud_off_outlined, size: 48, color: AppColors.textMuted),
                      const SizedBox(height: 12),
                      const Text("Couldn't load your inventory.", style: TextStyle(fontWeight: FontWeight.w600)),
                      const SizedBox(height: 12),
                      OutlinedButton(
                        onPressed: () => context.read<InventoryBloc>().add(LoadInventory()),
                        child: const Text('Try again'),
                      ),
                    ],
                  ),
                ),
              );
            }
            if (state is InventoryLoaded) {
              if (state.items.isEmpty) return _buildEmptyState(context);
              return ListView.separated(
                // Extra bottom space so the floating button never covers the last item
                padding: const EdgeInsets.fromLTRB(20, 12, 20, 96),
                itemCount: state.items.length,
                separatorBuilder: (context, index) => const SizedBox(height: 10),
                itemBuilder: (context, index) => _buildItemCard(context, state.items[index]),
              );
            }
            return const SizedBox.shrink();
          },
        ),
        bottomNavigationBar: SafeArea(
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
            child: ElevatedButton.icon(
              onPressed: () => context.push('/shopping-list'),
              icon: const Icon(Icons.auto_awesome, size: 18),
              label: const Text('Generate Smart Shopping List'),
            ),
          ),
        ),
      ),
    );
  }
}
