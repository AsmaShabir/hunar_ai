import 'package:get_it/get_it.dart';
import '../core/network/api_client.dart';
import '../features/dashboard/data/repositories/dashboard_repository.dart';
import '../features/dashboard/presentation/bloc/dashboard_bloc.dart';
import '../features/assistant/data/repositories/assistant_repository.dart';
import '../features/assistant/presentation/bloc/assistant_bloc.dart';
import '../features/orders/data/repositories/orders_repository.dart';
import '../features/orders/presentation/bloc/orders_bloc.dart';
import '../features/finance/data/repositories/finance_repository.dart';
import '../features/finance/presentation/bloc/finance_bloc.dart';
import '../features/inventory/data/repositories/inventory_repository.dart';
import '../features/inventory/presentation/bloc/inventory_bloc.dart';
import '../features/schedule/data/repositories/schedule_repository.dart';
import '../features/customers/data/repositories/customers_repository.dart';
import '../features/products/data/repositories/products_repository.dart';
import '../core/database/local_database.dart';
import '../core/network/connectivity_service.dart';
import '../core/sync/sync_manager.dart';

final getIt = GetIt.instance;

void setupServiceLocator() {
  // Core
  getIt.registerLazySingleton<ApiClient>(() => ApiClient());
  getIt.registerLazySingleton<ConnectivityService>(() => ConnectivityService(apiClient: getIt<ApiClient>()));
  getIt.registerLazySingleton<LocalDatabase>(() => LocalDatabase.instance);
  getIt.registerLazySingleton<SyncManager>(
    () => SyncManager(
      apiClient: getIt<ApiClient>(),
      connectivityService: getIt<ConnectivityService>(),
    ),
  );

  // Repositories
  getIt.registerLazySingleton<DashboardRepository>(
    () => DashboardRepository(apiClient: getIt<ApiClient>()),
  );
  getIt.registerLazySingleton<AssistantRepository>(
    () => AssistantRepository(apiClient: getIt<ApiClient>()),
  );
  getIt.registerLazySingleton<OrdersRepository>(
    () => OrdersRepository(apiClient: getIt<ApiClient>()),
  );
  getIt.registerLazySingleton<FinanceRepository>(
    () => FinanceRepository(apiClient: getIt<ApiClient>()),
  );
  getIt.registerLazySingleton<InventoryRepository>(
    () => InventoryRepository(apiClient: getIt<ApiClient>()),
  );
  getIt.registerLazySingleton<ScheduleRepository>(
    () => ScheduleRepository(apiClient: getIt<ApiClient>()),
  );
  getIt.registerLazySingleton<CustomersRepository>(
    () => CustomersRepository(apiClient: getIt<ApiClient>()),
  );
  getIt.registerLazySingleton<ProductsRepository>(
    () => ProductsRepository(apiClient: getIt<ApiClient>()),
  );

  // BLoCs (Factory so new instances can be provided where needed)
  getIt.registerFactory<DashboardBloc>(
    () => DashboardBloc(repository: getIt<DashboardRepository>()),
  );
  getIt.registerLazySingleton<AssistantBloc>(
    () => AssistantBloc(repository: getIt<AssistantRepository>()),
  );
  getIt.registerFactory<OrdersBloc>(
    () => OrdersBloc(repository: getIt<OrdersRepository>()),
  );
  getIt.registerFactory<FinanceBloc>(
    () => FinanceBloc(repository: getIt<FinanceRepository>()),
  );
  getIt.registerFactory<InventoryBloc>(
    () => InventoryBloc(repository: getIt<InventoryRepository>()),
  );
}
