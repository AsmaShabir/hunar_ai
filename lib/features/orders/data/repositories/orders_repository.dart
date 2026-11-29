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
    // 1. Load available records from local SQLite first
    final cached = await localDb.getCachedOrders(statusFilter: status);
    List<OrderModel> localOrders = [];
    if (cached.isNotEmpty) {
      localOrders = cached.map((row) {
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
      }).toList();

      if (search != null && search.isNotEmpty) {
        localOrders = localOrders.where((o) =>
          o.customerName.toLowerCase().contains(search.toLowerCase()) ||
          o.orderNumber.toLowerCase().contains(search.toLowerCase())
        ).toList();
      }
    }

    // 2. Fetch latest records through FastAPI if reachable
    try {
      final response = await apiClient.get(
        ApiEndpoints.orders,
        queryParameters: {
          if (status != null && status != 'All') 'status': status,
          if (search != null && search.isNotEmpty) 'search': search,
        },
      );

      final serverList = (response.data as List)
          .map((e) => Map<String, dynamic>.from(e))
          .toList();

      // Update SQLite with the latest server data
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

      if (search == null || search.isEmpty) {
        if (status == null || status == 'All') {
          await localDb.syncServerOrders(rowsToCache);
        } else {
          await localDb.upsertOrdersBatch(rowsToCache);
        }
      } else {
        await localDb.upsertOrdersBatch(rowsToCache);
      }

      // Return server authoritative list
      return serverList.map((e) => OrderModel.fromJson(e)).toList();
    } catch (e) {
      // When offline, continue displaying previously cached data without throwing
      if (localOrders.isNotEmpty) {
        return localOrders;
      }
      rethrow;
    }
  }

  Future<OrderModel> getOrderById(int orderId) async {
    try {
      final response = await apiClient.get('${ApiEndpoints.orders}/$orderId');
      final model = OrderModel.fromJson(response.data);
      // Cache single order
      await localDb.upsertOrder({
        'id': model.id.toString(),
        'order_number': model.orderNumber,
        'customer_id': model.customerId,
        'customer_name': model.customerName,
        'customer_phone': model.customerPhone,
        'deadline': model.deadline.toIso8601String(),
        'status': model.status,
        'total_amount': model.totalAmount,
        'cost_estimate': model.costEstimate,
        'customization': model.customization,
        'delivery_method': model.deliveryMethod,
        'notes': model.notes,
        'paid_amount': model.paidAmount,
        'remaining_balance': model.remainingBalance,
        'payment_status': model.paymentStatus,
        'sync_status': 'synced',
        'items_json': jsonEncode(response.data['items'] ?? []),
        'payments_json': jsonEncode(response.data['payments'] ?? []),
      });
      return model;
    } catch (_) {
      // Read from local cache if offline
      final cached = await localDb.getCachedOrders();
      final match = cached.firstWhere(
        (r) => r['id']?.toString() == orderId.toString(),
        orElse: () => {},
      );
      if (match.isNotEmpty) {
        final Map<String, dynamic> mapped = Map<String, dynamic>.from(match);
        if (match['items_json'] != null) {
          mapped['items'] = jsonDecode(match['items_json']);
        }
        return OrderModel.fromJson(mapped);
      }
      rethrow;
    }
  }

  Future<OrderModel> updateOrderStatus(int orderId, String newStatus) async {
    try {
      final endpoint = ApiEndpoints.orderStatus.replaceAll('{id}', orderId.toString());
      final response = await apiClient.post(endpoint, data: {'status': newStatus});
      final updated = OrderModel.fromJson(response.data);
      await localDb.updateOrderStatusLocally(orderId.toString(), newStatus);
      return updated;
    } catch (_) {
      // Update locally when offline
      await localDb.updateOrderStatusLocally(orderId.toString(), newStatus);
      final cached = await localDb.getCachedOrders();
      final match = cached.firstWhere((r) => r['id']?.toString() == orderId.toString(), orElse: () => {});
      if (match.isNotEmpty) {
        return OrderModel.fromJson(match);
      }
      rethrow;
    }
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
      'deadline': deadline.toIso8601String(),
      'items': items,
      'customization': customization,
      'delivery_method': deliveryMethod,
      'advance_payment': advancePayment,
    };

    try {
      final response = await apiClient.post(ApiEndpoints.orders, data: payload);
      final serverOrder = OrderModel.fromJson(response.data);
      // Cache server order
      await localDb.upsertOrder({
        'id': serverOrder.id.toString(),
        'order_number': serverOrder.orderNumber,
        'customer_id': serverOrder.customerId,
        'customer_name': serverOrder.customerName,
        'customer_phone': serverOrder.customerPhone,
        'deadline': serverOrder.deadline.toIso8601String(),
        'status': serverOrder.status,
        'total_amount': serverOrder.totalAmount,
        'cost_estimate': serverOrder.costEstimate,
        'customization': serverOrder.customization,
        'delivery_method': serverOrder.deliveryMethod,
        'notes': serverOrder.notes,
        'paid_amount': serverOrder.paidAmount,
        'remaining_balance': serverOrder.remainingBalance,
        'payment_status': serverOrder.paymentStatus,
        'sync_status': 'synced',
        'items_json': jsonEncode(response.data['items'] ?? items),
        'payments_json': jsonEncode(response.data['payments'] ?? []),
      });
      return serverOrder;
    } catch (e) {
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
  }
}
