class FinanceSummary {
  final double totalSales;
  final double cashReceived;
  final double outstandingBalance;
  final double totalExpenses;
  final double estimatedGrossProfit;
  final double estimatedNetProfit;
  final List<Map<String, dynamic>> weeklySales;
  final Map<String, double> expenseByCategory;
  final int unpaidOrdersCount;

  FinanceSummary({
    required this.totalSales,
    required this.cashReceived,
    required this.outstandingBalance,
    required this.totalExpenses,
    required this.estimatedGrossProfit,
    required this.estimatedNetProfit,
    required this.weeklySales,
    required this.expenseByCategory,
    required this.unpaidOrdersCount,
  });

  factory FinanceSummary.fromJson(Map<String, dynamic> json) {
    final expMap = <String, double>{};
    if (json['expense_by_category'] != null) {
      (json['expense_by_category'] as Map).forEach((k, v) {
        expMap[k.toString()] = (v as num).toDouble();
      });
    }

    return FinanceSummary(
      totalSales: (json['total_sales'] as num?)?.toDouble() ?? 0.0,
      cashReceived: (json['cash_received'] as num?)?.toDouble() ?? 0.0,
      outstandingBalance: (json['outstanding_balance'] as num?)?.toDouble() ?? 0.0,
      totalExpenses: (json['total_expenses'] as num?)?.toDouble() ?? 0.0,
      estimatedGrossProfit: (json['estimated_gross_profit'] as num?)?.toDouble() ?? 0.0,
      estimatedNetProfit: (json['estimated_net_profit'] as num?)?.toDouble() ?? 0.0,
      weeklySales: (json['weekly_sales'] as List?)?.map((e) => Map<String, dynamic>.from(e)).toList() ?? [],
      expenseByCategory: expMap,
      unpaidOrdersCount: json['unpaid_orders_count'] ?? 0,
    );
  }
}

class PricingResult {
  final double totalCost;
  final double desiredMarginPercent;
  final double recommendedPrice;
  final double roundedPrice;
  final double estimatedProfit;
  final double actualMarginPercent;
  final Map<String, double> breakdown;

  PricingResult({
    required this.totalCost,
    required this.desiredMarginPercent,
    required this.recommendedPrice,
    required this.roundedPrice,
    required this.estimatedProfit,
    required this.actualMarginPercent,
    required this.breakdown,
  });

  factory PricingResult.fromJson(Map<String, dynamic> json) {
    final bd = <String, double>{};
    if (json['breakdown'] != null) {
      (json['breakdown'] as Map).forEach((k, v) {
        bd[k.toString()] = (v as num).toDouble();
      });
    }
    return PricingResult(
      totalCost: (json['total_cost'] as num?)?.toDouble() ?? 0.0,
      desiredMarginPercent: (json['desired_margin_percent'] as num?)?.toDouble() ?? 40.0,
      recommendedPrice: (json['recommended_price'] as num?)?.toDouble() ?? 0.0,
      roundedPrice: (json['rounded_price'] as num?)?.toDouble() ?? 0.0,
      estimatedProfit: (json['estimated_profit'] as num?)?.toDouble() ?? 0.0,
      actualMarginPercent: (json['actual_margin_percent'] as num?)?.toDouble() ?? 0.0,
      breakdown: bd,
    );
  }
}

class ExpenseModel {
  final int id;
  final String title;
  final String category;
  final double amount;
  final DateTime expenseDate;
  final String? notes;

  ExpenseModel({
    required this.id,
    required this.title,
    required this.category,
    required this.amount,
    required this.expenseDate,
    this.notes,
  });

  factory ExpenseModel.fromJson(Map<String, dynamic> json) {
    int parsedId = 0;
    if (json['id'] is int) {
      parsedId = json['id'];
    } else if (json['id'] != null) {
      parsedId = int.tryParse(json['id'].toString()) ?? json['id'].hashCode;
    }

    return ExpenseModel(
      id: parsedId,
      title: json['title'] ?? '',
      category: json['category'] ?? 'Ingredients',
      amount: (json['amount'] as num?)?.toDouble() ?? 0.0,
      expenseDate: json['expense_date'] != null ? DateTime.parse(json['expense_date']) : DateTime.now(),
      notes: json['notes'],
    );
  }
}
