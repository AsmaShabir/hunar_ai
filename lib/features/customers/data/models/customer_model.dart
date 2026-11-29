class CustomerModel {
  final int id;
  final String name;
  final String? phone;
  final String? notes;
  final int totalOrders;
  final double totalSpent;
  final double outstandingBalance;

  CustomerModel({
    required this.id,
    required this.name,
    this.phone,
    this.notes,
    required this.totalOrders,
    required this.totalSpent,
    required this.outstandingBalance,
  });

  factory CustomerModel.fromJson(Map<String, dynamic> json) {
    int parsedId = 0;
    if (json['id'] is int) {
      parsedId = json['id'];
    } else if (json['id'] != null) {
      parsedId = int.tryParse(json['id'].toString()) ?? json['id'].hashCode;
    }

    return CustomerModel(
      id: parsedId,
      name: json['name'] ?? '',
      phone: json['phone_optional'] ?? json['phone'],
      notes: json['notes'],
      totalOrders: (json['total_orders'] is int)
          ? json['total_orders']
          : int.tryParse(json['total_orders']?.toString() ?? '0') ?? 0,
      totalSpent: (json['total_spent'] as num?)?.toDouble() ?? 0.0,
      outstandingBalance: (json['outstanding_balance'] as num?)?.toDouble() ?? 0.0,
    );
  }
}
