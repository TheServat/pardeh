import 'package:material_ui/material_ui.dart';

import '../../domain/cue_lookup.dart';
import '../../domain/entities.dart';
import '../widgets/motion.dart';

/// A tapped word and the line it came from, with the line in the other language when there is one.
class WordTap {
  const WordTap({required this.word, required this.language, required this.line, this.counterpart});

  final String word;

  /// `en` or `fa`: the language of [line].
  final String language;
  final String line;
  final String? counterpart;
}

/// Subtitles drawn over the video, synced to [positionMs]. Cues are found by binary search. English is left to right,
/// Persian right to left in the app font. Each word is a tap target (at least 48 dp tall, with spacing).
/// Warm tint for the Persian line, so the two languages read apart at a glance.
const Color faSubtitleColor = Color(0xFFFFE3C2);

class SubtitleOverlay extends StatelessWidget {
  const SubtitleOverlay({super.key, required this.subtitles, required this.prefs, required this.positionMs, required this.onWordTap, this.onLineSwipe, this.extraScale = 1, this.lift = 0});

  final SubtitleSet subtitles;
  final SubtitlePrefs prefs;
  final int positionMs;
  final ValueChanged<WordTap> onWordTap;

  final double extraScale;

  /// Extra distance from the bottom (dp, capped by the video height) while the controls are showing.
  final double lift;

  final ValueChanged<int>? onLineSwipe;

  @override
  Widget build(BuildContext context) {
    if (prefs.mode == SubtitleMode.off) return const SizedBox.shrink();
    final en = cueTextAt(subtitles.en, positionMs);
    final fa = cueTextAt(subtitles.fa, positionMs);
    final showEn = prefs.mode != SubtitleMode.fa && en != null;
    final showFa = prefs.mode != SubtitleMode.en && fa != null;
    return LayoutBuilder(builder: (context, c) {
      final base = (c.maxHeight * 0.055).clamp(13.0, 30.0) * prefs.textScale * extraScale;
      final bottom = c.maxHeight * prefs.bottomFraction + (lift > 0 ? lift.clamp(0, c.maxHeight * 0.22) : 0);
      final shadowOnly = prefs.style == SubtitleStyle.shadow;
      final box = switch (prefs.style) {
        SubtitleStyle.box => BoxDecoration(color: const Color(0xC7080618), borderRadius: BorderRadius.circular(base * 0.5)),
        SubtitleStyle.soft => BoxDecoration(color: const Color(0x66080618), borderRadius: BorderRadius.circular(base * 0.5)),
        SubtitleStyle.shadow => const BoxDecoration(),
      };
      final block = (!showEn && !showFa)
          ? const SizedBox.shrink()
          : GestureDetector(
              behavior: HitTestBehavior.translucent,
              onHorizontalDragEnd: onLineSwipe == null
                  ? null
                  : (d) {
                      final v = d.primaryVelocity ?? 0;
                      if (v.abs() > 250) onLineSwipe!(v > 0 ? -1 : 1);
                    },
              child: DecoratedBox(
                decoration: box,
                child: Padding(
                  padding: EdgeInsets.symmetric(horizontal: base * 0.6, vertical: base * 0.22),
                  // A very long line never overflows the video: the block is clipped to the free height instead.
                  child: ConstrainedBox(
                    constraints: BoxConstraints(maxHeight: (c.maxHeight - bottom - 4).clamp(20.0, 4000.0)),
                    child: SingleChildScrollView(
                      physics: const NeverScrollableScrollPhysics(),
                      reverse: true,
                      child: Column(mainAxisSize: MainAxisSize.min, children: [
                        if (showEn) _Line(text: en, language: 'en', size: base, counterpart: fa, shadowOnly: shadowOnly, onWordTap: onWordTap),
                        if (showFa) _Line(text: fa, language: 'fa', size: base, counterpart: en, shadowOnly: shadowOnly, onWordTap: onWordTap),
                      ]),
                    ),
                  ),
                ),
              ),
            );
      return Align(
        alignment: Alignment.bottomCenter,
        // Own layer: the video repaints often, the subtitle line only when the cue changes.
        child: RepaintBoundary(
          child: AnimatedPadding(
            duration: motion(context, const Duration(milliseconds: 260)),
            curve: OlyCurves.ease,
            padding: EdgeInsets.only(bottom: bottom, left: 8, right: 8),
            child: AnimatedSwitcher(
              duration: motion(context, const Duration(milliseconds: 140)),
              transitionBuilder: (w, a) => FadeTransition(opacity: a, child: w),
              layoutBuilder: (current, previous) => Stack(alignment: Alignment.bottomCenter, children: [...previous, ?current]),
              child: KeyedSubtree(key: ValueKey('$showEn$showFa$en$fa${prefs.style.name}'), child: block),
            ),
          ),
        ),
      );
    });
  }
}

final RegExp _edgePunctuation = RegExp(r'^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$', unicode: true);

/// The word without surrounding punctuation (keeps inner apostrophes and hyphens).
String cleanWord(String token) => token.replaceAll(_edgePunctuation, '');

class _Line extends StatelessWidget {
  const _Line({required this.text, required this.language, required this.size, required this.counterpart, required this.shadowOnly, required this.onWordTap});

  final String text;
  final String language;
  final double size;
  final String? counterpart;
  final bool shadowOnly;
  final ValueChanged<WordTap> onWordTap;

  @override
  Widget build(BuildContext context) {
    final rtl = language == 'fa';
    final style = TextStyle(color: rtl ? faSubtitleColor : Colors.white, fontSize: rtl ? size * 1.05 : size, height: 1.35, fontWeight: FontWeight.w500, shadows: shadowOnly ? const [Shadow(blurRadius: 4), Shadow(blurRadius: 8), Shadow(offset: Offset(1, 1), blurRadius: 1)] : const [Shadow(blurRadius: 2)]);
    final lines = text.split('\n');
    return Directionality(
      textDirection: rtl ? TextDirection.rtl : TextDirection.ltr,
      child: Column(mainAxisSize: MainAxisSize.min, children: [
        for (final line in lines)
          Wrap(
            alignment: WrapAlignment.center,
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: size * 0.28,
            children: [
              for (final token in line.split(RegExp(r'\s+')).where((t) => t.isNotEmpty))
                _Word(
                  token: token,
                  style: style,
                  onTap: () {
                    final w = cleanWord(token);
                    if (w.isNotEmpty) onWordTap(WordTap(word: w, language: language, line: text.replaceAll('\n', ' '), counterpart: counterpart?.replaceAll('\n', ' ')));
                  },
                ),
            ],
          ),
      ]),
    );
  }
}

class _Word extends StatelessWidget {
  const _Word({required this.token, required this.style, required this.onTap});

  final String token;
  final TextStyle style;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Semantics(
        button: true,
        label: token,
        onTap: onTap,
        excludeSemantics: true,
        // Focusable for remote control and keyboard (select activates), with a visible ring.
        child: FocusableActionDetector(
          actions: {
            ActivateIntent: CallbackAction<ActivateIntent>(onInvoke: (_) {
              onTap();
              return null;
            }),
          },
          child: GestureDetector(
            behavior: HitTestBehavior.opaque,
            onTap: onTap,
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: 44, minWidth: 28),
              child: Builder(builder: (context) {
                final focused = Focus.of(context).hasFocus;
                return DecoratedBox(
                  decoration: BoxDecoration(borderRadius: BorderRadius.circular(6), border: Border.all(color: focused ? Theme.of(context).colorScheme.secondary : Colors.transparent, width: 2)),
                  child: Center(widthFactor: 1, child: Text(token, style: style)),
                );
              }),
            ),
          ),
        ),
      );
}
