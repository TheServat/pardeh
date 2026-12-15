import 'package:material_ui/material_ui.dart';

import 'brand_background.dart';
import 'illustrations.dart';

/// Centered illustration with a message and up to two actions. Used for empty, offline and error states.
class StateView extends StatelessWidget {
  const StateView({super.key, required this.kind, required this.title, this.body, this.actionLabel, this.onAction, this.secondaryLabel, this.onSecondary, this.background = true});

  final StateKind kind;
  final String title;
  final String? body;
  final String? actionLabel;
  final VoidCallback? onAction;
  final String? secondaryLabel;
  final VoidCallback? onSecondary;
  final bool background;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final content = Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(32),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 420),
          child: Semantics(
            container: true,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                StateIllustration(kind: kind),
                const SizedBox(height: 20),
                Text(title, style: t.textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w800), textAlign: TextAlign.center),
                if (body != null) ...[
                  const SizedBox(height: 8),
                  Text(body!, style: t.textTheme.bodyMedium?.copyWith(color: t.colorScheme.onSurfaceVariant, height: 1.7), textAlign: TextAlign.center),
                ],
                if (actionLabel != null) ...[
                  const SizedBox(height: 22),
                  FilledButton(onPressed: onAction, child: Text(actionLabel!)),
                ],
                if (secondaryLabel != null) ...[
                  const SizedBox(height: 8),
                  TextButton.icon(onPressed: onSecondary, icon: const Icon(Icons.menu_book_outlined, size: 18), label: Text(secondaryLabel!)),
                ],
              ],
            ),
          ),
        ),
      ),
    );
    return background ? BrandBackground(child: content) : content;
  }
}
