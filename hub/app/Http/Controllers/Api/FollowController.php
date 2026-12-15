<?php

namespace App\Http\Controllers\Api;

use App\Http\Controllers\Controller;
use App\Social\Counters;
use App\Social\Feed;
use App\Social\Follows;
use App\Social\Profiles;
use App\Social\SocialException;
use App\Social\Visibility;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;

/** Following other members, for the mobile app. Follow and unfollow state the wanted end result, so retries and double taps are harmless. */
class FollowController extends Controller
{
    public function follow(Request $request, string $username, Follows $follows): JsonResponse
    {
        return $this->set($request, $username, $follows, true);
    }

    public function unfollow(Request $request, string $username, Follows $follows): JsonResponse
    {
        return $this->set($request, $username, $follows, false);
    }

    /** GET /users/{username}/followers and /following: public, newest first, `?cursor=` from the previous answer's `next`. */
    public function followers(Request $request, string $username, Follows $follows): JsonResponse
    {
        return $this->list($request, $username, $follows, 'followers');
    }

    public function following(Request $request, string $username, Follows $follows): JsonResponse
    {
        return $this->list($request, $username, $follows, 'following');
    }

    /** GET /me/feed?tab=following|latest|top|foryou&page=1 */
    public function feed(Request $request, Feed $feed): JsonResponse
    {
        $d = $request->validate(['tab' => ['nullable', 'in:'.implode(',', Feed::TABS)], 'page' => ['nullable', 'integer', 'min:1', 'max:200']]);
        $page = $feed->page($d['tab'] ?? 'foryou', $request->user(), (int) ($d['page'] ?? 1));
        $items = array_map(function (array $c): array {
            if ($c['author'] !== null) {
                $c['author']['avatar'] = url($c['author']['avatar']);
            }
            $c['url'] = url($c['url']);

            return $c;
        }, $page['items']);

        return response()->json(['items' => $items, 'has_more' => $page['has_more']]);
    }

    private function set(Request $request, string $username, Follows $follows, bool $on): JsonResponse
    {
        $id = $this->resolve($username);
        try {
            $follows->set($request->user(), $id, $on);
        } catch (SocialException $e) {
            abort($e->key === 'not_found' ? 404 : 403, $e->key);
        }

        return response()->json(['is_following' => $on, 'followers' => Counters::many('profile', [$id])[$id]['followers']]);
    }

    private function list(Request $request, string $username, Follows $follows, string $direction): JsonResponse
    {
        $d = $request->validate(['cursor' => ['nullable', 'string', 'max:80'], 'limit' => ['nullable', 'integer', 'min:1', 'max:100']]);
        $id = $this->resolve($username);
        $page = $follows->page($id, $direction, $d['cursor'] ?? null, $request->user('sanctum'), (int) ($d['limit'] ?? 30));
        $page['items'] = array_map(fn (array $u): array => ['avatar' => url($u['avatar'])] + $u, $page['items']);

        return response()->json(['items' => $page['items'], 'next' => $page['next']]);
    }

    /** A visible member by username (case and separators ignored); banned or hidden members do not exist for this API. */
    private function resolve(string $username): int
    {
        $id = Profiles::resolve($username);
        abort_if($id === null || ! Visibility::profile($id), 404);

        return $id;
    }
}
