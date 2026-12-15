import 'package:material_ui/material_ui.dart';

import 'motion.dart';

/// Pulsing placeholder block. Static with reduced motion.
class Skeleton extends StatefulWidget {
  const Skeleton({super.key, this.width, this.height = 16, this.radius = 8});

  final double? width;
  final double height;
  final double radius;

  @override
  State<Skeleton> createState() => _SkeletonState();
}

class _SkeletonState extends State<Skeleton> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(vsync: this, duration: const Duration(milliseconds: 1300));

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (reduceMotion(context)) {
      _c.stop();
    } else if (!_c.isAnimating) {
      _c.repeat(reverse: true);
    }
  }

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final base = Theme.of(context).colorScheme.surfaceContainerHighest;
    return AnimatedBuilder(
      animation: _c,
      builder: (context, _) => Container(
        width: widget.width,
        height: widget.height,
        decoration: BoxDecoration(color: base.withValues(alpha: 0.55 + 0.45 * Curves.easeInOut.transform(_c.value)), borderRadius: BorderRadius.circular(widget.radius)),
      ),
    );
  }
}

/// Placeholder list shown while a list of videos loads: rows shaped like [VideoCard] in compact form.
class VideoListSkeleton extends StatelessWidget {
  const VideoListSkeleton({super.key});

  @override
  Widget build(BuildContext context) => Semantics(
        label: 'Loading',
        child: ExcludeSemantics(
          child: ListView.separated(
            physics: const NeverScrollableScrollPhysics(),
            padding: const EdgeInsets.all(16),
            itemCount: 6,
            separatorBuilder: (_, _) => const SizedBox(height: 10),
            itemBuilder: (_, i) => i == 0
                ? const AspectRatio(aspectRatio: 16 / 8.5, child: Skeleton(height: double.infinity, radius: 22))
                : const Row(children: [
                    SizedBox(width: 136, child: AspectRatio(aspectRatio: 16 / 9, child: Skeleton(height: double.infinity, radius: 12))),
                    SizedBox(width: 12),
                    Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Skeleton(height: 14), SizedBox(height: 8), Skeleton(width: 120, height: 11), SizedBox(height: 10), Skeleton(width: 56, height: 16, radius: 8)])),
                  ]),
          ),
        ),
      );
}
