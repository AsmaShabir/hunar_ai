import 'package:flutter/material.dart';

class AppColors {
  // Brand Palette
  static const Color primaryPlum = Color(0xFF54345F);
  static const Color secondaryOrchid = Color(0xFF8964A0);
  static const Color accentGold = Color(0xFFE9B980);
  static const Color backgroundCream = Color(0xFFFBF8F3);
  static const Color lightLavender = Color(0xFFEDE5F4);
  static const Color surfaceWhite = Color(0xFFFFFFFF);

  // Text
  static const Color textPrimary = Color(0xFF29232E);
  static const Color textSecondary = Color(0xFF756C7B);
  static const Color textMuted = Color(0xFFA197A7);

  // Semantic
  static const Color successEmerald = Color(0xFF16836B);
  static const Color warningAmber = Color(0xFFB7791F);
  static const Color errorRed = Color(0xFFC94A4A);
  static const Color border = Color(0xFFE7DFE9);

  // Gradients
  static const LinearGradient plumGradient = LinearGradient(
    colors: [Color(0xFF54345F), Color(0xFF3F2647)],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  static const LinearGradient lavenderCardGradient = LinearGradient(
    colors: [Color(0xFFF4EDF9), Color(0xFFEDE5F4)],
    begin: Alignment.topCenter,
    end: Alignment.bottomCenter,
  );
}
