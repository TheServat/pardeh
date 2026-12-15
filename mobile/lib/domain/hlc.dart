/// Hybrid logical clock stamps in the Hub's wire format: 15-digit wall milliseconds, a dot, a 5-digit counter.
/// Plain string comparison orders them.
class Hlc {
  const Hlc._();

  static final RegExp pattern = RegExp(r'^\d{15}\.\d{5}$');

  static bool isValid(String s) => pattern.hasMatch(s);

  static String format(int wallMs, [int counter = 0]) => '${wallMs.toString().padLeft(15, '0')}.${counter.toString().padLeft(5, '0')}';

  static int wallMs(String hlc) => int.parse(hlc.substring(0, 15));

  /// The next stamp after [last] at wall time [nowMs]; always strictly greater than [last].
  static String next(String? last, int nowMs) {
    if (last == null || !isValid(last) || wallMs(last) < nowMs) return format(nowMs);
    return format(wallMs(last), int.parse(last.substring(16)) + 1);
  }

  /// True when (hlc, device) is strictly newer than (otherHlc, otherDevice): the Hub's last-writer-wins rule.
  static bool wins(String hlc, String device, String otherHlc, String otherDevice) {
    final c = hlc.compareTo(otherHlc);
    return c != 0 ? c > 0 : device.compareTo(otherDevice) > 0;
  }
}
