<?php

namespace App\Http\Controllers\Api;

use App\Domain\Messenger\Providers;
use App\Http\Controllers\Controller;
use App\Jobs\ProcessMessengerUpdate;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;

/**
 * Receives Bale updates. Acknowledged fast: the update is validated, queued and answered 200; the work happens in the
 * job. Bale's setWebhook has only a `url`, so the path secret is checked in constant time and a wrong secret (or an
 * unconfigured bot) is a plain 404 that reveals nothing.
 */
class MessengerWebhookController extends Controller
{
    public function __invoke(Request $request, string $secret): JsonResponse
    {
        $expected = Providers::baleWebhookSecret();
        abort_unless(Providers::enabled(Providers::BALE) && hash_equals($expected, $secret), 404);
        $update = $request->json()->all();
        if (! isset($update['update_id'])) {
            return response()->json(['ok' => true]);   // nothing to do; a non-2xx would only make Bale retry it
        }
        ProcessMessengerUpdate::dispatch(Providers::BALE, $update);

        return response()->json(['ok' => true]);
    }
}
