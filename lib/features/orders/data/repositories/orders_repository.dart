import 'dart:convert';
import 'package:uuid/uuid.dart';
import '../../../../core/network/api_client.dart';
import '../../../../core/network/api_endpoints.dart';
import '../../../../core/database/local_database.dart';
import '../models/order_model.dart';

class OrdersRepository {
  final ApiClient apiClient;
  final LocalDatabase localDb = LocalDatabase.instance;
  final Uuid _uuid = const Uuid();

  OrdersRepository({required this.apiClient});

  Future<List<OrderModel>> getOrders({String? status, String? search}) async {
    // 1. What is cached locally (an unreadable cache counts as empty)
    final cached = await readCacheQuietly(() => localDb.getCachedOrders(statusFilter: status));
    List<OrderModel> localOrders = _withoutDuplicates(cached.map(_orderFromRow).toList());
    if (search != null && search.isNotEmpty) {
      localOrders = localOrders.where((o) =>
        o.customerName.toLowerCase().contains(search.toLowerCase()) ||
        o.orderNumber.toLowerCase().contains(search.toLowerCase())
      ).toList();
    }

    // 2. Fetch the latest from the server; fall back to the cache only when that fails
    final List<Map<String, dynamic>> serverList;
    try {
      final response = await apiClient.get(
        ApiEndpoints.orders,
        queryParameters: {
          if (status != null && status != 'All') 'status': status,
          if (search != null && search.isNotEmpty) 'search': search,
        },
      );
      serverList = (response.data as List).map((e) => Map<String, dynamic>.from(e)).toList();
    } catch (e) {
      // When offline, continue displaying previously cached data without throwing
      if (localOrders.isNotEmpty) {
        return localOrders;
      }
      rethrow;
    }

    // 3. Refresh the cache; this can never fail the load
    final rowsToCache = serverList.map((o) {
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
        'created_at': o['created_at'] ?? DateTime.now().toUtc().toIso8601String(),
        'updated_at': o['updated_at'] ?? DateTime.now().toUtc().toIso8601String(),
      };
    }).toList();

    final fullList = (search == null || search.isEmpty) && (status == null || status == 'All');
    await cacheQuietly(() => fullList ? localDb.syncServerOrders(rowsToCache) : localDb.upsertOrdersBatch(rowsToCache));

    // Return server authoritative list
    return serverList.map((e) => OrderModel.fromJson(e)).toList();
  }

  /// The cache can hold the same order twice (for example one copy stored by the list and one by the detail
  /// screen under different ids). Rows that are identical in every visible respect are one order.
  List<OrderModel> _withoutDuplicates(List<OrderModel> orders) {
    final seen = <String>{};
    return orders.where((o) {
      final key = '${o.orderNumber}|${o.customerName}|${o.deadline.toIso8601String()}|${o.totalAmount}';
      return seen.add(key);
    }).toList();
  }

  OrderModel _orderFromRow(Map<String, dynamic> row) {
    final Map<String, dynamic> mapped = Map<String, dynamic>.from(row);
    if (row['items_json'] != null) {
      try {
        mapped['items'] = jsonDecode(row['items_json']);
      } catch (_) {}
    }
    if (row['payments_json'] != null) {
      try {
        mapped['payments'] = jsonDecode(row['payments_json']);
      } catch (_) {}
    }
    return OrderModel.fromJson(mapped);
  }

  Map<String, dynamic> _cacheRowFor(OrderModel o, {required dynamic items, required dynamic payments}) => {
        'id': o.id.toString(),
        'order_number': o.orderNumber,
        'customer_id': o.customerId,
        'customer_name': o.customerName,
        'customer_phone': o.customerPhone,
        'deadline': o.deadline.toIso8601String(),
        'status': o.status,
        'total_amount': o.totalAmount,
        'cost_estimate': o.costEstimate,
        'customization': o.customization,
        'delivery_method': o.deliveryMethod,
        'notes': o.notes,
        'paid_amount': o.paidAmount,
        'remaining_balance': o.remainingBalance,
        'payment_status': o.paymentStatus,
        'sync_status': 'synced',
        'items_json': jsonEncode(items),
        'payments_json': jsonEncode(payments),
      };

  Future<OrderModel> getOrderById(int orderId) async {
    final OrderModel model;
    final dynamic raw;
    try {
      final response = await apiClient.get('${ApiEndpoints.orders}/$orderId');
      raw = response.data;
      model = OrderModel.fromJson(raw);
    } catch (_) {
      // Read from local cache if offline
      final cached = await readCacheQuietly(localDb.getCachedOrders);
      final match = cached.firstWhere(
        (r) => r['id']?.toString() == orderId.toString(),
        orElse: () => {},
      );
      if (match.isNotEmpty) {
        return _orderFromRow(match);
      }
      rethrow;
    }
    await cacheQuietly(() => localDb.upsertOrder(_cacheRowFor(model, items: raw['items'] ?? [], payments: raw['payments'] ?? [])));
    return model;
  }

  Future<OrderModel> updateOrderStatus(int orderId, String newStatus) async {
    final OrderModel updated;
    try {
      final endpoint = ApiEndpoints.orderStatus.replaceAll('{id}', orderId.toString());
      final response = await apiClient.post(endpoint, data: {'status': newStatus});
      updated = OrderModel.fromJson(response.data);
    } catch (e) {
      // A server that answered "no" (e.g. invalid status) is an error, not an offline change
      if (!isOfflineError(e)) rethrow;
      // Update locally when offline
      await localDb.updateOrderStatusLocally(orderId.toString(), newStatus);
      final cached = await readCacheQuietly(localDb.getCachedOrders);
      final match = cached.firstWhere((r) => r['id']?.toString() == orderId.toString(), orElse: () => {});
      if (match.isNotEmpty) {
        return _orderFromRow(match);
      }
      rethrow;
    }
    await cacheQuietly(() => localDb.updateOrderStatusLocally(orderId.toString(), newStatus));
    return updated;
  }

  /// Creates an order online or saves as an offline draft in SQLite
  Future<OrderModel> createOrder({
    required String customerName,
    required DateTime deadline,
    required List<Map<String, dynamic>> items,
    String? customization,
    String deliveryMethod = 'Pickup',
    double advancePayment = 0.0,
  }) async {
    final payload = {
      'customer_name': customerName,
      'deadline': deadline.toUtc().toIso8601String(), // an instant, not the phone's zone-less local time
      'items': items,
      'customization': customization,
      'delivery_method': deliveryMethod,
      'advance_payment': advancePayment,
    };

    final OrderModel serverOrder;
    final dynamic raw;
    try {
      final response = await apiClient.post(ApiEndpoints.orders, data: payload);
      raw = response.data;
      serverOrder = OrderModel.fromJson(raw);
    } catch (e) {
      // Only a request that never reached the server may be saved as an offline draft. If the server
      // answered (even with an error) a draft would be sent again later and could duplicate the order.
      if (!isOfflineError(e)) rethrow;
      // OFFLINE FALLBACK: Save order draft and sync operation atomically in SQLite
      final operationId = _uuid.v4();
      final localEntityId = 'local_${_uuid.v4().substring(0, 8)}';
      final orderNumber = 'HN-LOCAL-${DateTime.now().millisecondsSinceEpoch.toString().substring(8)}';
      final double totalAmount = items.fold(0.0, (sum, it) => sum + ((it['unit_price'] as num?)?.toDouble() ?? 0.0) * ((it['quantity'] as num?)?.toDouble() ?? 1.0));
      final double costEstimate = items.fold(0.0, (sum, it) => sum + ((it['estimated_unit_cost'] as num?)?.toDouble() ?? 0.0) * ((it['quantity'] as num?)?.toDouble() ?? 1.0));

      final orderRow = {
        'id': localEntityId,
        'order_number': orderNumber,
        'customer_id': 0,
        'customer_name': customerName,
        'deadline': deadline.toIso8601String(),
        'status': 'Draft',
        'total_amount': totalAmount,
        'cost_estimate': costEstimate,
        'customization': customization,
        'delivery_method': deliveryMethod,
        'paid_amount': advancePayment,
        'remaining_balance': (totalAmount - advancePayment).clamp(0.0, double.infinity),
        'payment_status': advancePayment >= totalAmount ? 'Paid' : (advancePayment > 0 ? 'Partially Paid' : 'Unpaid'),
        'sync_status': 'pending_sync',
        'items_json': jsonEncode(items),
        'payments_json': jsonEncode([]),
        'created_at': DateTime.now().toUtc().toIso8601String(),
        'updated_at': DateTime.now().toUtc().toIso8601String(),
      };

      final syncOpRow = {
        'operation_id': operationId,
        'entity_id': localEntityId,
        'entity_type': 'order',
        'operation_type': 'create',
        'payload_json': jsonEncode(payload),
        'sync_status': 'pending',
        'retry_count': 0,
        'created_at': DateTime.now().toUtc().toIso8601String(),
      };

      await localDb.saveOfflineOrderDraft(
        orderRow: orderRow,
        syncOpRow: syncOpRow,
      );

      final Map<String, dynamic> mapped = Map<String, dynamic>.from(orderRow);
      mapped['items'] = items;
      return OrderModel.fromJson(mapped);
    }

    // Cache the server's order; a cache problem never changes the fact that the order was saved
    await cacheQuietly(() => localDb.upsertOrder(_cacheRowFor(serverOrder, items: raw['items'] ?? items, payments: raw['payments'] ?? [])));
    return serverOrder;
  }
}
