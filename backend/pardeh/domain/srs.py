"""Spaced repetition, SM-2-lite: four answers, an ease factor and a growing interval (pure logic)."""
from __future__ import annotations

from dataclasses import dataclass

MIN_EASE = 1.3
MAX_EASE = 3.0
RELEARN_SECONDS = 10 * 60
DAY = 86400

AGAIN, HARD, GOOD, EASY = 0, 1, 2, 3


@dataclass(frozen=True)
class CardState:
    ease: float = 2.5
    interval_days: int = 0
    reps: int = 0
    due_at: int = 0


def review(card: CardState, quality: int, now: int) -> CardState:
    """Next state after answering with `quality` (0 again, 1 hard, 2 good, 3 easy)."""
    if quality not in (AGAIN, HARD, GOOD, EASY):
        raise ValueError("quality must be 0..3")
    if quality == AGAIN:  # lapse: relearn soon, become a little harder
        return CardState(max(MIN_EASE, card.ease - 0.2), 0, 0, now + RELEARN_SECONDS)
    if quality == HARD:
        days = max(1, round(max(card.interval_days, 1) * 1.2))
        ease = max(MIN_EASE, card.ease - 0.15)
    else:
        if card.reps == 0:
            days = 1 if quality == GOOD else 3
        elif card.reps == 1:
            days = 3 if quality == GOOD else 5
        else:
            days = round(card.interval_days * card.ease * (1.0 if quality == GOOD else 1.3))
        days = max(days, card.interval_days + 1)
        ease = min(MAX_EASE, card.ease + (0.0 if quality == GOOD else 0.15))
    return CardState(ease, days, card.reps + 1, now + days * DAY)
