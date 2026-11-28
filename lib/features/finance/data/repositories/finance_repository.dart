import '../../../../core/network/api_client.dart';
import '../../../../core/network/api_endpoints.dart';
import '../models/finance_models.dart';

class FinanceRepository {
  final ApiClient apiClient;

  FinanceRepository({required this.apiClient});

  Future<FinanceSummary> getSummary() async {
    final response = await apiClient.get(ApiEndpoints.financeSummary);
    return FinanceSummary.fromJson(response.data);
  }

  Future<PricingResult> calculatePrice({
    required double ingredientsCost,
    double packagingCost = 0.0,
    double utilitiesCost = 0.0,
    double deliveryCost = 0.0,
    double labourCost = 0.0,
    double desiredMargin = 40.0,
  }) async {
    final response = await apiClient.post(
      ApiEndpoints.calculatePrice,
      data: {
        'ingredients_cost': ingredientsCost,
        'packaging_cost': packagingCost,
        'utilities_cost': utilitiesCost,
        'delivery_cost': deliveryCost,
        'labour_cost': labourCost,
        'desired_margin_percent': desiredMargin,
        'round_to_nearest': 50,
      },
    );
    return PricingResult.fromJson(response.data);
  }

  Future<void> recordPayment({
    required int orderId,
    required double amount,
    required String method,
    String? reference,
    String? notes,
  }) async {
    await apiClient.post(
      ApiEndpoints.payments,
      data: {
        'order_id': orderId,
        'amount': amount,
        'method': method,
        'reference': reference,
        'notes': notes,
      },
    );
  }

  Future<List<ExpenseModel>> getExpenses() async {
    final response = await apiClient.get(ApiEndpoints.expenses);
    return (response.data as List)
        .map((e) => ExpenseModel.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }

  Future<void> addExpense({
    required String title,
    required String category,
    required double amount,
    String? notes,
  }) async {
    await apiClient.post(
      ApiEndpoints.expenses,
      data: {
        'title': title,
        'category': category,
        'amount': amount,
        'notes': notes,
      },
    );
  }
}
