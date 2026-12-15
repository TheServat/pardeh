import 'package:flutter_test/flutter_test.dart';
import 'package:oly_mobile/domain/hlc.dart';
import 'package:oly_mobile/domain/position_book.dart';

PositionRecord rec(String hlc, String device, {double pos = 10, String ref = 'yt:aaaaaaaaaaa'}) =>
    PositionRecord(videoRef: ref, positionS: pos, watched: false, hlc: hlc, deviceId: device, recordId: 'rid-$ref');

void main() {
  test('Hlc.next is strictly increasing even when the wall clock stalls or goes back', () {
    final a = Hlc.next(null, 1000);
    final b = Hlc.next(a, 1000);
    final c = Hlc.next(b, 500);
    expect(b.compareTo(a) > 0, isTrue);
    expect(c.compareTo(b) > 0, isTrue);
    expect(Hlc.isValid(c), isTrue);
    expect(Hlc.next(c, 5000), Hlc.format(5000));
  });

  test('last writer wins by hlc, device id breaks ties', () {
    final book = PositionBook();
    book.applyRemote(rec(Hlc.format(2000), 'desktop', pos: 50), nowMs: 3000);
    expect(book.applyRemote(rec(Hlc.format(1000), 'phone', pos: 5), nowMs: 3000), isFalse);
    expect(book.records['yt:aaaaaaaaaaa']!.positionS, 50);
    expect(book.applyRemote(rec(Hlc.format(2000), 'zzz', pos: 70), nowMs: 3000), isTrue);
    expect(book.records['yt:aaaaaaaaaaa']!.positionS, 70);
  });

  test('a local edit after seeing a remote stamp is newer than it', () {
    final book = PositionBook();
    book.applyRemote(rec(Hlc.format(9000), 'desktop'), nowMs: 1000); // the phone clock is behind
    final mine = book.recordLocal(videoRef: 'yt:aaaaaaaaaaa', positionS: 99, watched: false, durationS: 600, deviceId: 'phone', nowMs: 1000, newRecordId: (r) => 'x');
    expect(mine.hlc.compareTo(Hlc.format(9000)) > 0, isTrue);
    expect(book.records['yt:aaaaaaaaaaa']!.dirty, isTrue);
    expect(book.records['yt:aaaaaaaaaaa']!.recordId, 'rid-yt:aaaaaaaaaaa', reason: 'keeps the id the other device uses');
  });

  test('a remote stamp far in the future does not poison the local clock', () {
    final book = PositionBook();
    book.applyRemote(rec(Hlc.format(1000 + 3 * 86400000), 'bad', ref: 'yt:bbbbbbbbbbb'), nowMs: 1000);
    expect(book.lastHlc, isNull);
  });

  test('markPushed clears dirty only when the record was not edited again meanwhile', () {
    final book = PositionBook();
    final first = book.recordLocal(videoRef: 'yt:aaaaaaaaaaa', positionS: 1, watched: false, durationS: null, deviceId: 'p', nowMs: 1000, newRecordId: (r) => 'rid');
    final second = book.recordLocal(videoRef: 'yt:aaaaaaaaaaa', positionS: 2, watched: false, durationS: null, deviceId: 'p', nowMs: 1001, newRecordId: (r) => 'rid');
    book.markPushed('rid', first.hlc);
    expect(book.records['yt:aaaaaaaaaaa']!.dirty, isTrue);
    book.markPushed('rid', second.hlc);
    expect(book.records['yt:aaaaaaaaaaa']!.dirty, isFalse);
  });

  test('encode and decode round trip, and garbage decodes to an empty book', () {
    final book = PositionBook(cursor: 7, lastHlc: Hlc.format(5));
    book.recordLocal(videoRef: 'yt:aaaaaaaaaaa', positionS: 3, watched: true, durationS: 60, deviceId: 'p', nowMs: 9, newRecordId: (r) => 'rid');
    final back = PositionBook.decode(book.encode());
    expect(back.cursor, 7);
    expect(back.records['yt:aaaaaaaaaaa']!.watched, isTrue);
    expect(PositionBook.decode('not json').records, isEmpty);
    expect(PositionBook.decode(null).cursor, 0);
  });
}
