class ProductMaterialModel {
  final int inventoryItemId;
  final double requiredQuantity;
  final String unit;

  ProductMaterialModel({
    required this.inventoryItemId,
    required this.requiredQuantity,
    required this.unit,
  });

  factory ProductMaterialModel.fromJson(Map<String, dynamic> json) {
    return ProductMaterialModel(
      inventoryItemId: (json['inventory_item_id'] is int)
          ? json['inventory_item_id']
          : int.tryParse(json['inventory_item_id']?.toString() ?? '0') ?? 0,
      requiredQuantity: (json['required_quantity'] as num?)?.toDouble() ?? 0.0,
      unit: json['unit'] ?? '',
    );
  }
}

class ProductModel {
  final int id;
  final String name;
  final String? description;
  final String category;
  final double sellingPrice;
  final double estimatedCost;
  final int productionMinutes;

  ProductModel({
    required this.id,
    required this.name,
    this.description,
    required this.category,
    required this.sellingPrice,
    required this.estimatedCost,
    required this.productionMinutes,
  });

  factory ProductModel.fromJson(Map<String, dynamic> json) {
    int parsedId = 0;
    if (json['id'] is int) {
      parsedId = json['id'];
    } else if (json['id'] != null) {
      parsedId = int.tryParse(json['id'].toString()) ?? json['id'].hashCode;
    }

    return ProductModel(
      id: parsedId,
      name: json['name'] ?? '',
      description: json['description'],
      category: json['category'] ?? 'Cakes',
      sellingPrice: (json['selling_price'] as num?)?.toDouble() ?? 0.0,
      estimatedCost: (json['estimated_cost'] as num?)?.toDouble() ?? 0.0,
      productionMinutes: (json['production_minutes'] is int)
          ? json['production_minutes']
          : int.tryParse(json['production_minutes']?.toString() ?? '120') ?? 120,
    );
  }
}
