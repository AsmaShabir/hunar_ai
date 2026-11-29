import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import '../../features/dashboard/presentation/pages/dashboard_page.dart';
import '../../features/orders/presentation/pages/orders_page.dart';
import '../../features/assistant/presentation/pages/assistant_page.dart';
import '../../features/business/presentation/pages/business_hub_page.dart';
import '../../features/settings/presentation/pages/profile_page.dart';
import '../../features/orders/presentation/pages/smart_scanner_page.dart';
import '../../features/orders/presentation/pages/order_detail_page.dart';
import '../../features/finance/presentation/pages/finance_page.dart';
import '../../features/finance/presentation/pages/pricing_calculator_page.dart';
import '../../features/inventory/presentation/pages/inventory_page.dart';
import '../../features/inventory/presentation/pages/shopping_list_page.dart';
import '../../features/schedule/presentation/pages/schedule_page.dart';
import '../../features/customers/presentation/pages/customers_page.dart';
import '../../features/products/presentation/pages/products_page.dart';
import '../../features/onboarding/presentation/pages/splash_page.dart';
import '../../features/onboarding/presentation/pages/onboarding_page.dart';
import '../../features/onboarding/presentation/pages/business_setup_page.dart';
import '../../features/auth/presentation/pages/auth_page.dart';
import '../widgets/main_scaffold.dart';

final GlobalKey<NavigatorState> _rootNavigatorKey = GlobalKey<NavigatorState>();
final GlobalKey<NavigatorState> _shellNavigatorKey = GlobalKey<NavigatorState>();

final appRouter = GoRouter(
  navigatorKey: _rootNavigatorKey,
  initialLocation: '/splash',
  routes: [
    GoRoute(
      path: '/splash',
      builder: (context, state) => const SplashPage(),
    ),
    GoRoute(
      path: '/onboarding',
      builder: (context, state) => const OnboardingPage(),
    ),
    GoRoute(
      path: '/auth',
      builder: (context, state) => const AuthPage(),
    ),
    GoRoute(
      path: '/business-setup',
      builder: (context, state) => const BusinessSetupPage(),
    ),
    ShellRoute(
      navigatorKey: _shellNavigatorKey,
      builder: (context, state, child) {
        return MainScaffold(child: child);
      },
      routes: [
        GoRoute(
          path: '/dashboard',
          builder: (context, state) => const DashboardPage(),
        ),
        GoRoute(
          path: '/orders',
          builder: (context, state) => const OrdersPage(),
        ),
        GoRoute(
          path: '/assistant',
          builder: (context, state) => const AssistantPage(),
        ),
        GoRoute(
          path: '/business',
          builder: (context, state) => const BusinessHubPage(),
        ),
        GoRoute(
          path: '/profile',
          builder: (context, state) => const ProfilePage(),
        ),
      ],
    ),
    // Sub-screens pushed over root navigator
    GoRoute(
      path: '/scan-order',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) => const SmartScannerPage(),
    ),
    GoRoute(
      path: '/orders/:id',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) {
        final id = int.tryParse(state.pathParameters['id'] ?? '0') ?? 0;
        return OrderDetailPage(orderId: id);
      },
    ),
    GoRoute(
      path: '/finance',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) => const FinancePage(),
    ),
    GoRoute(
      path: '/pricing-calculator',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) => const PricingCalculatorPage(),
    ),
    GoRoute(
      path: '/inventory',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) => const InventoryPage(),
    ),
    GoRoute(
      path: '/shopping-list',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) => const ShoppingListPage(),
    ),
    GoRoute(
      path: '/schedule',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) => const SchedulePage(),
    ),
    GoRoute(
      path: '/customers',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) => const CustomersPage(),
    ),
    GoRoute(
      path: '/products',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) => const ProductsPage(),
    ),
  ],
);
