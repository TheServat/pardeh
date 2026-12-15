<?php

namespace App\Domain\Roadmaps;

use App\Domain\Content\CueFormat;
use App\Domain\Content\RevisionReader;
use App\Models\Revision;
use App\Models\Track;
use App\Models\VideoIdentifier;
use Illuminate\Database\Query\Builder;
use Illuminate\Support\Facades\DB;

/**
 * The Hub subtitle revisions a lesson can use, and the fallback when a chosen revision stops being visible.
 * A revision is visible when it, its video and its author's account are all visible (not hidden, not banned).
 */
final class SubtitleChoices
{
    public const LANGS = ['en', 'fa'];

    public function __construct(private readonly RevisionReader $reader) {}

    /** The Hub video for a YouTube id, hidden videos excluded. */
    public function videoId(string $youtubeId): ?int
    {
        $id = DB::table('video_identifiers as i')->join('videos as v', 'v.id', '=', 'i.video_id')
            ->where('i.type', VideoIdentifier::URL)->where('i.value', 'yt:'.$youtubeId)->whereNull('v.hidden_at')->value('i.video_id');

        return $id === null ? null : (int) $id;
    }

    /** @return Builder revisions of subtitle tracks that may be shown publicly */
    private function visible(): Builder
    {
        return DB::table('revisions as r')->join('tracks as t', 't.id', '=', 'r.track_id')->join('videos as v', 'v.id', '=', 't.video_id')
            ->leftJoin('users as u', 'u.id', '=', 'r.user_id')
            ->where('t.kind', Track::SUBTITLE)->whereNull('r.hidden_at')->whereNull('v.hidden_at')->whereNull('u.banned_at');
    }

    /**
     * Visible revisions per language for the editor's picker, best first.
     *
     * @return array<string, list<array<string, mixed>>>
     */
    public function forVideo(int $videoId): array
    {
        $rows = $this->visible()->where('t.video_id', $videoId)->whereIn('t.language', self::LANGS)
            ->orderByDesc('r.score')->orderByDesc('r.id')->limit(60)
            ->get(['r.id', 'r.track_id', 'r.stars_count', 'r.score', 'r.size', 'r.created_at', 't.language', 't.default_revision_id', 'u.name as author'])
            ->map(fn ($r) => ['id' => (int) $r->id, 'track_id' => (int) $r->track_id, 'author' => $r->author, 'stars' => (int) $r->stars_count, 'score' => round((float) $r->score, 3), 'size' => (int) $r->size,
                'is_default' => (int) $r->default_revision_id === (int) $r->id, 'created_at' => (string) $r->created_at, 'language' => $r->language]);
        $out = array_fill_keys(self::LANGS, []);
        foreach ($rows as $row) {
            $out[$row['language']][] = $row;
        }

        return $out;
    }

    /** True when the revision is a visible subtitle revision of this video in this language (validates the editor's pick). */
    public function belongs(int $revisionId, int $videoId, string $lang): bool
    {
        return $this->visible()->where('r.id', $revisionId)->where('t.video_id', $videoId)->where('t.language', $lang)->exists();
    }

    /** First cues of a revision as plain rows for the picker preview. @return list<array{start: string, text: string}> */
    public function preview(int $revisionId, int $videoId, int $count = 8): array
    {
        if (! $this->visible()->where('r.id', $revisionId)->where('t.video_id', $videoId)->exists()) {
            return [];
        }
        $revision = Revision::query()->find($revisionId);
        $cues = $revision === null ? [] : $this->reader->cues($revision);

        return array_map(fn ($c) => ['start' => CueFormat::time($c[0]), 'text' => mb_substr((string) $c[2], 0, 200)], array_slice($cues, 0, $count));
    }

    /**
     * What a lesson serves for a language.
     *
     * @return array{revision_id: int, track_id: int, fallback: bool}|null null when nothing visible exists (or none was chosen)
     */
    public function resolve(?int $videoId, ?int $chosenId, string $lang): ?array
    {
        if ($videoId === null || $chosenId === null) {
            return null;
        }
        $chosen = $this->visible()->where('r.id', $chosenId)->where('t.video_id', $videoId)->where('t.language', $lang)->first(['r.id', 'r.track_id']);
        if ($chosen !== null) {
            return ['revision_id' => (int) $chosen->id, 'track_id' => (int) $chosen->track_id, 'fallback' => false];
        }
        // The chosen revision was hidden or removed: serve the best visible one of the same video and language.
        $best = $this->visible()->where('t.video_id', $videoId)->where('t.language', $lang)
            ->orderByRaw('case when r.id = t.default_revision_id then 0 else 1 end')->orderByDesc('r.score')->orderByDesc('r.id')->first(['r.id', 'r.track_id']);

        return $best === null ? null : ['revision_id' => (int) $best->id, 'track_id' => (int) $best->track_id, 'fallback' => true];
    }
}
