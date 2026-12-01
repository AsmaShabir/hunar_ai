class InventoryItemModel {
  final int id;
  final String name;
  final String unit;
  final double quantity;
  final double reservedQuantity;
  final double costPerUnit;
  final double lowStockThreshold;
  final double availableUnreserved;
  final bool isLowStock;

  InventoryItemModel({
    required this.id,
    required this.name,
    required this.unit,
    required this.quantity,
    required this.reservedQuantity,
    required this.costPerUnit,
    required this.lowStockThreshold,
    required this.availableUnreserved,
    required this.isLowStock,
  });

  factory InventoryItemModel.fromJson(Map<String, dynamic> json) {
    int parsedId = 0;
    if (json['id'] is int) {
      parsedId = json['id'];
    } else if (json['id'] != null) {
      parsedId = int.tryParse(json['id'].toString()) ?? json['id'].hashCode;
    }

    final available = (json['available_unreserved'] as num?)?.toDouble() ?? 0.0;
    final threshold = (json['low_stock_threshold'] as num?)?.toDouble() ?? 0.0;
    return InventoryItemModel(
      id: parsedId,
      name: json['name'] ?? '',
      unit: json['unit'] ?? '',
      quantity: (json['quantity'] as num?)?.toDouble() ?? 0.0,
      reservedQuantity: (json['reserved_quantity'] as num?)?.toDouble() ?? 0.0,
      costPerUnit: (json['cost_per_unit'] as num?)?.toDouble() ?? 0.0,
      lowStockThreshold: threshold,
      availableUnreserved: available,
      // cached rows do not store the flag, so derive it the same way the server does
      isLowStock: json['is_low_stock'] ?? (available <= threshold),
    );
  }
}

class ShoppingListItemModel {
  final int id;
  final String materialName;
  final double requiredQuantity;
  final double availableQuantity;
  final double shortageQuantity;
  final String unit;
  final double estimatedCost;
  final bool isPurchased;
  final bool isManual;

  ShoppingListItemModel({
    required this.id,
    required this.materialName,
    required this.requiredQuantity,
    required this.availableQuantity,
    required this.shortageQuantity,
    required this.unit,
    required this.estimatedCost,
    required this.isPurchased,
    this.isManual = false,
  });

  factory ShoppingListItemModel.fromJson(Map<String, dynamic> json) {
    int parsedId = 0;
    if (json['id'] is int) {
      parsedId = json['id'];
    } else if (json['id'] != null) {
      parsedId = int.tryParse(json['id'].toString()) ?? json['id'].hashCode;
    }

    return ShoppingListItemModel(
      id: parsedId,
      materialName: json['material_name'] ?? '',
      requiredQuantity: (json['required_quantity'] as num?)?.toDouble() ?? 0.0,
      availableQuantity: (json['available_quantity'] as num?)?.toDouble() ?? 0.0,
      shortageQuantity: (json['shortage_quantity'] as num?)?.toDouble() ?? 0.0,
      unit: json['unit'] ?? '',
      estimatedCost: (json['estimated_cost'] as num?)?.toDouble() ?? 0.0,
      isPurchased: json['is_purchased'] ?? false,
      isManual: json['is_manual'] ?? false,
    );
  }
}

class ShoppingListModel {
  final int id;
  final String name;
  final String status;
  final DateTime createdAt;
  final List<ShoppingListItemModel> items;

  ShoppingListModel({
    required this.id,
    required this.name,
    required this.status,
    required this.createdAt,
    required this.items,
  });

  factory ShoppingListModel.fromJson(Map<String, dynamic> json) {
    int parsedId = 0;
    if (json['id'] is int) {
      parsedId = json['id'];
    } else if (json['id'] != null) {
      parsedId = int.tryParse(json['id'].toString()) ?? json['id'].hashCode;
    }

    return ShoppingListModel(
      id: parsedId,
      name: json['name'] ?? 'Shopping List',
      status: json['status'] ?? 'Pending',
      createdAt: json['created_at'] != null ? DateTime.parse(json['created_at']) : DateTime.now(),
      items: (json['items'] as List?)
              ?.map((e) => ShoppingListItemModel.fromJson(Map<String, dynamic>.from(e)))
              .toList() ??
          [],
    );
  }
}
