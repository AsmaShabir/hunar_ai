import 'package:flutter/material.dart';
import '../constants/app_colors.dart';

class HunarLogo extends StatelessWidget {
  final double size;
  final bool showText;
  final Color? color;

  const HunarLogo({
    super.key,
    this.size = 36,
    this.showText = true,
    this.color,
  }) : super();

  @override
  Widget build(BuildContext context) {
    final plum = color ?? AppColors.primaryPlum;
    return Row(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        Container(
          width: size,
          height: size,
          decoration: BoxDecoration(
            color: plum,
            borderRadius: BorderRadius.circular(size * 0.3),
            boxShadow: [
              BoxShadow(
                color: plum.withValues(alpha: 0.25),
                blurRadius: 10,
                offset: const Offset(0, 4),
              ),
            ],
          ),
          child: Stack(
            alignment: Alignment.center,
            children: [
              Text(
                'H',
                style: TextStyle(
                  color: Colors.white,
                  fontSize: size * 0.55,
                  fontWeight: FontWeight.w900,
                  fontFamily: 'serif',
                ),
              ),
              Positioned(
                top: size * 0.16,
                right: size * 0.16,
                child: Icon(
                  Icons.auto_awesome,
                  size: size * 0.32,
                  color: AppColors.accentGold,
                ),
              ),
            ],
          ),
        ),
        if (showText) ...[
          const SizedBox(width: 10),
          RichText(
            text: TextSpan(
              text: 'hunar',
              style: TextStyle(
                color: plum,
                fontSize: size * 0.65,
                fontWeight: FontWeight.w800,
                letterSpacing: -0.5,
              ),
              children: const [
                TextSpan(
                  text: '.',
                  style: TextStyle(
                    color: AppColors.accentGold,
                    fontSize: 26,
                    fontWeight: FontWeight.w900,
                  ),
                ),
              ],
            ),
          ),
        ],
      ],
    );
  }
}
