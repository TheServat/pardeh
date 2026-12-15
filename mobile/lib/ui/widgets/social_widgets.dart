import 'package:material_ui/material_ui.dart';

import '../../domain/social.dart';
import '../l10n/app_localizations.dart';
import '../layout/adaptive.dart';
import '../theme/app_theme.dart';
import 'bidi.dart';
import 'format.dart';
import 'motion.dart';

/// "5 min ago", "3 h ago", "2 d ago", then the date.
String relativeTime(L10n l, DateTime at, {DateTime? now}) {
  final d = (now ?? DateTime.now()).difference(at);
  if (d.inMinutes < 1) return l.timeNow;
  if (d.inMinutes < 60) return l.timeMinutes(d.inMinutes);
  if (d.inHours < 24) return l.timeHours(d.inHours);
  if (d.inDays < 30) return l.timeDays(d.inDays);
  String two(int n) => n.toString().padLeft(2, '0');
  return '${at.year}-${two(at.month)}-${two(at.day)}';
}

/// Round avatar: the picture when there is one, otherwise the first letter on a gradient picked from the name.
class Avatar extends StatelessWidget {
  const Avatar({super.key, required this.name, this.url, this.size = 40, this.ring = false});

  final String name;
  final String? url;
  final double size;
  final bool ring;

  static const List<List<Color>> _palettes = [
    [Color(0xFF5B52E6), Color(0xFF8D85F7)],
    [Color(0xFFD9812F), Color(0xFFF59A4E)],
    [Color(0xFF2F9E6A), Color(0xFF6FD69A)],
    [Color(0xFF3A78D8), Color(0xFF86B9FF)],
    [Color(0xFFC4437A), Color(0xFFFF8AB4)],
  ];

  @override
  Widget build(BuildContext context) {
    final letter = name.trim().isEmpty ? '·' : String.fromCharCode(name.trim().runes.first).toUpperCase();
    final colors = _palettes[name.runes.fold<int>(0, (a, b) => a + b) % _palettes.length];
    final disc = Container(
      width: size,
      height: size,
      alignment: Alignment.center,
      decoration: BoxDecoration(shape: BoxShape.circle, gradient: LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: colors)),
      child: url != null
          ? ClipOval(child: Image.network(url!, width: size, height: size, fit: BoxFit.cover, errorBuilder: (_, _, _) => Text(letter, style: TextStyle(color: Colors.white, fontWeight: FontWeight.w800, fontSize: size * 0.42))))
          : Text(letter, style: TextStyle(color: Colors.white, fontWeight: FontWeight.w800, fontSize: size * 0.42)),
    );
    return ExcludeSemantics(
      child: ring
          ? Container(padding: const EdgeInsets.all(2.5), decoration: const BoxDecoration(shape: BoxShape.circle, gradient: OlyTokens.cta), child: Container(padding: const EdgeInsets.all(2), decoration: BoxDecoration(shape: BoxShape.circle, color: Theme.of(context).scaffoldBackgroundColor), child: disc))
          : disc,
    );
  }
}

/// Icon with a count (star, comment, save). Turning on pops the icon with a spring and a burst of haptics; the count
/// slides to its new value. Optimistic: the parent flips [active] before the server answers.
class ReactionButton extends StatefulWidget {
  const ReactionButton({super.key, required this.icon, required this.activeIcon, required this.count, required this.active, required this.label, required this.onTap, this.activeColor});

  final IconData icon;
  final IconData activeIcon;
  final int count;
  final bool active;
  final String label;
  final VoidCallback onTap;
  final Color? activeColor;

  @override
  State<ReactionButton> createState() => _ReactionButtonState();
}

class _ReactionButtonState extends State<ReactionButton> with SingleTickerProviderStateMixin {
  late final AnimationController _pop = AnimationController(vsync: this, duration: const Duration(milliseconds: 480));

  // Pop: up to 1.5x, then a springy settle.
  late final Animation<double> _scale = TweenSequence<double>([
    TweenSequenceItem(tween: Tween(begin: 1.0, end: 1.5).chain(CurveTween(curve: Curves.easeOut)), weight: 35),
    TweenSequenceItem(tween: Tween(begin: 1.5, end: 1.0).chain(CurveTween(curve: Curves.elasticOut)), weight: 65),
  ]).animate(_pop);

  @override
  void didUpdateWidget(ReactionButton old) {
    super.didUpdateWidget(old);
    if (!old.active && widget.active && !reduceMotion(context)) _pop.forward(from: 0);
  }

  @override
  void dispose() {
    _pop.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final on = widget.active;
    final color = on ? (widget.activeColor ?? t.colorScheme.secondary) : t.colorScheme.onSurfaceVariant;
    return Semantics(
      button: true,
      toggled: on,
      label: '${widget.label}, ${widget.count}',
      excludeSemantics: true,
      child: FocusRing(
        radius: 24,
        child: InkWell(
          borderRadius: BorderRadius.circular(24),
          onTap: widget.onTap,
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 48, minWidth: 48),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 10),
              child: Row(mainAxisSize: MainAxisSize.min, children: [
                ScaleTransition(
                  scale: _scale,
                  child: Icon(on ? widget.activeIcon : widget.icon, color: color, size: 24),
                ),
                const SizedBox(width: 5),
                AnimatedSwitcher(
                  duration: motion(context, const Duration(milliseconds: 220)),
                  transitionBuilder: (w, a) => FadeTransition(opacity: a, child: SlideTransition(position: Tween(begin: const Offset(0, 0.5), end: Offset.zero).animate(a), child: w)),
                  child: Text(compactCount(L10n.of(context), widget.count), key: ValueKey(widget.count), style: t.textTheme.labelLarge?.copyWith(color: color, fontWeight: on ? FontWeight.w800 : FontWeight.w600)),
                ),
              ]),
            ),
          ),
        ),
      ),
    );
  }
}

/// A source label: "Official" with the Pisheyar mark, or the author's avatar, name and a "Community" tag.
class OriginBadge extends StatelessWidget {
  const OriginBadge({super.key, required this.official, this.author, this.small = false});

  final bool official;
  final Contributor? author;
  final bool small;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final h = small ? 20.0 : 26.0;
    if (official) {
      return Semantics(
        label: l.officialRoadmap,
        excludeSemantics: true,
        child: DecoratedBox(
          decoration: BoxDecoration(gradient: OlyTokens.brand, borderRadius: BorderRadius.circular(999)),
          child: Padding(
            padding: EdgeInsetsDirectional.fromSTEB(3, 2, small ? 8 : 10, 2),
            child: Row(mainAxisSize: MainAxisSize.min, children: [
              ClipOval(child: Image.asset('assets/brand/icon.webp', width: h - 4, height: h - 4)),
              const SizedBox(width: 5),
              Text(l.officialRoadmap, style: TextStyle(color: Colors.white, fontWeight: FontWeight.w800, fontSize: small ? 10.5 : 12)),
            ]),
          ),
        ),
      );
    }
    return Semantics(
      label: '${l.communityRoadmap}: ${author?.name ?? ''}',
      excludeSemantics: true,
      child: DecoratedBox(
        decoration: BoxDecoration(color: t.colorScheme.surfaceContainerHighest, borderRadius: BorderRadius.circular(999)),
        child: Padding(
          padding: EdgeInsetsDirectional.fromSTEB(2, 2, small ? 8 : 10, 2),
          child: Row(mainAxisSize: MainAxisSize.min, children: [
            Avatar(name: author?.name ?? '', url: author?.avatarUrl, size: h - 4),
            const SizedBox(width: 5),
            Flexible(child: Text(author == null ? l.communityRoadmap : joinMeta([author!.handle != null ? '@${author!.handle}' : author!.name, l.communityRoadmap]), maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: small ? 10.5 : 12, fontWeight: FontWeight.w700, color: t.colorScheme.onSurfaceVariant))),
          ]),
        ),
      ),
    );
  }
}
