import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';

import '../../domain/cue_lookup.dart';
import '../../domain/entities.dart';
import '../l10n/app_localizations.dart';
import '../widgets/bidi.dart';
import '../widgets/format.dart';
import '../layout/adaptive.dart';
import '../theme/app_theme.dart';
import '../widgets/motion.dart';
import 'package:flutter/rendering.dart' show ScrollDirection;
import '../widgets/oly_widgets.dart';
import 'player_port.dart';

/// One transcript row: the line in the primary language and the other language at the same time.
class TranscriptLine {
  const TranscriptLine(this.startMs, this.endMs, this.primary, this.secondary, this.primaryIsFa);

  final int startMs;
  final int endMs;
  final String primary;
  final String? secondary;
  final bool primaryIsFa;
}

/// Lines of the transcript: English cues when there are any (Persian otherwise), each with the cue of the other
/// language shown at the middle of the line.
List<TranscriptLine> buildTranscript(SubtitleSet s) {
  final primaryFa = s.en.isEmpty;
  final main = primaryFa ? s.fa : s.en;
  final other = primaryFa ? s.en : s.fa;
  return [
    for (final c in main) TranscriptLine(c.startMs, c.endMs, c.text, cueTextAt(other, (c.startMs + c.endMs) ~/ 2), primaryFa),
  ];
}

Future<void> showTranscript(BuildContext context, {required SubtitleSet subtitles, required ValueListenable<PlayerSnapshot> snapshot, required ValueChanged<int> onSeek}) =>
    showOlySheet<void>(context, (_) => FractionallySizedBox(heightFactor: 0.75, child: TranscriptView(lines: buildTranscript(subtitles), snapshot: snapshot, onSeek: onSeek)), scroll: false);

class TranscriptView extends StatefulWidget {
  const TranscriptView({super.key, required this.lines, required this.snapshot, required this.onSeek});

  final List<TranscriptLine> lines;
  final ValueListenable<PlayerSnapshot> snapshot;
  final ValueChanged<int> onSeek;

  static const double rowExtent = 84;

  @override
  State<TranscriptView> createState() => _TranscriptViewState();
}

class _TranscriptViewState extends State<TranscriptView> {
  final ScrollController _scroll = ScrollController();
  int _active = -1;
  bool _follow = true; // false while the user scrolls by hand, until "now" is tapped
  late final List<Cue> _cues = [for (final l in widget.lines) Cue(l.startMs, l.endMs, '')];

  @override
  void initState() {
    super.initState();
    widget.snapshot.addListener(_onTick);
    WidgetsBinding.instance.addPostFrameCallback((_) => _onTick(jump: true));
  }

  @override
  void dispose() {
    widget.snapshot.removeListener(_onTick);
    _scroll.dispose();
    super.dispose();
  }

  int _indexAt(int ms) {
    final cues = _cues;
    final i = findCueIndex(cues, ms);
    if (i >= 0) return i;
    // Between lines: keep the last line that started selected.
    var last = -1;
    for (var k = 0; k < cues.length && cues[k].startMs <= ms; k++) {
      last = k;
    }
    return last;
  }

  void _onTick({bool jump = false}) {
    if (!mounted) return;
    final i = _indexAt(widget.snapshot.value.positionMs);
    if (i == _active) return;
    setState(() => _active = i);
    if (i < 0 || !_scroll.hasClients || !_follow) return;
    final viewport = _scroll.position.viewportDimension;
    final target = (i * TranscriptView.rowExtent - viewport / 2 + TranscriptView.rowExtent / 2).clamp(0.0, _scroll.position.maxScrollExtent);
    final d = motion(context, const Duration(milliseconds: 350));
    if (jump || d == Duration.zero) {
      _scroll.jumpTo(target);
    } else {
      _scroll.animateTo(target, duration: d, curve: Curves.easeOutCubic);
    }
  }

  void _jumpToNow() {
    Haptics.select();
    setState(() => _follow = true);
    final keep = _active;
    _active = -2; // force the next tick to scroll
    _onTick();
    if (_active == -2) _active = keep;
  }

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    if (widget.lines.isEmpty) return Center(child: Text(l.transcriptEmpty, style: t.textTheme.bodyMedium));
    return Column(children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
        child: Row(children: [
          Icon(Icons.subject_rounded, size: 20, color: t.colorScheme.primary),
          const SizedBox(width: 8),
          Expanded(child: Text(l.transcript, style: t.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700))),
          AnimatedSwitcher(
            duration: motion(context, const Duration(milliseconds: 200)),
            child: _follow ? const SizedBox.shrink() : TextButton.icon(onPressed: _jumpToNow, icon: const Icon(Icons.my_location_rounded, size: 18), label: Text(l.transcriptNow)),
          ),
        ]),
      ),
      Expanded(
        child: NotificationListener<ScrollNotification>(
          onNotification: (n) {
            if (n is UserScrollNotification && n.direction != ScrollDirection.idle && _follow) setState(() => _follow = false);
            return false;
          },
          child: ListView.builder(
            controller: _scroll,
            itemExtent: TranscriptView.rowExtent,
            itemCount: widget.lines.length,
            itemBuilder: (context, i) => _Row(line: widget.lines[i], active: i == _active, onTap: () {
              Haptics.select();
              setState(() => _follow = true);
              widget.onSeek(widget.lines[i].startMs);
            }),
          ),
        ),
      ),
    ]);
  }
}

class _Row extends StatelessWidget {
  const _Row({required this.line, required this.active, required this.onTap});

  final TranscriptLine line;
  final bool active;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return Semantics(
      button: true,
      selected: active,
      label: '${formatClock(L10n.of(context), line.startMs)} ${line.primary}',
      excludeSemantics: true,
      child: FocusRing(
        radius: 14,
        child: InkWell(
          borderRadius: BorderRadius.circular(14),
          onTap: onTap,
          child: AnimatedContainer(
            duration: motion(context, const Duration(milliseconds: 220)),
            curve: OlyCurves.ease,
            margin: const EdgeInsets.symmetric(horizontal: 12, vertical: 3),
            padding: const EdgeInsetsDirectional.fromSTEB(0, 6, 12, 6),
            decoration: BoxDecoration(color: active ? t.colorScheme.primary.withValues(alpha: 0.16) : null, borderRadius: BorderRadius.circular(14)),
            child: Row(children: [
              AnimatedContainer(duration: motion(context, const Duration(milliseconds: 220)), width: 4, margin: const EdgeInsetsDirectional.only(end: 8), decoration: BoxDecoration(color: active ? t.colorScheme.secondary : Colors.transparent, borderRadius: BorderRadius.circular(4))),
              SizedBox(width: 44, child: Text(formatClock(L10n.of(context), line.startMs), textDirection: TextDirection.ltr, style: t.textTheme.labelSmall?.copyWith(color: active ? t.colorScheme.secondary : t.colorScheme.onSurfaceVariant, fontWeight: FontWeight.w700))),
              Expanded(
                child: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.start, children: [
                  SizedBox(width: double.infinity, child: ContentText(line.primary, maxLines: 2, overflow: TextOverflow.ellipsis, style: t.textTheme.bodyMedium?.copyWith(fontWeight: active ? FontWeight.w700 : FontWeight.w400))),
                  if (line.secondary != null)
                    SizedBox(width: double.infinity, child: ContentText(line.secondary!, maxLines: 1, overflow: TextOverflow.ellipsis, style: t.textTheme.bodySmall?.copyWith(color: active ? faSubtitleTone(context) : t.colorScheme.onSurfaceVariant))),
                ]),
              ),
            ]),
          ),
        ),
      ),
    );
  }
}

/// The Persian line tone used on the video, readable on the transcript surface in both themes.
Color faSubtitleTone(BuildContext context) => Theme.of(context).brightness == Brightness.dark ? OlyColors.cta : const Color(0xFFA34A04);
