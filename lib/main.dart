import 'package:flutter/material.dart';
import 'injection/service_locator.dart';
import 'app.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  setupServiceLocator();
  runApp(const HunarApp());
}
