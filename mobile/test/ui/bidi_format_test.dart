import 'package:flutter_localizations/flutter_localizations.dart' show GlobalWidgetsLocalizations;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:oly_mobile/ui/l10n/app_localizations.dart';
import 'package:oly_mobile/ui/widgets/bidi.dart';
import 'package:oly_mobile/ui/widgets/format.dart';
import 'package:oly_mobile/ui/widgets/oly_widgets.dart';

Future<L10n> _l10n(WidgetTester tester, String code) async {
  late L10n l;
  await tester.pumpWidget(MaterialApp(
    locale: Locale(code),
    supportedLocales: L10n.supportedLocales,
    localizationsDelegates: const [L10n.delegate, GlobalWidgetsLocalizations.delegate, GlobalMaterialLocalizations.delegate],
    home: Builder(builder: (context) {
      l = L10n.of(context);
      return const SizedBox();
    }),
  ));
  tester.takeException(); // missing Cupertino delegate warning
  return l;
}

void main() {
  group('contentDirection', () {
    test('follows the first strong character', () {
      expect(contentDirection('?But what is a neural network'), TextDirection.ltr);
      expect(contentDirection('.Variables, lists and functions'), TextDirection.ltr);
      expect(contentDirection('شبکه عصبی چیست؟'), TextDirection.rtl);
    });

    test('is null without strong characters', () {
      expect(contentDirection('123 - 456'), isNull);
      expect(contentDirection(''), isNull);
    });
  });

  group('isolates', () {
    test('isolate wraps a fragment in FSI and PDI', () => expect(isolate('Blender'), '\u2068Blender\u2069'));
    test('isolate leaves empty text empty', () => expect(isolate(''), ''));
    test('joinMeta isolates each fragment and skips empty ones', () {
      expect(joinMeta(['Blender', null, '', '۱۱ دقیقه']), '\u2068Blender\u2069 · \u2068۱۱ دقیقه\u2069');
    });
  });

  testWidgets('ContentText sets the direction from the text, not the app language', (tester) async {
    await tester.pumpWidget(const MaterialApp(
      locale: Locale('fa'),
      home: Directionality(
        textDirection: TextDirection.rtl,
        child: Column(children: [ContentText('?But what is it'), ContentText('این چیست؟'), ContentText('42')]),
      ),
    ));
    final dirs = tester.widgetList<Text>(find.byType(Text)).map((t) => t.textDirection).toList();
    expect(dirs, [TextDirection.ltr, TextDirection.rtl, TextDirection.rtl], reason: 'digits only fall back to the app direction');
  });

  group('localizeDigits', () {
    test('uses Persian digits for fa', () => expect(localizeDigits('2 از 5 - 0:01', 'fa'), '۲ از ۵ - ۰:۰۱'));
    test('leaves other locales alone', () => expect(localizeDigits('2 of 5', 'en'), '2 of 5'));
  });

  testWidgets('numbers, durations and clocks use Persian digits in fa and Latin in en', (tester) async {
    final fa = await _l10n(tester, 'fa');
    expect(formatClock(fa, 80000), '۱:۲۰');
    expect(formatClock(fa, 3725000), '۱:۰۲:۰۵');
    expect(formatDuration(fa, 540), '۹ دقیقه');
    expect(fa.lessonsDone(2, 5), contains('۲'));
    expect(fa.lessonsDone(2, 5), isNot(contains('2')));
    expect(fa.percentValue(19), '۱۹٪');
    expect(compactCount(fa, 1200), '۱.۲k');
    final en = await _l10n(tester, 'en');
    expect(formatClock(en, 80000), '1:20');
    expect(formatDuration(en, 540), '9 min');
    expect(en.percentValue(19), '19%');
  });

  testWidgets('segmented pill keeps a long selected label inside, even with a large system font', (tester) async {
    tester.view.physicalSize = const Size(360, 640);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(MaterialApp(
      locale: const Locale('fa'),
      supportedLocales: L10n.supportedLocales,
      localizationsDelegates: const [L10n.delegate, GlobalWidgetsLocalizations.delegate, GlobalMaterialLocalizations.delegate],
      builder: (context, child) => MediaQuery(data: MediaQuery.of(context).copyWith(textScaler: const TextScaler.linear(2), disableAnimations: true), child: child!),
      home: Scaffold(
        body: Padding(
          padding: const EdgeInsets.all(16),
          child: SegmentedPill<int>(options: const [(0, 'انگلیسی و فارسی'), (1, 'انگلیسی'), (2, 'فارسی'), (3, 'خاموش')], selected: 0, onChanged: (_) {}),
        ),
      ),
    ));
    // Only the harmless missing-Cupertino-delegate warning may be raised, never a layout overflow.
    expect(tester.takeException()?.toString() ?? 'not supported by all', contains('not supported by all'));
    final label = tester.getRect(find.text('انگلیسی و فارسی'));
    final pill = tester.getRect(find.byType(SegmentedPill<int>));
    expect(pill.contains(label.topLeft) && pill.contains(label.bottomRight), isTrue);
  });
}
