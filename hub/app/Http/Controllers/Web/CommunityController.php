<?php

namespace App\Http\Controllers\Web;

use App\Domain\Content\RevisionReader;
use App\Domain\Content\SubtitleParser;
use App\Domain\Site\Cms;
use App\Domain\Site\Seo;
use App\Domain\Site\Settings;
use App\Http\Controllers\Controller;
use App\Models\Revision;
use App\Social\Comments;
use App\Social\Counters;
use App\Social\Feed;
use App\Social\Follows;
use App\Social\Leaderboard;
use App\Social\Marks;
use App\Social\Name;
use App\Social\Notifications;
use App\Social\Profiles;
use App\Social\Registry;
use App\Social\Visibility;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\View\View;

/** Public community pages, server-rendered in Persian (root) and English (/en). Hidden content and banned authors never appear. */
class CommunityController extends Controller
{
    public function __construct(private readonly Feed $feed, private readonly Marks $marks) {}

    public function index(Request $request, string $lang = 'fa'): View
    {
        $this->locale($lang);   // before any text is built, so the title and description are in the page's language
        $tab = in_array($request->query('tab'), Feed::TABS, true) ? (string) $request->query('tab') : 'foryou';
        $filters = ['q' => mb_substr(trim((string) $request->query('q', '')), 0, 80), 'lang' => preg_match('/^[a-z]{2,3}$/', (string) $request->query('l', '')) === 1 ? (string) $request->query('l') : ''];
        $page = max(1, min(200, (int) $request->query('page', 1)));
        $data = $this->feed->page($tab, $request->user(), $page, $filters);
        if ($request->boolean('partial')) {
            $this->locale($lang);

            return view('community._cards', ['items' => $data['items'], 'lang' => $lang, 'p' => $this->p($lang), 'viewer' => $request->user()]);
        }

        return $this->render($lang, 'community.index', ['tab' => $tab, 'filters' => $filters, 'page' => $page, 'data' => $data, 'tags' => $this->feed->trendingTags(),
            'languages' => DB::table('tracks')->whereNotNull('default_revision_id')->distinct()->orderBy('language')->limit(20)->pluck('language')->all()],
            ['title' => Seo::title(__('community.seo_title')), 'description' => __('community.seo_desc'), 'path' => '/community', 'noindex' => $page > 1 || $filters['q'] !== '' || $filters['lang'] !== '']);
    }

    public function video(Request $request, int $video, string $lang): View
    {
        $v = DB::table('videos')->where('id', $video)->whereNull('hidden_at')->first() ?? abort(404);
        $ids = Visibility::revisions()->where('v.id', $video)->orderByRaw('case when t.default_revision_id = r.id then 0 else 1 end')->orderByDesc('r.score')->orderByDesc('r.id')->limit(40)->pluck('r.id')->map(fn ($x) => (int) $x)->all();
        $cards = collect($this->feed->cards($ids, $request->user()))->groupBy('language');
        $thumb = $this->feed->thumbnails([$video])[$video] ?? null;
        $comments = (new Comments)->page('video', $video, (int) $request->query('cpage', 1));
        $url = Seo::url($lang, '/community/video/'.$video);
        $this->locale($lang);

        return $this->render($lang, 'community.video', ['video' => $v, 'groups' => $cards, 'thumb' => $thumb, 'comments' => $comments, 'counts' => Counters::many('video', [$video])[$video],
            'mine' => $this->marks->mine($request->user(), 'video', [$video]), 'youtube' => $this->youtubeUrl($video)],
            ['title' => Seo::title($v->title, __('community.seo_video')), 'description' => Seo::description(__('community.video_desc', ['title' => $v->title])), 'path' => '/community/video/'.$video, 'jsonld' => [Seo::breadcrumbs([[__('community.title'), Seo::url($lang, '/community')], [$v->title, $url]])]]);
    }

    public function revision(Request $request, int $revision, string $lang, RevisionReader $reader): View
    {
        $card = $this->feed->cards([$revision], $request->user())[0] ?? abort(404);
        $rev = Revision::query()->findOrFail($revision);
        $cues = [];
        $text = '';
        try {
            if ($card['kind'] === 1) {
                $all = $reader->cues($rev);
                $cues = ['total' => count($all), 'rows' => array_map(fn (array $c) => [$c[0], SubtitleParser::plain($c[2])], array_slice($all, 0, 40))];
            } else {
                $text = mb_substr($reader->fullText($rev), 0, 5000);
            }
        } catch (\Throwable) {
            abort(404);
        }
        $forks = $this->feed->cards(Visibility::revisions()->where('r.parent_id', $revision)->orderByDesc('r.score')->orderByDesc('r.id')->limit(10)->pluck('r.id')->map(fn ($x) => (int) $x)->all(), $request->user());
        $parent = $rev->parent_id === null ? null : Visibility::revisions()->where('r.id', $rev->parent_id)->first(['r.id', Name::select('u', 'author')]);
        $myVote = $request->user() ? DB::table('votes')->where(['revision_id' => $revision, 'user_id' => $request->user()->id])->value('stars') : null;
        $comments = (new Comments)->page('revision', $revision, (int) $request->query('cpage', 1));
        $this->locale($lang);

        return $this->render($lang, 'community.revision', ['c' => $card, 'cues' => $cues, 'text' => $text, 'forks' => $forks, 'parent' => $parent, 'myVote' => $myVote, 'comments' => $comments, 'youtube' => $this->youtubeUrl($card['video_id'])],
            ['title' => Seo::title($card['title'], __('community.seo_revision', ['language' => $card['language']])), 'description' => Seo::description(__('community.video_desc', ['title' => $card['title']])), 'path' => '/community/revision/'.$revision]);
    }

    public function playlist(Request $request, int $playlist, string $lang): View
    {
        $p = Visibility::playlists()->where('p.id', $playlist)->first(['p.*', Name::select('u', 'author')]) ?? abort(404);
        $items = DB::table('playlist_items')->where('playlist_id', $playlist)->orderBy('position')->limit(200)->get();
        $videoIds = Visibility::revisions()->whereIn('v.id', $items->pluck('video_id')->filter()->all() ?: [0])->distinct()->pluck('v.id')->map(fn ($x) => (int) $x)->all();
        $comments = (new Comments)->page('playlist', $playlist, (int) $request->query('cpage', 1));
        $this->locale($lang);

        return $this->render($lang, 'community.playlist', ['pl' => $p, 'items' => $items, 'withSubs' => array_flip($videoIds), 'counts' => Counters::many('playlist', [$playlist])[$playlist], 'mine' => $this->marks->mine($request->user(), 'playlist', [$playlist]), 'comments' => $comments],
            ['title' => Seo::title($p->title, __('community.seo_playlist')), 'description' => Seo::description((string) ($p->description ?: __('community.seo_desc'))), 'path' => '/community/playlist/'.$playlist]);
    }

    public function profile(Request $request, string $user, string $lang, Follows $follows, Leaderboard $board): View
    {
        $user = Profiles::resolve($user) ?? abort(404);
        $u = Visibility::users()->where('u.id', $user)->first(['u.id', 'u.username', 'u.avatar_version', 'u.created_at', 'u.reputation', Name::select()]) ?? abort(404);
        $tab = $request->query('tab') === 'activity' ? 'activity' : 'shared';
        $visible = Visibility::revisions()->where('r.user_id', $user);
        $counts = Counters::many('profile', [$user])[$user];   // stored counters: no COUNT(*) over the follow table
        $stats = ['followers' => $counts['followers'], 'following' => $counts['following'], 'shared' => (clone $visible)->count() + Visibility::playlists()->where('p.user_id', $user)->count(),
            'stars' => (int) (clone $visible)->sum('r.stars_count')];
        $page = max(1, (int) $request->query('page', 1));
        $size = (int) config('social.feed.page');
        $ids = $tab === 'shared' ? (clone $visible)->orderByDesc('r.id')->forPage($page, $size + 1)->pluck('r.id')->map(fn ($x) => (int) $x)->all() : [];
        $this->locale($lang);

        return $this->render($lang, 'community.profile', ['u' => $u, 'bio' => Profiles::bio($user), 'stats' => $stats, 'points' => $board->forUser($user), 'tab' => $tab, 'cards' => $this->feed->cards(array_slice($ids, 0, $size), $request->user()), 'more' => count($ids) > $size, 'page' => $page,
            'playlists' => $tab === 'shared' && $page === 1 ? Visibility::playlists()->where('p.user_id', $user)->orderByDesc('p.id')->limit(12)->get(['p.id', 'p.title', 'p.items_count']) : collect(),
            'activity' => $tab === 'activity' ? $this->activity($user) : [], 'following' => $follows->isFollowing($request->user(), $user), 'comments' => (new Comments)->page('profile', $user, (int) $request->query('cpage', 1))],
            ['title' => Seo::title($u->name, __('community.seo_profile')), 'description' => __('community.seo_profile_desc', ['name' => $u->name]), 'path' => Name::path($user, $u->username), 'noindex' => $tab === 'activity' || $page > 1]);
    }

    /** Followers or followees of a member, 30 per page by keyset (`?after=` is the opaque cursor of the previous page). */
    public function connections(Request $request, string $user, string $direction, string $lang, Follows $follows): View
    {
        abort_unless(in_array($direction, ['followers', 'following'], true), 404);
        $id = Profiles::resolve($user) ?? abort(404);
        $u = Visibility::users()->where('u.id', $id)->first(['u.id', 'u.username', 'u.avatar_version', Name::select()]) ?? abort(404);
        $data = $follows->page($id, $direction, is_string($request->query('after')) ? $request->query('after') : null, $request->user());
        $this->locale($lang);

        return $this->render($lang, 'community.connections', ['u' => $u, 'direction' => $direction, 'data' => $data],
            ['title' => Seo::title($u->name, __('community.'.$direction)), 'description' => __('community.seo_profile_desc', ['name' => $u->name]), 'path' => Name::path($id, $u->username).'/'.$direction, 'noindex' => true]);
    }

    public function leaderboard(Request $request, string $lang, Leaderboard $board): View
    {
        $period = in_array($request->query('period'), ['day', 'week', 'month', 'all'], true) ? (string) $request->query('period') : 'week';
        $this->locale($lang);

        return $this->render($lang, 'community.leaderboard', ['board' => $board->page($period, $request->user())],
            ['title' => Seo::title(__('community.seo_lb')), 'description' => __('community.seo_lb_desc'), 'path' => '/community/leaderboard']);
    }

    public function saved(Request $request, string $lang): View
    {
        $user = $request->user();
        $ids = DB::table('social_marks')->where(['user_id' => $user->id, 'kind' => 'save', 'subject_type' => 'revision'])->orderByDesc('created_at')->limit(60)->pluck('subject_id')->map(fn ($x) => (int) $x)->all();
        $playlists = Visibility::playlists()->whereIn('p.id', DB::table('social_marks')->where(['user_id' => $user->id, 'kind' => 'save', 'subject_type' => 'playlist'])->select('subject_id'))->get(['p.id', 'p.title', 'p.items_count']);
        $this->locale($lang);

        return $this->render($lang, 'community.saved', ['cards' => $this->feed->cards($ids, $user), 'playlists' => $playlists], ['title' => Seo::title(__('community.saved'), __('community.title')), 'description' => __('community.seo_desc'), 'path' => '/community/saved', 'noindex' => true]);
    }

    public function notifications(Request $request, string $lang): View
    {
        $user = $request->user();
        $items = Notifications::recent($user);
        $labels = [];
        foreach ($items as $n) {
            $labels[$n->id] = Registry::has($n->subject_type) ? Registry::get($n->subject_type)->label((int) $n->subject_id) : '';
        }
        $this->locale($lang);
        $view = $this->render($lang, 'community.notifications', ['items' => $items, 'labels' => $labels], ['title' => Seo::title(__('community.notifications'), __('community.title')), 'description' => __('community.seo_desc'), 'path' => '/community/notifications', 'noindex' => true]);
        $html = $view->render();   // built from the unread state first
        Notifications::markAllRead($user);

        return view('community._raw', ['html' => $html]);
    }

    /** @return list<array<string, mixed>> */
    private function activity(int $user): array
    {
        $rows = [];
        foreach (Visibility::revisions()->where('r.user_id', $user)->orderByDesc('r.id')->limit(15)->get(['r.id', 'r.created_at', 'v.title']) as $r) {
            $rows[] = ['at' => $r->created_at, 'kind' => 'share', 'text' => $r->title, 'url' => '/community/revision/'.$r->id];
        }
        foreach (Visibility::playlists()->where('p.user_id', $user)->orderByDesc('p.id')->limit(10)->get(['p.id', 'p.created_at', 'p.title']) as $r) {
            $rows[] = ['at' => $r->created_at, 'kind' => 'playlist', 'text' => $r->title, 'url' => '/community/playlist/'.$r->id];
        }
        foreach (DB::table('social_comments')->where('user_id', $user)->whereNull('hidden_at')->whereNull('deleted_at')->whereIn('subject_type', ['revision', 'playlist', 'video'])->orderByDesc('id')->limit(10)->get() as $c) {
            if (Registry::visible($c->subject_type, (int) $c->subject_id)) {
                $rows[] = ['at' => $c->created_at, 'kind' => 'comment', 'text' => mb_substr($c->body, 0, 140), 'url' => Registry::get($c->subject_type)->url((int) $c->subject_id, 'fa')];
            }
        }
        usort($rows, fn ($a, $b) => strcmp((string) $b['at'], (string) $a['at']));

        return array_slice($rows, 0, 25);
    }

    private function youtubeUrl(int $videoId): ?string
    {
        $yt = DB::table('video_identifiers')->where(['video_id' => $videoId, 'type' => 1])->where('value', 'like', 'yt:%')->value('value');

        return $yt !== null && preg_match('/^[A-Za-z0-9_-]{6,20}$/', substr((string) $yt, 3)) === 1 ? 'https://www.youtube.com/watch?v='.substr((string) $yt, 3) : null;
    }

    private function p(string $lang): string
    {
        return $lang === 'en' ? '/en' : '';
    }

    private function locale(string $lang): void
    {
        app()->setLocale($lang === 'en' ? 'en' : 'fa');
    }

    /**
     * @param  array<string, mixed>  $data
     * @param  array<string, mixed>  $meta
     */
    private function render(string $lang, string $view, array $data, array $meta): View
    {
        $this->locale($lang);
        $user = request()->user();

        return view($view, $data + ['lang' => $lang, 'p' => $this->p($lang), 's' => Cms::published($lang), 'viewer' => $user, 'unread' => $user === null ? 0 : Notifications::unread($user)]
            + ['meta' => $meta + ['jsonld' => [Seo::breadcrumbs([[(string) Settings::get('site.name'), Seo::url($lang, '/')], [__('community.title'), Seo::url($lang, '/community')]])]]]);
    }
}
