import 'package:material_ui/material_ui.dart';

import '../../domain/social.dart';
import '../l10n/app_localizations.dart';
import '../layout/adaptive.dart';
import 'motion.dart';
import 'oly_widgets.dart';

String reasonLabel(L10n l, ReportReason r) => switch (r) {
      ReportReason.wrong => l.reportWrong,
      ReportReason.irrelevant => l.reportIrrelevant,
      ReportReason.political => l.reportPolitical,
      ReportReason.adult => l.reportAdult,
      ReportReason.spam => l.reportSpam,
      ReportReason.copyright => l.reportCopyright,
      ReportReason.other => l.reportOther,
    };

/// Asks for a reason and an optional note, then calls [onSubmit]. One submit at a time (the button is disabled while
/// it runs), a failure keeps the sheet open with the text kept so it can be sent again.
Future<void> showReportSheet(BuildContext context, {required Future<void> Function(ReportReason, String?) onSubmit}) =>
    showOlySheet<void>(context, (c) => _ReportBody(onSubmit: onSubmit));

class _ReportBody extends StatefulWidget {
  const _ReportBody({required this.onSubmit});

  final Future<void> Function(ReportReason, String?) onSubmit;

  @override
  State<_ReportBody> createState() => _ReportBodyState();
}

class _ReportBodyState extends State<_ReportBody> {
  ReportReason? _reason;
  final TextEditingController _note = TextEditingController();
  bool _sending = false;
  bool _failed = false;

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    final reason = _reason;
    if (reason == null || _sending) return;
    setState(() {
      _sending = true;
      _failed = false;
    });
    try {
      await widget.onSubmit(reason, _note.text.trim().isEmpty ? null : _note.text.trim());
      if (!mounted) return;
      Haptics.medium();
      final messenger = ScaffoldMessenger.of(context);
      final thanks = L10n.of(context).reportThanks;
      Navigator.pop(context);
      messenger.showSnackBar(SnackBar(content: Text(thanks)));
    } on Object {
      if (mounted) {
        setState(() {
          _sending = false;
          _failed = true;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    return Padding(
      padding: EdgeInsets.fromLTRB(20, 0, 20, 20 + MediaQuery.viewInsetsOf(context).bottom),
      child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [Icon(Icons.flag_outlined, color: t.colorScheme.error), const SizedBox(width: 10), Text(l.report, style: t.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800))]),
        const SizedBox(height: 4),
        Text(l.reportBody, style: t.textTheme.bodySmall?.copyWith(color: t.colorScheme.onSurfaceVariant)),
        const SizedBox(height: 12),
        for (final r in ReportReason.values)
          Semantics(
            inMutuallyExclusiveGroup: true,
            checked: _reason == r,
            label: reasonLabel(l, r),
            excludeSemantics: true,
            child: FocusRing(
              radius: 12,
              child: InkWell(
                borderRadius: BorderRadius.circular(12),
                onTap: () {
                  Haptics.select();
                  setState(() => _reason = r);
                },
                child: ConstrainedBox(
                  constraints: const BoxConstraints(minHeight: 48),
                  child: Row(children: [
                    AnimatedContainer(
                      duration: motion(context, const Duration(milliseconds: 220)),
                      curve: OlyCurves.spring,
                      width: 22,
                      height: 22,
                      margin: const EdgeInsets.symmetric(horizontal: 6),
                      decoration: BoxDecoration(shape: BoxShape.circle, border: Border.all(color: _reason == r ? t.colorScheme.primary : t.colorScheme.outline, width: _reason == r ? 7 : 2)),
                    ),
                    const SizedBox(width: 8),
                    Expanded(child: Text(reasonLabel(l, r), style: t.textTheme.bodyMedium)),
                  ]),
                ),
              ),
            ),
          ),
        const SizedBox(height: 8),
        TextField(controller: _note, maxLength: 500, maxLines: 3, minLines: 2, decoration: InputDecoration(hintText: l.reportNote)),
        if (_failed) Padding(padding: const EdgeInsets.only(bottom: 8), child: Text(l.actionFailed, style: TextStyle(color: t.colorScheme.error))),
        FilledButton(onPressed: _reason == null || _sending ? null : _send, child: _sending ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2.5)) : Text(l.reportSend)),
      ]),
    );
  }
}
