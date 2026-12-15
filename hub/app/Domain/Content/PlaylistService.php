<?php

namespace App\Domain\Content;

use App\Domain\Identity\UrlNormalizer;
use App\Jobs\ScanContent;
use App\Models\Playlist;
use App\Models\User;
use Illuminate\Support\Facades\DB;

final class PlaylistService
{
    public const MAX_ITEMS = 200;

    /**
     * @param  list<array{title: string, url?: ?string}>  $items
     */
    public function publish(User $user, string $title, ?string $description, array $items): Playlist
    {
        if ($items === [] || count($items) > self::MAX_ITEMS) {
            throw new InvalidContent('A playlist needs between 1 and '.self::MAX_ITEMS.' items.');
        }

        return DB::transaction(function () use ($user, $title, $description, $items): Playlist {
            $playlist = Playlist::query()->create([
                'user_id' => $user->id, 'title' => mb_substr(SubtitleParser::plain($title), 0, 200),
                'description' => $description === null ? null : mb_substr(SubtitleParser::plain($description), 0, 1000), 'items_count' => count($items),
            ]);
            $rows = [];
            foreach (array_values($items) as $i => $item) {
                $url = $item['url'] ?? null;
                $key = $url !== null ? UrlNormalizer::normalize($url)['key'] ?? null : null;
                $videoId = $key !== null ? DB::table('video_identifiers')->where(['type' => 1, 'value' => $key])->value('video_id') : null;
                $rows[] = ['playlist_id' => $playlist->id, 'position' => $i, 'title' => mb_substr(SubtitleParser::plain($item['title']), 0, 300),
                    'url' => $url !== null && UrlNormalizer::normalize($url) !== null ? mb_substr($url, 0, 600) : null, 'video_id' => $videoId];
            }
            DB::table('playlist_items')->insert($rows);
            ScanContent::for('playlist', $playlist->id);

            return $playlist;
        });
    }

    /** @return list<array<string, mixed>> */
    public function items(Playlist $playlist): array
    {
        return DB::table('playlist_items')->where('playlist_id', $playlist->id)->orderBy('position')->get()
            ->map(fn ($r) => ['position' => (int) $r->position, 'title' => $r->title, 'url' => $r->url, 'video_id' => $r->video_id === null ? null : (int) $r->video_id])->all();
    }

    public function countImport(Playlist $playlist): void
    {
        DB::table('playlists')->where('id', $playlist->id)->increment('imports');
    }
}
