class ApiEndpoints {
  // Configurable base URL:
  // On iOS Simulator / macOS desktop: http://127.0.0.1:8000
  // On Android emulator: http://10.0.2.2:8000
  static const String defaultBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'https://hunar-ai-jet.vercel.app',
  );

  static const String health = '/health';
  static const String dashboard = '/business/dashboard';
  static const String businessProfile = '/business/profile';
  static const String seedDemo = '/business/demo/seed';

  static const String agentChat = '/agent/chat';
  static const String analyzeOrder = '/agent/analyze-order';
  static const String approveAction = '/agent/actions/{id}/approve';
  static const String rejectAction = '/agent/actions/{id}/reject';

  static const String orders = '/orders';
  static const String orderStatus = '/orders/{id}/status';

  static const String customers = '/customers';
  static const String products = '/products';
  static const String inventory = '/inventory';
  static const String stockAdjustments = '/inventory/adjustments';
  static const String shoppingLists = '/inventory/shopping-lists';

  static const String financeSummary = '/finance/summary';
  static const String calculatePrice = '/finance/calculate-price';
  static const String payments = '/finance/payments';
  static const String expenses = '/finance/expenses';

  static const String schedule = '/schedule';
  static const String notifications = '/notifications';

  static const String syncPush = '/sync/push';
  static const String syncPull = '/sync/pull';
}
