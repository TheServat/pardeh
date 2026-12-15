<?php

namespace App\Http\Controllers\Web;

use App\Domain\Roadmaps\Progress;
use App\Domain\Roadmaps\RoadmapCatalog;
use App\Http\Controllers\Controller;
use App\Social\Marks;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;

/**
 * The personal side of the public roadmap pages, called by learn.js with the web session: progress and "For you".
 * Always no-store; anonymous visitors get {signed_in: false} so the cacheable pages stay identical for everyone.
 */
class LearnMeController extends Controller
{
    public function __construct(private readonly Progress $progress, private readonly RoadmapCatalog $catalog, private readonly Marks $marks) {}

    public function state(Request $request): JsonResponse
    {
        $user = $request->user();
        if ($user === null || $user->isBanned()) {
            return $this->json(['signed_in' => false]);
        }
        $ids = array_slice(array_values(array_unique(array_filter(array_map('intval', explode(',', (string) $request->query('ids', ''))), fn ($i) => $i > 0))), 0, 60);
        $out = ['signed_in' => true, 'csrf' => csrf_token(), 'progress' => (object) $this->progress->summary($user->id, $ids)];
        // The visitor's own likes and saves for the roadmaps on the page, in one query ("like" and "save" per roadmap id).
        $mine = [];
        foreach (array_keys($this->marks->mine($user, 'roadmap', array_merge($ids, [(int) $request->query('roadmap', 0)]))) as $key) {
            [$kind, $rid] = explode(':', $key);
            $mine[$rid][] = $kind;
        }
        $out['marks'] = (object) $mine;
        if (($roadmap = (int) $request->query('roadmap', 0)) > 0) {
            $out['done'] = $this->progress->forRoadmap($user->id, $roadmap)['done'];
        }

        return $this->json($out);
    }

    public function forYou(Request $request): JsonResponse
    {
        $user = $request->user();
        if ($user === null || $user->isBanned()) {
            return $this->json(['signed_in' => false, 'html' => '']);
        }
        $lang = $request->query('lang') === 'en' ? 'en' : 'fa';
        app()->setLocale($lang);
        $cards = $this->catalog->cards($this->progress->forYou($user->id, $this->catalog), $lang);
        $html = view('learn.partials.cards', ['cards' => $cards, 'lang' => $lang, 'p' => $lang === 'en' ? '/en' : ''])->render();

        return $this->json(['signed_in' => true, 'html' => $html, 'ids' => array_column($cards, 'id')]);
    }

    /** Idempotent: repeating a request changes nothing; an older `ts` than the stored one is ignored (late offline writes). */
    public function mark(Request $request): JsonResponse
    {
        $d = $request->validate(['step_id' => ['required', 'integer', 'min:1'], 'done' => ['required', 'boolean'], 'ts' => ['nullable', 'integer', 'min:0']]);
        abort_unless($this->progress->set($request->user()->id, (int) $d['step_id'], (bool) $d['done'], isset($d['ts']) ? (int) $d['ts'] : null, $this->catalog), 404);
        $roadmapId = (int) DB::table('roadmap_steps')->where('id', $d['step_id'])->value('roadmap_id');

        return $this->json(['ok' => true, 'summary' => $this->progress->summary($request->user()->id, [$roadmapId])[$roadmapId]]);
    }

    /** @param  array<string, mixed>  $data */
    private function json(array $data): JsonResponse
    {
        return response()->json($data, 200, ['Cache-Control' => 'private, no-store', 'Vary' => 'Cookie']);
    }
}
