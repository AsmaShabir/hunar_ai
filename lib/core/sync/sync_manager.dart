import 'dart:async';
import 'dart:convert';
import 'package:flutter/foundation.dart';
import '../database/local_database.dart';
import '../network/api_client.dart';
import '../network/api_endpoints.dart';
import '../network/connectivity_service.dart';

enum SyncStatusState { idle, syncing, success, failed }

class SyncManager {
  final ApiClient _apiClient;
  final ConnectivityService _connectivityService;
  final LocalDatabase _localDb = LocalDatabase.instance;

  final ValueNotifier<bool> isSyncingNotifier = ValueNotifier<bool>(false);
  final ValueNotifier<int> pendingCountNotifier = ValueNotifier<int>(0);
  final ValueNotifier<SyncStatusState> syncStatusNotifier =
      ValueNotifier<SyncStatusState>(SyncStatusState.idle);

  Timer? _periodicTimer;

  SyncManager({
    required ApiClient apiClient,
    required ConnectivityService connectivityService,
  })  : _apiClient = apiClient,
        _connectivityService = connectivityService {
    _init();
  }

  void _init() {
    updatePendingCount();

    // Trigger sync automatically when connection comes back online
    _connectivityService.isOnlineNotifier.addListener(() {
      if (_connectivityService.isOnline && pendingCountNotifier.value > 0) {
        syncNow();
      }
    });

    // Also periodic poll every 60 seconds if online
    _periodicTimer = Timer.periodic(const Duration(seconds: 60), (_) {
      if (_connectivityService.isOnline && !isSyncingNotifier.value) {
        syncNow();
      }
    });
  }

  Future<void> updatePendingCount() async {
    final count = await _localDb.getPendingSyncCount();
    pendingCountNotifier.value = count;
  }

  /// Manually or automatically trigger bidirectional synchronization
  Future<bool> syncNow() async {
    if (isSyncingNotifier.value) return false;

    final isOnline = await _connectivityService.checkIsOnline();
    if (!isOnline) {
      await updatePendingCount();
      return false;
    }

    try {
      isSyncingNotifier.value = true;
      syncStatusNotifier.value = SyncStatusState.syncing;

      // 1. PUSH pending local operations
      final pendingOps = await _localDb.getPendingSyncOperations();
      if (pendingOps.isNotEmpty) {
        final operationsPayload = pendingOps.map((op) {
          final payloadStr = op['payload_json'] as String? ?? '{}';
          final payloadMap = jsonDecode(payloadStr) as Map<String, dynamic>;
          return {
            'operation_id': op['operation_id'],
            'entity_id': op['entity_id'],
            'entity_type': op['entity_type'],
            'operation_type': op['operation_type'],
            'payload': payloadMap,
            'created_at': op['created_at'],
          };
        }).toList();

        final pushResponse = await _apiClient.post(
          ApiEndpoints.syncPush,
          data: {'operations': operationsPayload},
        );

        if (pushResponse.statusCode == 200 && pushResponse.data != null) {
          final results = (pushResponse.data['results'] as List?) ?? [];
          for (final res in results) {
            final opId = res['operation_id']?.toString() ?? '';
            final entId = res['entity_id']?.toString() ?? '';
            final status = res['status']?.toString();
            final serverId = res['server_id']?.toString();

            if (status == 'synced' || status == 'duplicate') {
              await _localDb.markSyncOperationSuccess(
                operationId: opId,
                entityId: entId,
                serverId: serverId,
              );
            } else {
              await _localDb.markSyncOperationFailed(
                opId,
                res['error']?.toString() ?? 'Sync failed on server',
              );
            }
          }
        }
      }

      // 2. PULL latest authoritative records from backend Firestore
      final pullResponse = await _apiClient.get(ApiEndpoints.syncPull);
      if (pullResponse.statusCode == 200 && pullResponse.data != null) {
        final data = pullResponse.data;

        // Upsert orders
        final ordersList = (data['orders'] as List?) ?? [];
        final orderRows = ordersList.map((o) {
          return {
            'id': o['id']?.toString() ?? '',
            'order_number': o['order_number'] ?? '',
            'customer_id': o['customer_id'] ?? 0,
            'customer_name': o['customer_name'] ?? 'Customer',
            'customer_phone': o['customer_phone'],
            'deadline': o['deadline'] ?? '',
            'status': o['status'] ?? 'New',
            'total_amount': (o['total_amount'] as num?)?.toDouble() ?? 0.0,
            'cost_estimate': (o['cost_estimate'] as num?)?.toDouble() ?? 0.0,
            'customization': o['customization'],
            'delivery_method': o['delivery_method'] ?? 'Pickup',
            'notes': o['notes'],
            'paid_amount': (o['paid_amount'] as num?)?.toDouble() ?? 0.0,
            'remaining_balance': (o['remaining_balance'] as num?)?.toDouble() ?? 0.0,
            'payment_status': o['payment_status'] ?? 'Unpaid',
            'sync_status': 'synced',
            'items_json': jsonEncode(o['items'] ?? []),
            'payments_json': jsonEncode(o['payments'] ?? []),
            'created_at': o['created_at'] ?? '',
            'updated_at': o['updated_at'] ?? '',
          };
        }).toList();
        await _localDb.upsertOrdersBatch(orderRows);

        // Upsert customers
        final customersList = (data['customers'] as List?) ?? [];
        final customerRows = customersList.map((c) {
          return {
            'id': c['id']?.toString() ?? '',
            'name': c['name'] ?? '',
            'phone': c['phone_optional'] ?? c['phone'],
            'notes': c['notes'],
            'total_orders': c['total_orders'] ?? 0,
            'total_spent': (c['total_spent'] as num?)?.toDouble() ?? 0.0,
            'outstanding_balance': (c['outstanding_balance'] as num?)?.toDouble() ?? 0.0,
            'sync_status': 'synced',
            'updated_at': c['updated_at'] ?? '',
          };
        }).toList();
        await _localDb.upsertCustomersBatch(customerRows);

        // Upsert products
        final productsList = (data['products'] as List?) ?? [];
        final productRows = productsList.map((p) {
          return {
            'id': p['id']?.toString() ?? '',
            'name': p['name'] ?? '',
            'category': p['category'] ?? 'Cakes',
            'description': p['description'],
            'selling_price': (p['selling_price'] as num?)?.toDouble() ?? 0.0,
            'estimated_cost': (p['estimated_cost'] as num?)?.toDouble() ?? 0.0,
            'production_minutes': p['production_minutes'] ?? 120,
            'materials_json': jsonEncode(p['materials'] ?? []),
            'updated_at': p['updated_at'] ?? '',
          };
        }).toList();
        await _localDb.upsertProductsBatch(productRows);

        // Upsert inventory
        final inventoryList = (data['inventory'] as List?) ?? [];
        final inventoryRows = inventoryList.map((i) {
          return {
            'id': i['id']?.toString() ?? '',
            'name': i['name'] ?? '',
            'unit': i['unit'] ?? 'kg',
            'quantity': (i['quantity'] as num?)?.toDouble() ?? 0.0,
            'reserved_quantity': (i['reserved_quantity'] as num?)?.toDouble() ?? 0.0,
            'cost_per_unit': (i['cost_per_unit'] as num?)?.toDouble() ?? 0.0,
            'low_stock_threshold': (i['low_stock_threshold'] as num?)?.toDouble() ?? 0.0,
            'available_unreserved': (i['available_unreserved'] as num?)?.toDouble() ?? 0.0,
            'updated_at': i['updated_at'] ?? '',
          };
        }).toList();
        await _localDb.upsertInventoryBatch(inventoryRows);
      }

      await updatePendingCount();
      syncStatusNotifier.value = SyncStatusState.success;
      return true;
    } catch (e) {
      if (kDebugMode) {
        print('SyncManager error: $e');
      }
      syncStatusNotifier.value = SyncStatusState.failed;
      await updatePendingCount();
      return false;
    } finally {
      isSyncingNotifier.value = false;
    }
  }

  void dispose() {
    _periodicTimer?.cancel();
    isSyncingNotifier.dispose();
    pendingCountNotifier.dispose();
    syncStatusNotifier.dispose();
  }
}
