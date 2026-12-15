import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../domain/entities.dart';
import '../l10n/app_localizations.dart';
import '../layout/adaptive.dart';
import '../widgets/motion.dart';
import '../widgets/oly_nav.dart';
import '../widgets/illustrations.dart';
import '../widgets/state_views.dart';
import 'community_screen.dart';
import 'learn_screen.dart';
import 'player_screen.dart';
import 'settings_screen.dart';
import 'videos_screen.dart';

/// Adaptive home: a bottom bar on compact widths, a navigation rail on medium, expanded and TV. On expanded widths the
/// video list and the player sit side by side, so picking a video never leaves the screen.
class HomeShell extends ConsumerStatefulWidget {
  const HomeShell({super.key});

  @override
  ConsumerState<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends ConsumerState<HomeShell> {
  int _tab = 0;
  final Set<int> _visited = {0}; // tabs are built when first opened, then kept alive (scroll position, filters)
  VideoSummary? _selected;
  bool _fullBleed = false;
  final GlobalKey _playerKey = GlobalKey();

  void _go(int i) {
    Haptics.select();
    setState(() {
      _tab = i;
      _visited.add(i);
    });
  }

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final tv = ref.watch(isTvProvider);
    return LayoutBuilder(builder: (context, c) {
      final cls = tv ? WindowClass.expanded : windowClassOf(c.maxWidth);
      // A phone held sideways is wide but very short: use the rail there too.
      final useRail = cls != WindowClass.compact || c.maxHeight < 480;
      final split = cls == WindowClass.expanded;
      final items = [
        NavItem(Icons.video_library_outlined, Icons.video_library_rounded, l.myVideos),
        NavItem(Icons.groups_outlined, Icons.groups_rounded, l.community),
        NavItem(Icons.route_outlined, Icons.route_rounded, l.learn),
        NavItem(Icons.settings_outlined, Icons.settings_rounded, l.settings),
      ];
      Widget tab(int i) {
        if (!_visited.contains(i)) return const SizedBox.shrink();
        return switch (i) {
          0 => split
              ? _SplitVideos(
                  selected: _selected,
                  fullBleed: _fullBleed,
                  playerKey: _playerKey,
                  onSelect: (v) => setState(() {
                    _selected = v;
                    _fullBleed = false;
                  }),
                  onFullBleed: (v) => setState(() => _fullBleed = v),
                )
              : const VideosScreen(),
          1 => const CommunityScreen(),
          2 => const LearnScreen(),
          _ => const SettingsScreen(),
        };
      }

      final body = IndexedStack(index: _tab, children: [for (var i = 0; i < items.length; i++) ExcludeFocus(excluding: i != _tab, child: tab(i))]);
      // Fullscreen player on a wide layout hides the navigation entirely.
      if (split && _tab == 0 && _fullBleed && _selected != null) return body;
      return Scaffold(
        bottomNavigationBar: useRail ? null : OlyNavBar(items: items, selected: _tab, onSelected: _go),
        body: SafeArea(
          bottom: false,
          child: Row(children: [
            if (useRail) OlyRail(items: items, selected: _tab, onSelected: _go),
            Expanded(child: body),
          ]),
        ),
      );
    });
  }
}

/// List on the left, the selected video's player on the right.
class _SplitVideos extends StatelessWidget {
  const _SplitVideos({required this.selected, required this.fullBleed, required this.playerKey, required this.onSelect, required this.onFullBleed});

  final VideoSummary? selected;
  final bool fullBleed;
  final GlobalKey playerKey;
  final ValueChanged<VideoSummary> onSelect;
  final ValueChanged<bool> onFullBleed;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final player = selected == null
        ? StateView(kind: StateKind.emptyLibrary, title: l.pickVideo, body: l.pickVideoBody, background: false)
        : PlayerScreen(key: playerKey, video: selected!, embedded: true, fullBleed: fullBleed, onFullBleed: onFullBleed);
    if (fullBleed) return player;
    return Row(children: [
      SizedBox(width: 360, child: FocusTraversalGroup(child: VideosScreen(onSelect: onSelect, selectedRef: selected?.ref))),
      const VerticalDivider(width: 1),
      Expanded(child: FocusTraversalGroup(child: player)),
    ]);
  }
}
