import 'entities.dart';

/// Index of the cue showing at [positionMs], or -1 when none does. [cues] must be sorted by start time.
/// Binary search finds the last cue that started at or before the position; a few earlier cues are checked too
/// because translated tracks sometimes overlap and a long cue can outlive a later short one.
int findCueIndex(List<Cue> cues, int positionMs, {int overlapWindow = 6}) {
  var lo = 0;
  var hi = cues.length - 1;
  var found = -1;
  while (lo <= hi) {
    final mid = (lo + hi) >> 1;
    if (cues[mid].startMs <= positionMs) {
      found = mid;
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }
  for (var i = found; i >= 0 && i > found - overlapWindow; i--) {
    if (positionMs < cues[i].endMs) return i;
  }
  return -1;
}

/// The cue text showing at [positionMs], or null.
String? cueTextAt(List<Cue> cues, int positionMs) {
  final i = findCueIndex(cues, positionMs);
  return i < 0 ? null : cues[i].text;
}

/// Where a swipe to the previous (`-1`) or next (`1`) line should seek, or null at the ends. "Previous" first restarts
/// the current line when more than 1.2 s of it has played, like a music player.
int? lineSeekTarget(List<Cue> cues, int positionMs, int direction) {
  if (cues.isEmpty) return null;
  if (direction > 0) {
    for (final c in cues) {
      if (c.startMs > positionMs + 200) return c.startMs;
    }
    return null;
  }
  final i = findCueIndex(cues, positionMs);
  if (i >= 0 && positionMs - cues[i].startMs > 1200) return cues[i].startMs;
  final limit = i >= 0 ? cues[i].startMs : positionMs - 200;
  for (var k = cues.length - 1; k >= 0; k--) {
    if (cues[k].startMs < limit) return cues[k].startMs;
  }
  return null;
}

/// The cue showing at [positionMs], or the last one that started before it (for "loop the line I just heard").
Cue? cueAtOrBefore(List<Cue> cues, int positionMs) {
  final i = findCueIndex(cues, positionMs);
  if (i >= 0) return cues[i];
  Cue? last;
  for (final c in cues) {
    if (c.startMs > positionMs) break;
    last = c;
  }
  return last;
}
