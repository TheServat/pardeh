<?php

namespace App\Http\Controllers\Admin;

use App\Domain\Admin\UserBans;
use App\Domain\Moderation\Actions;
use App\Domain\Moderation\Provider\Guard;
use App\Domain\Moderation\ReviewQueue;
use App\Domain\Moderation\Rules;
use App\Domain\Moderation\StateChanged;
use App\Domain\Moderation\Subjects;
use App\Http\Controllers\Controller;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\View\View;
use InvalidArgumentException;

/** The review queue (user reports and automatic flags together), term lists and moderation settings. */
class ModerationController extends Controller
{
    public function queue(Request $request, ReviewQueue $queue): View
    {
        $d = $request->validate(['category' => ['nullable', 'in:'.implode(',', [...Rules::FLAG_CATEGORIES, 'other'])], 'type' => ['nullable', 'in:'.implode(',', Subjects::TYPES)]]);

        return view('admin.reports', ['items' => $queue->items($d['category'] ?? null, $d['type'] ?? null), 'category' => $d['category'] ?? '', 'type' => $d['type'] ?? '']);
    }

    /** Quick actions from the queue: hide, restore, dismiss (moderators). `expected_hidden` is the optimistic check. */
    public function act(Request $request, Actions $actions): RedirectResponse
    {
        $d = $request->validate(['type' => ['required', 'in:'.implode(',', Subjects::TYPES)], 'id' => ['required', 'integer', 'min:1'], 'action' => ['required', 'in:hide,restore,dismiss'], 'expected_hidden' => ['nullable', 'in:0,1']]);
        $expected = isset($d['expected_hidden']) ? (bool) (int) $d['expected_hidden'] : null;
        try {
            match ($d['action']) {
                'hide' => $actions->setHidden($request->user(), $d['type'], (int) $d['id'], true, $expected),
                'restore' => $actions->setHidden($request->user(), $d['type'], (int) $d['id'], false, $expected),
                'dismiss' => $actions->dismiss($request->user(), $d['type'], (int) $d['id']),
                default => null,
            };
        } catch (StateChanged) {
            return back()->with('mod_error', 'changed');
        } catch (InvalidArgumentException) {
            return back()->with('mod_error', 'missing');
        }

        return back()->with('status', 'saved');
    }

    /** Admin only, password confirmed recently (route middleware), reason required. */
    public function delete(Request $request, Actions $actions): RedirectResponse
    {
        $d = $request->validate(['type' => ['required', 'in:video,revision,playlist'], 'id' => ['required', 'integer', 'min:1'], 'reason' => ['required', 'string', 'max:300']]);
        try {
            $actions->delete($request->user(), $d['type'], (int) $d['id'], $d['reason']);
        } catch (InvalidArgumentException) {
            return back()->with('mod_error', 'missing');
        }

        return back()->with('status', 'saved');
    }

    public function ban(Request $request): RedirectResponse
    {
        $d = $request->validate(['user_id' => ['required', 'integer', 'min:1'], 'note' => ['nullable', 'string', 'max:300']]);
        UserBans::set($request->user(), (int) $d['user_id'], true, $d['note'] ?? null);

        return back()->with('status', 'saved');
    }

    public function terms(Request $request): View
    {
        $category = in_array($request->query('category'), Rules::CATEGORIES, true) ? (string) $request->query('category') : 'adult';

        return view('admin.moderation.terms', [
            'category' => $category, 'version' => Rules::version(),
            'terms' => DB::table('moderation_terms')->where('category', $category)->orderBy('lang')->orderByDesc('weight')->orderBy('term')->get(),
            'history' => DB::table('audit_log')->leftJoin('users', 'users.id', '=', 'audit_log.actor_id')->where('action', 'like', 'moderation.%')->orderByDesc('audit_log.id')->limit(15)->get(['audit_log.*', 'users.name as actor']),
            'settings' => ['autohide_enabled' => Rules::autoHideEnabled(), 'autohide_threshold' => Rules::autoHideThreshold(), 'layer_openai' => Rules::layerEnabled('openai'), 'layer_llm' => Rules::layerEnabled('llm'), 'layer_youtube' => Rules::layerEnabled('youtube')],
            'configured' => ['openai' => (string) config('moderation.openai.key') !== '', 'llm' => (string) config('moderation.llm.key') !== '' && (string) config('moderation.llm.base_url') !== '' && (string) config('moderation.llm.model') !== '', 'youtube' => (string) config('moderation.youtube.key') !== ''],
            'open' => ['openai' => Guard::isOpen('openai'), 'llm' => Guard::isOpen('llm'), 'youtube' => Guard::isOpen('youtube')],
        ]);
    }

    public function termSave(Request $request): RedirectResponse
    {
        $d = $request->validate(['id' => ['nullable', 'integer'], 'category' => ['required', 'in:'.implode(',', Rules::CATEGORIES)], 'lang' => ['required', 'in:fa,en,any'], 'term' => ['required', 'string', 'min:2', 'max:120'],
            'weight' => ['required', 'integer', 'between:1,3'], 'enabled' => ['nullable', 'boolean']]);
        try {
            Rules::saveTerm($request->user(), $d['category'], $d['lang'], $d['term'], (int) $d['weight'], $request->boolean('enabled', true), isset($d['id']) ? (int) $d['id'] : null);
        } catch (InvalidArgumentException) {
            return back()->with('mod_error', 'bad_term');
        }

        return back()->with('status', 'saved');
    }

    public function termDelete(Request $request, int $term): RedirectResponse
    {
        Rules::deleteTerm($request->user(), $term);

        return back()->with('status', 'saved');
    }

    public function termImport(Request $request): RedirectResponse
    {
        $d = $request->validate(['category' => ['required', 'in:'.implode(',', Rules::CATEGORIES)], 'lang' => ['required', 'in:fa,en,any'], 'lines' => ['required', 'string', 'max:20000']]);
        Rules::importLines($request->user(), $d['category'], $d['lang'], $d['lines']);

        return back()->with('status', 'saved');
    }

    public function settings(Request $request): RedirectResponse
    {
        $d = $request->validate(['autohide_threshold' => ['required', 'numeric', 'between:0.5,1']]);
        Rules::saveSettings(['autohide_enabled' => $request->boolean('autohide_enabled'), 'autohide_threshold' => $d['autohide_threshold'], 'layer_openai' => $request->boolean('layer_openai'),
            'layer_llm' => $request->boolean('layer_llm'), 'layer_youtube' => $request->boolean('layer_youtube')], $request->user());

        return back()->with('status', 'saved');
    }
}
