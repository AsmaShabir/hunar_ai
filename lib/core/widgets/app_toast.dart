import 'package:flutter/material.dart';
import '../constants/app_colors.dart';

class AppToast {
  static void showSuccess(
    BuildContext context,
    String message, {
    String? title,
  }) {
    _showCustomToast(
      context,
      message: message,
      title: title ?? 'Success',
      icon: Icons.check_circle_rounded,
      iconColor: AppColors.successEmerald,
      borderColor: AppColors.successEmerald.withValues(alpha: 0.4),
      backgroundColor: const Color(0xFFF0FDF4), // soft emerald tint
    );
  }

  static void showError(
    BuildContext context,
    dynamic errorOrMessage, {
    String? title,
  }) {
    String userMessage = _parseErrorMessage(errorOrMessage);
    _showCustomToast(
      context,
      message: userMessage,
      title: title ?? 'Notice',
      icon: Icons.error_outline_rounded,
      iconColor: AppColors.errorRed,
      borderColor: AppColors.errorRed.withValues(alpha: 0.4),
      backgroundColor: const Color(0xFFFEF2F2), // soft ruby tint
    );
  }

  static void showInfo(
    BuildContext context,
    String message, {
    String? title,
  }) {
    _showCustomToast(
      context,
      message: message,
      title: title ?? 'Hunar AI',
      icon: Icons.auto_awesome,
      iconColor: AppColors.primaryPlum,
      borderColor: AppColors.secondaryOrchid.withValues(alpha: 0.4),
      backgroundColor: AppColors.lightLavender,
    );
  }

  static String _parseErrorMessage(dynamic error) {
    if (error == null) return 'An unexpected error occurred.';

    // Check if error is DioException or has response data with 'detail'
    try {
      final responseData = (error as dynamic)?.response?.data;
      if (responseData is Map && responseData.containsKey('detail')) {
        return responseData['detail'].toString();
      }
    } catch (_) {}

    final raw = error.toString();

    if (raw.contains('status code of 500')) {
      return 'Server is busy or restarting. Please try again in a moment.';
    }

    if (raw.contains('status code of 400') || raw.contains('Bad Request')) {
      if (raw.contains('already been executed')) {
        return 'This action has already been confirmed and saved.';
      }
      if (raw.contains('exceeds remaining balance')) {
        return 'The entered payment exceeds the remaining order balance.';
      }
      return 'Could not process request. Please check details and try again.';
    }

    if (raw.contains('Connection refused') || raw.contains('SocketException') || raw.contains('Failed host lookup')) {
      return 'Unable to reach backend server. Please verify backend is running.';
    }

    if (raw.contains('timeout') || raw.contains('timed out')) {
      return 'Server response timed out. Please try again.';
    }

    // Clean any prefix like "Exception: " or DioException header
    if (raw.contains('DioException')) {
      return 'Server communication error. Please try again.';
    }

    return raw.replaceFirst('Exception: ', '').split('\n').first;
  }

  static void _showCustomToast(
    BuildContext context, {
    required String message,
    required String title,
    required IconData icon,
    required Color iconColor,
    required Color borderColor,
    required Color backgroundColor,
  }) {
    ScaffoldMessenger.of(context).removeCurrentSnackBar();
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        behavior: SnackBarBehavior.floating,
        backgroundColor: Colors.transparent,
        elevation: 0,
        margin: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
        duration: const Duration(seconds: 3),
        content: Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
          decoration: BoxDecoration(
            color: backgroundColor,
            borderRadius: BorderRadius.circular(18),
            border: Border.all(color: borderColor, width: 1.2),
            boxShadow: [
              BoxShadow(
                color: Colors.black.withValues(alpha: 0.08),
                blurRadius: 16,
                offset: const Offset(0, 6),
              ),
            ],
          ),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                padding: const EdgeInsets.all(6),
                decoration: BoxDecoration(
                  color: iconColor.withValues(alpha: 0.15),
                  shape: BoxShape.circle,
                ),
                child: Icon(icon, color: iconColor, size: 20),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title,
                      style: TextStyle(
                        fontSize: 13.5,
                        fontWeight: FontWeight.bold,
                        color: iconColor,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      message,
                      style: const TextStyle(
                        fontSize: 13,
                        color: AppColors.textPrimary,
                        height: 1.35,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
