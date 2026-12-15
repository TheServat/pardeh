<?php

namespace App\Domain\Moderation;

use Illuminate\Support\Facades\DB;

/** One list for everything needing a human: automatic flags and user reports merged per item, most severe first. */
final class ReviewQueue
{
    private const REPORT_CATEGORY = ['adult' => 'adult', 'political' => 'political', 'irrelevant' => 'irrelevant', 'spam' => 'irrelevant', 'offensive' => 'abuse'];

    private const LIMIT = 300;

    /**
     * @return list<array{key: string, type: string, id: int, label: string, hidden: bool, uploader_id: ?int, severity: float, categories: list<string>, flags: list<array<string, mixed>>, reports: list<array<string, mixed>>}>
     */
    public function items(?string $category = null, ?string $type = null): array
    {
        $items = [];
        $flags = DB::table('moderation_flags')->where('status', 'open')->when($type, fn ($q) => $q->where('subject_type', $type))->orderByDesc('score')->limit(1000)->get();
        foreach ($flags as $f) {
            $i = &$items[$f->subject_type.':'.$f->subject_id];
            $i ??= $this->blank($f->subject_type, (int) $f->subject_id);
            $i['flags'][] = ['id' => (int) $f->id, 'category' => $f->category, 'score' => (float) $f->score, 'source' => $f->source, 'model' => $f->model, 'evidence' => json_decode((string) $f->evidence, true) ?: [], 'version' => (int) $f->version];
            $i['severity'] = max($i['severity'], (float) $f->score);
            $i['categories'][$f->category] = true;
            unset($i);
        }
        foreach (DB::table('reports')->where('status', 'open')->orderBy('id')->limit(1000)->get() as $r) {
            [$t, $id] = match (true) {
                $r->revision_id > 0 => ['revision', $r->revision_id], $r->playlist_id > 0 => ['playlist', $r->playlist_id], $r->profile_id > 0 => ['profile', $r->profile_id], $r->comment_id > 0 => ['comment', $r->comment_id], $r->roadmap_id > 0 => ['roadmap', $r->roadmap_id], default => ['video', $r->video_id],
            };
            if ($type !== null && $t !== $type) {
                continue;
            }
            $i = &$items[$t.':'.$id];
            $i ??= $this->blank($t, (int) $id);
            $i['reports'][] = ['id' => (int) $r->id, 'reason' => $r->reason, 'note' => $r->note, 'repeats' => (int) $r->repeats];
            $count = array_sum(array_map(fn ($x) => 1 + $x['repeats'], $i['reports']));
            $i['severity'] = max($i['severity'], min(0.95, 0.4 + 0.1 * $count));
            $i['categories'][self::REPORT_CATEGORY[$r->reason] ?? 'other'] = true;
            unset($i);
        }
        if ($category !== null) {
            $items = array_filter($items, fn (array $i) => isset($i['categories'][$category]));
        }
        usort($items, fn (array $a, array $b) => [$b['severity'], $a['id']] <=> [$a['severity'], $b['id']]);
        $items = array_slice($items, 0, self::LIMIT);
        $this->describe($items);

        return array_map(fn (array $i) => ['categories' => array_keys($i['categories'])] + $i, $items);
    }

    /** @return array<string, mixed> */
    private function blank(string $type, int $id): array
    {
        return ['key' => $type.':'.$id, 'type' => $type, 'id' => $id, 'label' => $type.' #'.$id, 'hidden' => false, 'uploader_id' => null, 'severity' => 0.0, 'categories' => [], 'flags' => [], 'reports' => []];
    }

    /** Fills labels, hidden state and uploader with one query per content type. @param  array<int, array<string, mixed>>  $items */
    private function describe(array &$items): void
    {
        $ids = [];
        foreach ($items as $i) {
            $ids[$i['type']][] = $i['id'];
        }
        $info = [];
        foreach ($ids['video'] ?? [] as $_) {
            $info['video'] = DB::table('videos')->whereIn('id', $ids['video'])->get(['id', 'title', 'hidden_at', 'created_by'])->keyBy('id');
            break;
        }
        if (isset($ids['revision'])) {
            $info['revision'] = DB::table('revisions')->join('tracks', 'tracks.id', '=', 'revisions.track_id')->join('videos', 'videos.id', '=', 'tracks.video_id')
                ->whereIn('revisions.id', $ids['revision'])->get(['revisions.id', 'videos.title', 'tracks.language', 'revisions.hidden_at', 'revisions.user_id as created_by'])->keyBy('id');
        }
        if (isset($ids['playlist'])) {
            $info['playlist'] = DB::table('playlists')->whereIn('id', $ids['playlist'])->get(['id', 'title', 'hidden_at', 'user_id as created_by'])->keyBy('id');
        }
        if (isset($ids['roadmap'])) {
            $info['roadmap'] = DB::table('roadmaps')->whereIn('id', $ids['roadmap'])->get(['id', 'title_en', 'title_fa', 'hidden_at', 'created_by'])->each(fn ($r) => $r->title = $r->title_en !== '' ? $r->title_en : $r->title_fa)->each(fn ($r) => $r->language = '')->keyBy('id');
        }
        if (isset($ids['comment'])) {
            $info['comment'] = DB::table('social_comments')->whereIn('id', $ids['comment'])->get(['id', 'body', 'hidden_at', 'user_id as created_by'])->each(fn ($c) => $c->title = mb_substr((string) $c->body, 0, 80))->each(fn ($c) => $c->language = '')->keyBy('id');
        }
        if (isset($ids['profile'])) {
            $hidden = DB::table('hidden_profiles')->whereIn('user_id', $ids['profile'])->pluck('hidden_at', 'user_id');
            $info['profile'] = DB::table('users')->whereIn('id', $ids['profile'])->get(['id', 'name'])->each(fn ($u) => $u->title = $u->name)->each(fn ($u) => $u->hidden_at = $hidden[$u->id] ?? null)->each(fn ($u) => $u->created_by = $u->id)->keyBy('id');
        }
        foreach ($items as &$i) {
            $row = $info[$i['type']][$i['id']] ?? null;
            if ($row !== null) {
                $i['label'] = ($i['type'] === 'revision' ? $row->language.' · ' : '').$row->title;
                $i['hidden'] = $row->hidden_at !== null;
                $i['uploader_id'] = $row->created_by === null ? null : (int) $row->created_by;
            }
        }
    }
}
