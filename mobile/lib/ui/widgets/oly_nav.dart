import 'package:material_ui/material_ui.dart';

import '../layout/adaptive.dart';
import '../theme/app_theme.dart';
import 'motion.dart';

class NavItem {
  const NavItem(this.icon, this.selectedIcon, this.label);

  final IconData icon;
  final IconData selectedIcon;
  final String label;
}

/// One destination: an indicator pill that springs open behind the icon, the icon that pops, and the label.
class _NavCell extends StatelessWidget {
  const _NavCell({required this.item, required this.selected, required this.onTap, this.wide = false});

  final NavItem item;
  final bool selected;
  final VoidCallback onTap;
  final bool wide;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final color = selected ? t.colorScheme.primary : t.colorScheme.onSurfaceVariant;
    return Semantics(
      button: true,
      selected: selected,
      label: item.label,
      excludeSemantics: true,
      child: FocusRing(
        radius: 20,
        child: InkWell(
          borderRadius: BorderRadius.circular(20),
          onTap: onTap,
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 56, minWidth: 64),
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 4),
              child: Column(mainAxisSize: MainAxisSize.min, mainAxisAlignment: MainAxisAlignment.center, children: [
                AnimatedContainer(
                  duration: motion(context, const Duration(milliseconds: 380)),
                  curve: OlyCurves.spring,
                  width: selected ? (wide ? 64 : 60) : 36,
                  height: 32,
                  alignment: Alignment.center,
                  decoration: BoxDecoration(color: selected ? t.colorScheme.primary.withValues(alpha: 0.2) : Colors.transparent, borderRadius: BorderRadius.circular(16)),
                  child: AnimatedScale(
                    scale: selected ? 1.12 : 1,
                    duration: motion(context, const Duration(milliseconds: 380)),
                    curve: OlyCurves.spring,
                    child: Icon(selected ? item.selectedIcon : item.icon, size: 24, color: color),
                  ),
                ),
                const SizedBox(height: 4),
                AnimatedDefaultTextStyle(
                  duration: motion(context, const Duration(milliseconds: 200)),
                  style: TextStyle(fontFamily: appFontFamily, fontSize: 12, fontWeight: selected ? FontWeight.w700 : FontWeight.w500, color: color),
                  child: Text(item.label, maxLines: 1, overflow: TextOverflow.ellipsis),
                ),
              ]),
            ),
          ),
        ),
      ),
    );
  }
}

/// Bottom navigation for phones.
class OlyNavBar extends StatelessWidget {
  const OlyNavBar({super.key, required this.items, required this.selected, required this.onSelected});

  final List<NavItem> items;
  final int selected;
  final ValueChanged<int> onSelected;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return DecoratedBox(
      decoration: BoxDecoration(color: t.colorScheme.surface, border: Border(top: BorderSide(color: t.colorScheme.outline.withValues(alpha: 0.6)))),
      child: SafeArea(
        top: false,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
          child: FocusTraversalGroup(
            child: Row(children: [
              for (var i = 0; i < items.length; i++) Expanded(child: _NavCell(item: items[i], selected: i == selected, onTap: () => onSelected(i))),
            ]),
          ),
        ),
      ),
    );
  }
}

/// Navigation rail for tablets, landscape phones and TV: brand mark on top, destinations below.
class OlyRail extends StatelessWidget {
  const OlyRail({super.key, required this.items, required this.selected, required this.onSelected});

  final List<NavItem> items;
  final int selected;
  final ValueChanged<int> onSelected;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return DecoratedBox(
      decoration: BoxDecoration(color: t.colorScheme.surface, border: BorderDirectional(end: BorderSide(color: t.colorScheme.outline.withValues(alpha: 0.6)))),
      child: SizedBox(
        width: 88,
        child: FocusTraversalGroup(
            child: Column(children: [
              const SizedBox(height: 16),
              ExcludeSemantics(child: ClipRRect(borderRadius: BorderRadius.circular(12), child: Image.asset('assets/brand/icon.webp', width: 40, height: 40))),
              const SizedBox(height: 20),
              for (var i = 0; i < items.length; i++) Padding(padding: const EdgeInsets.symmetric(vertical: 2, horizontal: 6), child: _NavCell(item: items[i], selected: i == selected, onTap: () => onSelected(i), wide: true)),
            ]),
          ),
      ),
    );
  }
}
