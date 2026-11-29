import 'dart:async';
import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter/foundation.dart';
import 'api_client.dart';
import 'api_endpoints.dart';

class ConnectivityService {
  final Connectivity _connectivity = Connectivity();
  final ApiClient? _apiClient;

  final ValueNotifier<bool> isOnlineNotifier = ValueNotifier<bool>(true);
  StreamSubscription<List<ConnectivityResult>>? _subscription;

  ConnectivityService({ApiClient? apiClient}) : _apiClient = apiClient {
    _init();
  }

  bool get isOnline => isOnlineNotifier.value;

  void _init() {
    _subscription = _connectivity.onConnectivityChanged.listen((results) async {
      final hasConnection = results.any((r) => r != ConnectivityResult.none);
      if (!hasConnection) {
        isOnlineNotifier.value = false;
      } else {
        // Double check backend reachability
        final backendAlive = await checkBackendReachable();
        isOnlineNotifier.value = backendAlive;
      }
    });

    // Initial check
    checkIsOnline();
  }

  Future<bool> checkIsOnline() async {
    try {
      final results = await _connectivity.checkConnectivity();
      final hasConnection = results.any((r) => r != ConnectivityResult.none);
      if (!hasConnection) {
        isOnlineNotifier.value = false;
        return false;
      }
      final reachable = await checkBackendReachable();
      isOnlineNotifier.value = reachable;
      return reachable;
    } catch (_) {
      isOnlineNotifier.value = false;
      return false;
    }
  }

  Future<bool> checkBackendReachable() async {
    if (_apiClient == null) return true;
    try {
      final resp = await _apiClient.get(ApiEndpoints.health).timeout(
        const Duration(seconds: 4),
      );
      return resp.statusCode == 200;
    } catch (_) {
      // If health check times out or network error, backend is not reachable
      return false;
    }
  }

  void dispose() {
    _subscription?.cancel();
    isOnlineNotifier.dispose();
  }
}
