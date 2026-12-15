<?php

namespace Tests\Support;

use App\Domain\Content\RevisionService;
use App\Domain\Roadmaps\RoadmapBuilder;
use App\Models\Revision;
use App\Models\Track;
use App\Models\User;
use App\Models\Video;
use App\Models\VideoIdentifier;
use Illuminate\Support\Facades\Crypt;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Http;

/** Builders for roadmap tests: users, YouTube videos with subtitle revisions and ready roadmaps. */
trait RoadmapFixtures
{
    protected function admin(): User
    {
        $u = User::factory()->create(['role' => 'admin', 'password' => 'correct horse battery']);
        $u->forceFill(['totp_secret' => Crypt::encryptString('JBSWY3DPEHPK3PXP'), 'totp_confirmed_at' => now()])->save();

        return $u;
    }

    protected function moderator(): User
    {
        $u = User::factory()->create(['role' => 'moderator']);
        $u->forceFill(['totp_secret' => Crypt::encryptString('JBSWY3DPEHPK3PXP'), 'totp_confirmed_at' => now()])->save();

        return $u;
    }

    protected function member(array $attrs = []): User
    {
        return User::factory()->create($attrs + ['created_at' => now()->subDays(5)]);
    }

    /** @return array<string, mixed> admin-area session flags (2FA passed, password recently confirmed) */
    protected function staffSession(): array
    {
        return ['admin_2fa' => true, 'admin_confirmed_at' => time()];
    }

    protected function fakeYoutube(): void
    {
        Http::fake(['www.youtube.com/oembed*' => Http::response(['title' => 'Intro to Python', 'author_name' => 'Some Channel']), 'googleapis.com/*' => Http::response([], 404)]);
    }

    /** A Hub video for a YouTube id with one revision per requested language. @return array{video: Video, revisions: array<string, Revision>} */
    protected function hubVideo(string $ytId, array $langs = ['en', 'fa'], ?int $userId = null): array
    {
        $video = Video::query()->create(['title' => 'Video '.$ytId, 'platform' => Video::PLATFORM_YOUTUBE]);
        VideoIdentifier::query()->create(['video_id' => $video->id, 'type' => VideoIdentifier::URL, 'value' => 'yt:'.$ytId]);
        $revisions = [];
        foreach ($langs as $lang) {
            $revisions[$lang] = $this->addRevision($video, $lang, $userId);
        }

        return ['video' => $video, 'revisions' => $revisions];
    }

    protected function addRevision(Video $video, string $lang, ?int $userId = null, string $text = 'Hello world'): Revision
    {
        $track = Track::query()->firstOrCreate(['video_id' => $video->id, 'kind' => Track::SUBTITLE, 'language' => $lang]);
        $vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\n{$text} {$lang} ".uniqid()."\n\n00:00:04.000 --> 00:00:06.000\nSecond line\n";

        return app(RevisionService::class)->store($track, $userId, $vtt)['revision'];
    }

    /** A published official roadmap with one section and one lesson per given YouTube id. @param  array<string, mixed>  $extra */
    protected function roadmap(string $titleEn, string $titleFa = '', array $extra = [], array $ytIds = ['aaaaaaaaaaa'], ?User $by = null, bool $official = true, bool $publish = true): int
    {
        $this->fakeYoutube();
        $by ??= $this->admin();
        $b = app(RoadmapBuilder::class);
        $id = $b->create($by, $extra + ['title_en' => $titleEn, 'title_fa' => $titleFa, 'level' => 'beginner', 'summary_en' => $extra['summary_en'] ?? null, 'tags' => $extra['tags'] ?? []], $official);
        $v = 1;
        $v = $b->addSection($by, $id, $v, ['title_en' => 'Basics', 'title_fa' => 'مقدمه']);
        $section = (int) DB::table('roadmap_sections')->where('roadmap_id', $id)->value('id');
        foreach ($ytIds as $yt) {
            $v = $b->addStep($by, $id, $v, $section, 'https://youtu.be/'.$yt);
        }
        if ($publish) {
            $b->publish($by, $id, $v);
        }

        return $id;
    }
}
