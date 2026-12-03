class DashboardData {
  final String businessName;
  final String ownerName;
  final String currency;
  final double monthlyRevenue;
  final double monthlyProfit;
  final double revenueGrowthPct;
  final int todayOrdersCount;
  final int ordersCount;
  final int pendingOrdersCount;
  final double unpaidAmount;
  final int lowStockCount;
  final List<Map<String, dynamic>> weeklySales;
  final String hunarBriefing;
  final List<Map<String, dynamic>> upcomingPriorities;

  DashboardData({
    required this.businessName,
    required this.ownerName,
    required this.currency,
    required this.monthlyRevenue,
    required this.monthlyProfit,
    required this.revenueGrowthPct,
    required this.todayOrdersCount,
    required this.ordersCount,
    required this.pendingOrdersCount,
    required this.unpaidAmount,
    required this.lowStockCount,
    required this.weeklySales,
    required this.hunarBriefing,
    required this.upcomingPriorities,
  });

  factory DashboardData.fromJson(Map<String, dynamic> json) {
    return DashboardData(
      businessName: json['business_name'] ?? 'My Business',
      ownerName: json['owner_name'] ?? 'Owner',
      currency: json['currency'] ?? 'PKR',
      monthlyRevenue: (json['monthly_revenue'] as num?)?.toDouble() ?? 0.0,
      monthlyProfit: (json['monthly_profit'] as num?)?.toDouble() ?? 0.0,
      revenueGrowthPct: (json['revenue_growth_pct'] as num?)?.toDouble() ?? 0.0,
      todayOrdersCount: json['today_orders_count'] ?? 0,
      // Older servers do not send the total; fall back to the pending count
      ordersCount: json['orders_count'] ?? json['pending_orders_count'] ?? 0,
      pendingOrdersCount: json['pending_orders_count'] ?? 0,
      unpaidAmount: (json['unpaid_amount'] as num?)?.toDouble() ?? 0.0,
      lowStockCount: json['low_stock_count'] ?? 0,
      weeklySales: (json['weekly_sales'] as List?)?.map((e) => Map<String, dynamic>.from(e)).toList() ?? [],
      hunarBriefing: json['hunar_briefing'] ?? '',
      upcomingPriorities: (json['upcoming_priorities'] as List?)?.map((e) => Map<String, dynamic>.from(e)).toList() ?? [],
    );
  }
}
