class OrderItemModel {
  final int id;
  final int? productId;
  final String productName;
  final double quantity;
  final double unitPrice;
  final double estimatedUnitCost;
  final String? notes;

  OrderItemModel({
    required this.id,
    this.productId,
    required this.productName,
    required this.quantity,
    required this.unitPrice,
    required this.estimatedUnitCost,
    this.notes,
  });

  factory OrderItemModel.fromJson(Map<String, dynamic> json) {
    int parsedId = 0;
    if (json['id'] is int) {
      parsedId = json['id'];
    } else if (json['id'] != null) {
      parsedId = int.tryParse(json['id'].toString()) ?? json['id'].hashCode;
    }

    int? parsedProdId;
    if (json['product_id'] is int) {
      parsedProdId = json['product_id'];
    } else if (json['product_id'] != null) {
      parsedProdId = int.tryParse(json['product_id'].toString()) ?? json['product_id'].hashCode;
    }

    return OrderItemModel(
      id: parsedId,
      productId: parsedProdId,
      productName: json['product_name'] ?? 'Cake Item',
      quantity: (json['quantity'] as num?)?.toDouble() ?? 1.0,
      unitPrice: (json['unit_price'] as num?)?.toDouble() ?? 0.0,
      estimatedUnitCost: (json['estimated_unit_cost'] as num?)?.toDouble() ?? 0.0,
      notes: json['notes'],
    );
  }
}

class OrderPaymentModel {
  final int id;
  final double amount;
  final String method;
  final String? reference;
  final DateTime paymentDate;
  final String? notes;

  OrderPaymentModel({
    required this.id,
    required this.amount,
    required this.method,
    this.reference,
    required this.paymentDate,
    this.notes,
  });

  factory OrderPaymentModel.fromJson(Map<String, dynamic> json) {
    int parsedId = 0;
    if (json['id'] is int) {
      parsedId = json['id'];
    } else if (json['id'] != null) {
      parsedId = int.tryParse(json['id'].toString()) ?? json['id'].hashCode;
    }

    return OrderPaymentModel(
      id: parsedId,
      amount: (json['amount'] as num?)?.toDouble() ?? 0.0,
      method: json['method'] ?? 'Cash',
      reference: json['reference'],
      paymentDate: json['payment_date'] != null
          ? DateTime.parse(json['payment_date'])
          : DateTime.now(),
      notes: json['notes'],
    );
  }
}

class OrderModel {
  final int id;
  final String orderNumber;
  final int customerId;
  final String customerName;
  final String? customerPhone;
  final DateTime deadline;
  final String status;
  final double totalAmount;
  final double costEstimate;
  final String? customization;
  final String deliveryMethod;
  final String? notes;
  final List<OrderItemModel> items;
  final List<OrderPaymentModel> payments;
  final double paidAmount;
  final double remainingBalance;
  final String paymentStatus;
  final String syncStatus;

  OrderModel({
    required this.id,
    required this.orderNumber,
    required this.customerId,
    required this.customerName,
    this.customerPhone,
    required this.deadline,
    required this.status,
    required this.totalAmount,
    required this.costEstimate,
    this.customization,
    required this.deliveryMethod,
    this.notes,
    required this.items,
    required this.payments,
    required this.paidAmount,
    required this.remainingBalance,
    required this.paymentStatus,
    this.syncStatus = 'synced',
  });

  factory OrderModel.fromJson(Map<String, dynamic> json) {
    int parsedId = 0;
    if (json['id'] is int) {
      parsedId = json['id'];
    } else if (json['id'] != null) {
      parsedId = int.tryParse(json['id'].toString()) ?? json['id'].hashCode;
    }

    int parsedCustId = 0;
    if (json['customer_id'] is int) {
      parsedCustId = json['customer_id'];
    } else if (json['customer_id'] != null) {
      parsedCustId = int.tryParse(json['customer_id'].toString()) ?? json['customer_id'].hashCode;
    }

    return OrderModel(
      id: parsedId,
      orderNumber: json['order_number'] ?? '',
      customerId: parsedCustId,
      customerName: json['customer_name'] ?? 'Customer',
      customerPhone: json['customer_phone'],
      deadline: json['deadline'] != null ? DateTime.parse(json['deadline']) : DateTime.now(),
      status: json['status'] ?? 'New',
      totalAmount: (json['total_amount'] as num?)?.toDouble() ?? 0.0,
      costEstimate: (json['cost_estimate'] as num?)?.toDouble() ?? 0.0,
      customization: json['customization'],
      deliveryMethod: json['delivery_method'] ?? 'Pickup',
      notes: json['notes'],
      items: (json['items'] as List?)
              ?.map((e) => OrderItemModel.fromJson(Map<String, dynamic>.from(e)))
              .toList() ??
          [],
      payments: (json['payments'] as List?)
              ?.map((e) => OrderPaymentModel.fromJson(Map<String, dynamic>.from(e)))
              .toList() ??
          [],
      paidAmount: (json['paid_amount'] as num?)?.toDouble() ?? 0.0,
      remainingBalance: (json['remaining_balance'] as num?)?.toDouble() ?? 0.0,
      paymentStatus: json['payment_status'] ?? 'Unpaid',
      syncStatus: json['sync_status']?.toString() ?? 'synced',
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'order_number': orderNumber,
      'customer_id': customerId,
      'customer_name': customerName,
      'customer_phone': customerPhone,
      'deadline': deadline.toIso8601String(),
      'status': status,
      'total_amount': totalAmount,
      'cost_estimate': costEstimate,
      'customization': customization,
      'delivery_method': deliveryMethod,
      'notes': notes,
      'paid_amount': paidAmount,
      'remaining_balance': remainingBalance,
      'payment_status': paymentStatus,
      'sync_status': syncStatus,
    };
  }
}
