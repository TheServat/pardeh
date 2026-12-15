<?php

namespace App\Domain\Content;

use App\Models\Revision;
use App\Social\Points;
use App\Models\User;
use Illuminate\Support\Facades\DB;

/** One vote (1..5 stars) per user per revision, updatable. Serialised per revision by a row lock. */
final class VoteService
{
    public function __construct(
        private readonly DefaultSelector $selector,
        private readonly Counters $counters,
        private readonly Reputation $reputation,
    ) {}

    public function vote(int $revisionId, User $user, int $stars): Revision
    {
        if ($stars < 1 || $stars > 5) {
            throw new InvalidContent('Stars must be between 1 and 5.');
        }

        return DB::transaction(function () use ($revisionId, $user, $stars): Revision {
            $rev = DB::table('revisions')->where('id', $revisionId)->lockForUpdate()->first();
            if ($rev === null || $rev->hidden_at !== null) {
                throw new InvalidContent('Revision not found.');
            }
            if ($rev->user_id === $user->id) {
                throw new InvalidContent('You cannot rate your own revision.');   // anti-farming
            }
            $old = DB::table('votes')->where('revision_id', $revisionId)->where('user_id', $user->id)->value('stars');
            if ($old === null) {
                DB::table('votes')->insert(['revision_id' => $revisionId, 'user_id' => $user->id, 'stars' => $stars, 'created_at' => now(), 'updated_at' => now()]);
                $count = $rev->stars_count + 1;
                $sum = $rev->stars_sum + $stars;
            } else {
                DB::table('votes')->where('revision_id', $revisionId)->where('user_id', $user->id)->update(['stars' => $stars, 'updated_at' => now()]);
                $count = $rev->stars_count;
                $sum = $rev->stars_sum - (int) $old + $stars;
            }
            DB::table('revisions')->where('id', $revisionId)->update(['stars_count' => $count, 'stars_sum' => $sum, 'score' => Wilson::score($count, $sum)]);
            $track = DB::table('tracks')->where('id', $rev->track_id)->first(['video_id']);
            $this->counters->hit((int) $track->video_id, Counters::VOTE);
            if ($rev->user_id !== null && $stars >= 4) {
                $this->reputation->award((int) $rev->user_id, Reputation::STAR, $revisionId, (int) config('hub.reputation.star'), $user->id);
            }
            Points::onVote($revisionId, $user->id, $stars);
            $this->selector->recompute((int) $rev->track_id);

            return Revision::query()->findOrFail($revisionId);
        });
    }

    /** Removes a user's vote (account deletion) and recomputes the revision's score and the track default. */
    public function retract(int $revisionId, int $userId): void
    {
        DB::transaction(function () use ($revisionId, $userId): void {
            $rev = DB::table('revisions')->where('id', $revisionId)->lockForUpdate()->first();
            $stars = DB::table('votes')->where('revision_id', $revisionId)->where('user_id', $userId)->value('stars');
            if ($rev === null || $stars === null) {
                return;
            }
            DB::table('votes')->where('revision_id', $revisionId)->where('user_id', $userId)->delete();
            Points::onVote($revisionId, $userId, 0);
            $count = max(0, $rev->stars_count - 1);
            $sum = max(0, $rev->stars_sum - (int) $stars);
            DB::table('revisions')->where('id', $revisionId)->update(['stars_count' => $count, 'stars_sum' => $sum, 'score' => Wilson::score($count, $sum)]);
            $this->selector->recompute((int) $rev->track_id);
        });
    }
}
