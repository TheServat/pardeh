<?php

namespace App\Social;

use App\Domain\Content\RevisionReader;
use App\Domain\Content\SubtitleParser;
use App\Models\Revision;
use App\Models\User;
use Illuminate\Database\Query\Builder;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;

/**
 * The community feed: cards for shared revisions. Four orderings (for you, latest, top this week, following). Every page is
 * built from the Visibility builder, so hidden content, banned authors and hidden profiles never appear, whatever was cached.
 * Counters, the viewer's marks, thumbnails and authors are loaded in one query each per page (no N+1); the cue preview of a card
 * is cached per revision (revisions never change).
 */
final class Feed
{
    public const TABS = ['foryou', 'latest', 'top', 'following'];

    public function __construct(private readonly RevisionReader $reader, private readonly Follows $follows, private readonly Marks $marks) {}

    /**
     * @param  array{q?: string, lang?: string}  $filters
     * @return array{items: list<array<string, mixed>>, has_more: bool}
     */
    public function page(string $tab, ?User $viewer, int $page, array $filters = []): array
    {
        $size = (int) config('social.feed.page');
        $page = max(1, $page);
        $ids = match ($tab) {
            'latest' => $this->ids($this->base($filters)->orderByDesc('r.id'), $page, $size),
            'following' => $viewer === null ? [] : $this->ids($this->base($filters)->whereIn('r.user_id', fn ($s) => $s->select('followee_id')->from('social_follows')->where('follower_id', $viewer->id))->orderByDesc('r.id'), $page, $size),
            'top' => array_slice($this->topIds($filters), ($page - 1) * $size, $size + 1),
            default => array_slice($this->forYouIds($viewer, $filters), ($page - 1) * $size, $size + 1),
        };
        $more = count($ids) > $size;

        return ['items' => $this->cards(array_slice($ids, 0, $size), $viewer), 'has_more' => $more];
    }

    /** @param array{q?: string, lang?: string} $filters */
    public function base(array $filters = []): Builder
    {
        $q = Visibility::revisions();
        if (($filters['q'] ?? '') !== '') {
            $q->where('v.title', 'like', '%'.addcslashes(ltrim($filters['q'], '#'), '%_\\').'%');
        }
        if (($filters['lang'] ?? '') !== '') {
            $q->where('t.language', $filters['lang']);
        }

        return $q;
    }

    /** @return list<int> one extra id is fetched to know whether another page exists */
    private function ids(Builder $q, int $page, int $size): array
    {
        return $q->forPage($page, $size + 1)->pluck('r.id')->map(fn ($v) => (int) $v)->all();
    }

    /** Items with the most activity in the last seven days: likes, saves, comments and ratings, weighted. @param array{q?: string, lang?: string} $filters @return list<int> */
    private function topIds(array $filters): array
    {
        $since = now()->subDays(7);
        $score = [];
        foreach (DB::table('social_marks')->where('subject_type', 'revision')->where('created_at', '>=', $since)->selectRaw('subject_id, kind, count(*) as n')->groupBy('subject_id', 'kind')->get() as $r) {
            $score[(int) $r->subject_id] = ($score[(int) $r->subject_id] ?? 0) + (int) $r->n * ($r->kind === 'save' ? 3 : 2);
        }
        foreach (DB::table('social_comments')->where('subject_type', 'revision')->where('created_at', '>=', $since)->whereNull('hidden_at')->selectRaw('subject_id, count(*) as n')->groupBy('subject_id')->get() as $r) {
            $score[(int) $r->subject_id] = ($score[(int) $r->subject_id] ?? 0) + (int) $r->n * 2;
        }
        foreach (DB::table('votes')->where('updated_at', '>=', $since)->selectRaw('revision_id, count(*) as n')->groupBy('revision_id')->get() as $r) {
            $score[(int) $r->revision_id] = ($score[(int) $r->revision_id] ?? 0) + (int) $r->n;
        }
        if ($score === []) {
            return [];
        }
        arsort($score);
        $visible = array_flip($this->base($filters)->whereIn('r.id', array_slice(array_keys($score), 0, 200))->pluck('r.id')->map(fn ($v) => (int) $v)->all());

        return array_values(array_filter(array_keys($score), fn (int $id) => isset($visible[$id])));
    }

    /** Follows, popularity and freshness, ranked in PHP over a bounded candidate set; the order is cached for a minute. @param array{q?: string, lang?: string} $filters @return list<int> */
    private function forYouIds(?User $viewer, array $filters): array
    {
        return Cache::remember('social:foryou:'.($viewer === null ? 0 : $viewer->id).':'.sha1(json_encode($filters, JSON_THROW_ON_ERROR)), 60, function () use ($viewer, $filters): array {
            $following = $viewer === null ? [] : array_flip($this->follows->followingIds($viewer));
            $rows = $this->base($filters)->orderByDesc('r.id')->limit((int) config('social.feed.candidates'))->get(['r.id', 'r.user_id', 'r.created_at', 'r.stars_count']);
            if ($following !== []) {
                $rows = $rows->merge($this->base($filters)->whereIn('r.user_id', array_keys($following))->orderByDesc('r.id')->limit(50)->get(['r.id', 'r.user_id', 'r.created_at', 'r.stars_count']))->unique('id');
            }
            $c = Counters::many('revision', $rows->pluck('id')->map(fn ($v) => (int) $v)->all());
            $half = max(1, (int) config('social.feed.half_life_days'));
            $scored = $rows->map(function ($r) use ($following, $c, $half): array {
                $age = max(0, now()->diffInHours($r->created_at, true) / 24);
                $pop = $c[(int) $r->id]['likes'] * 2 + $c[(int) $r->id]['saves'] * 3 + $c[(int) $r->id]['comments'] * 2 + (int) $r->stars_count;

                return ['id' => (int) $r->id, 'score' => (isset($following[$r->user_id]) ? 3.0 : 0.0) + log(1 + $pop) + 3 * exp(-$age / $half)];
            })->sortByDesc('score')->pluck('id')->values()->all();

            return $scored;
        });
    }

    /**
     * Cards for revision ids, in the given order. Items that stopped being visible since the ids were chosen are dropped.
     *
     * @param  list<int>  $ids
     * @return list<array<string, mixed>>
     */
    public function cards(array $ids, ?User $viewer): array
    {
        if ($ids === []) {
            return [];
        }
        $rows = Visibility::revisions()->whereIn('r.id', $ids)->get(['r.id', 'r.user_id', 'r.created_at', 'r.stars_count', 'r.stars_sum', 'r.size', 'r.parent_id', 'r.content_hash', 't.language', 't.kind', 't.default_revision_id', 'v.id as video_id', 'v.title', 'v.channel', 'u.username', 'u.avatar_version', Name::select('u', 'author')])->keyBy('id');
        $counters = Counters::many('revision', $ids);
        $mine = $this->marks->mine($viewer, 'revision', $ids);
        $following = $this->follows->among($viewer, $rows->pluck('user_id')->filter()->map(fn ($v) => (int) $v)->unique()->values()->all());   // one query for the page
        $thumbs = $this->thumbnails($rows->pluck('video_id')->unique()->values()->all());
        $out = [];
        foreach ($ids as $id) {
            $r = $rows[$id] ?? null;
            if ($r === null) {
                continue;
            }
            $out[] = ['id' => (int) $r->id, 'type' => 'revision', 'video_id' => (int) $r->video_id, 'title' => $r->title, 'channel' => $r->channel, 'language' => $r->language, 'kind' => (int) $r->kind,
                'author' => $r->user_id === null ? null : ['id' => (int) $r->user_id, 'name' => (string) $r->author, 'username' => $r->username, 'avatar_version' => (int) $r->avatar_version, 'avatar' => Avatar::url((int) $r->user_id, (int) $r->avatar_version), 'is_following' => isset($following[(int) $r->user_id])],
                'created_at' => $r->created_at, 'thumb' => $thumbs[(int) $r->video_id] ?? null, 'preview' => $this->preview((int) $r->id, (int) $r->kind), 'counts' => $counters[(int) $r->id],
                'stars' => (int) $r->stars_count > 0 ? round($r->stars_sum / $r->stars_count, 1) : null, 'stars_count' => (int) $r->stars_count, 'is_default' => (int) $r->default_revision_id === (int) $r->id,
                'liked' => isset($mine['like:'.$id]), 'saved' => isset($mine['save:'.$id]), 'url' => '/community/revision/'.$r->id];
        }

        return $out;
    }

    /** @param list<int> $videoIds @return array<int, string> video id => YouTube thumbnail URL */
    public function thumbnails(array $videoIds): array
    {
        $out = [];
        foreach (DB::table('video_identifiers')->whereIn('video_id', $videoIds)->where('type', 1)->where('value', 'like', 'yt:%')->get(['video_id', 'value']) as $i) {
            $yt = substr((string) $i->value, 3);
            if (preg_match('/^[A-Za-z0-9_-]{6,20}$/', $yt) === 1) {
                $out[(int) $i->video_id] = 'https://i.ytimg.com/vi/'.$yt.'/mqdefault.jpg';
            }
        }

        return $out;
    }

    /** The first lines of a subtitle (or the start of a summary), cached because a revision never changes. @return list<string> */
    public function preview(int $revisionId, int $kind, int $lines = 2): array
    {
        return Cache::remember('social:preview:'.$revisionId, 86400, function () use ($revisionId, $kind, $lines): array {
            $rev = Revision::query()->find($revisionId);
            if ($rev === null) {
                return [];
            }
            try {
                if ($kind === 1) {
                    return array_values(array_map(fn (array $c) => mb_substr(SubtitleParser::plain($c[2]), 0, 140), array_slice($this->reader->cues($rev), 0, $lines)));
                }

                return [mb_substr(trim(strip_tags($this->reader->fullText($rev))), 0, 200)];
            } catch (\Throwable) {
                return [];
            }
        });
    }

    /** Hashtags used in recent public text (comments, playlists, video titles), most used first. @return list<array{tag: string, n: int}> */
    public function trendingTags(int $limit = 8): array
    {
        return Cache::remember('social:tags', 600, function () use ($limit): array {
            $since = now()->subDays(14);
            $texts = DB::table('social_comments')->where('created_at', '>=', $since)->whereNull('hidden_at')->whereNull('deleted_at')->orderByDesc('id')->limit(400)->pluck('body')
                ->merge(DB::table('playlists')->whereNull('hidden_at')->where('created_at', '>=', $since)->orderByDesc('id')->limit(200)->get(['title', 'description'])->map(fn ($p) => $p->title.' '.$p->description))
                ->merge(DB::table('videos')->whereNull('hidden_at')->where('created_at', '>=', $since)->orderByDesc('id')->limit(300)->pluck('title'));
            $count = [];
            foreach ($texts as $t) {
                if (preg_match_all('/#([\p{L}\p{N}_]{2,30})/u', (string) $t, $m) > 0) {
                    foreach (array_unique(array_map('mb_strtolower', $m[1])) as $tag) {
                        $count[$tag] = ($count[$tag] ?? 0) + 1;
                    }
                }
            }
            arsort($count);

            return array_map(fn ($tag, $n) => ['tag' => (string) $tag, 'n' => $n], array_keys(array_slice($count, 0, $limit, true)), array_slice($count, 0, $limit, true));
        });
    }
}
