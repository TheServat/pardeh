import 'package:intl/intl.dart' as intl;
import 'package:material_ui/material_ui.dart';

/// First strong isolate and pop-directional-isolate: they keep a content fragment's direction from leaking into the
/// text around it (and the text around it from reordering the fragment's punctuation).
const String _fsi = '\u2068';
const String _pdi = '\u2069';

/// [text] wrapped in a Unicode isolate, so it keeps its own direction inside a longer mixed string.
String isolate(String text) => text.isEmpty ? text : '$_fsi$text$_pdi';

/// Joins the fragments of a meta line ("Blender · 11 min") with a middle dot. Every fragment is isolated, so an English
/// channel name beside a Persian duration reads in logical order and neither fragment reorders the other.
String joinMeta(Iterable<String?> parts) => [
  for (final p in parts)
    if (p != null && p.isNotEmpty) isolate(p),
].join(' · ');

/// Direction of user or content text from its first strong characters, or null when the text has none (digits, symbols)
/// and the surrounding direction should apply.
TextDirection? contentDirection(String text) =>
    !(intl.Bidi.hasAnyLtr(text) || intl.Bidi.hasAnyRtl(text))
    ? null
    : switch (intl.Bidi.estimateDirectionOfText(text)) {
        intl.TextDirection.RTL => TextDirection.rtl,
        intl.TextDirection.LTR => TextDirection.ltr,
        _ => null,
      };

/// Text that comes from users or content (titles, descriptions, captions, cue lines, names). Its direction follows the
/// text itself, not the app language, so "?But what is a neural network" keeps its question mark at the end. Alignment
/// stays on the app's start edge so cards keep a consistent edge.
class ContentText extends StatelessWidget {
  const ContentText(
    this.text, {
    super.key,
    this.style,
    this.maxLines,
    this.overflow,
    this.textAlign,
    this.softWrap,
  });

  final String text;
  final TextStyle? style;
  final int? maxLines;
  final TextOverflow? overflow;
  final TextAlign? textAlign;
  final bool? softWrap;

  @override
  Widget build(BuildContext context) {
    final ambient = Directionality.of(context);
    return Text(
      text,
      style: style,
      maxLines: maxLines,
      overflow: overflow,
      softWrap: softWrap,
      textDirection: contentDirection(text) ?? ambient,
      textAlign:
          textAlign ??
          (ambient == TextDirection.rtl ? TextAlign.right : TextAlign.left),
    );
  }
}
