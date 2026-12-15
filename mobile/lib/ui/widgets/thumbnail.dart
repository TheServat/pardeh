import 'package:material_ui/material_ui.dart';

/// Video thumbnail with a quiet placeholder (offline, or before it loads). Used by the list card and as the player
/// backdrop so a [Hero] can carry it from one to the other.
class Thumbnail extends StatelessWidget {
  const Thumbnail({super.key, required this.url});

  final String? url;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return ColoredBox(
      color: t.colorScheme.surfaceContainerHighest,
      child: SizedBox.expand(
        child: url == null
            ? Icon(Icons.play_circle_outline, size: 48, color: t.colorScheme.onSurfaceVariant)
            : Image.network(url!, fit: BoxFit.cover, errorBuilder: (_, _, _) => Icon(Icons.play_circle_outline, size: 48, color: t.colorScheme.onSurfaceVariant)),
      ),
    );
  }
}

String thumbTag(String ref) => 'thumb-$ref';
