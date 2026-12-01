import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';
import 'package:dio/dio.dart';
import 'package:hunar_ai/core/database/local_database.dart';
import 'package:hunar_ai/core/network/api_client.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

/// Points the real LocalDatabase at a fresh temporary SQLite file (desktop SQLite via ffi), so tests run the
/// same SQL the phone runs. Returns the folder holding the database file.
Future<String> useFreshSqlite() async {
  sqfliteFfiInit();
  databaseFactory = databaseFactoryFfi;
  await LocalDatabase.instance.close();
  final dir = Directory.systemTemp.createTempSync('hunar_sqlite_');
  await databaseFactoryFfi.setDatabasesPath(dir.path);
  return dir.path;
}

/// Answers HTTP calls from a table of canned responses; throws a connection error for anything unlisted
/// (which is how the repositories see "offline").
class StubAdapter implements HttpClientAdapter {
  final Map<String, Object? Function(RequestOptions)> routes = {};
  final List<String> calls = [];
  bool offline = false;

  void on(String method, String path, Object? Function(RequestOptions) handler) => routes['$method $path'] = handler;

  @override
  Future<ResponseBody> fetch(RequestOptions options, Stream<Uint8List>? requestStream, Future<void>? cancelFuture) async {
    final key = '${options.method} ${options.path}';
    calls.add(key);
    if (offline) {
      throw DioException(requestOptions: options, type: DioExceptionType.connectionError, message: 'offline');
    }
    final handler = routes[key];
    if (handler == null) {
      throw DioException(requestOptions: options, type: DioExceptionType.connectionError, message: 'no route $key');
    }
    final body = handler(options);
    return ResponseBody.fromString(
      jsonEncode(body),
      200,
      headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
    );
  }

  @override
  void close({bool force = false}) {}
}

ApiClient stubbedClient(StubAdapter adapter) {
  final client = ApiClient(baseUrl: 'http://stub.local');
  client.dio.httpClientAdapter = adapter;
  return client;
}
