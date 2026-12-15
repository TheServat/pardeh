<?php

namespace App\Http\Middleware;

use App\Support\Problem;
use Closure;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Symfony\Component\HttpFoundation\Response;

/**
 * Replay protection for write endpoints. The first request with an Idempotency-Key claims the key (primary key
 * (user, key)); a retry with the same body gets the stored response, a concurrent duplicate gets 409, and the same
 * key with a different body is rejected. A claim whose first request died (a crash leaves status null) is abandoned
 * after PENDING_TTL_MINUTES: the next retry takes the key over instead of getting 409 for days.
 */
class Idempotent
{
    public const PENDING_TTL_MINUTES = 5;

    public function handle(Request $request, Closure $next): Response
    {
        $key = (string) $request->header('Idempotency-Key', '');
        if ($key === '' || strlen($key) > 64 || ! preg_match('/^[A-Za-z0-9._:-]+$/', $key)) {
            return Problem::make(400, 'Idempotency-Key required', 'Send an Idempotency-Key header (1-64 chars: letters, digits, . _ : -).');
        }
        $userId = (int) $request->user()?->id;
        $hash = hash('sha256', $request->method().$request->path().$request->getContent());
        // Compare-and-delete: only the one retry that removes the abandoned row can claim it again.
        DB::table('idempotency_keys')->where(['user_id' => $userId, 'key' => $key])->whereNull('status')
            ->where('created_at', '<', now()->subMinutes(self::PENDING_TTL_MINUTES))->delete();
        $claimed = DB::table('idempotency_keys')->insertOrIgnore(['user_id' => $userId, 'key' => $key, 'request_hash' => $hash, 'created_at' => now()]);
        if ($claimed === 0) {
            $row = DB::table('idempotency_keys')->where(['user_id' => $userId, 'key' => $key])->first();
            if ($row === null || $row->request_hash !== $hash) {
                return Problem::make(422, 'Idempotency-Key reuse', 'This key was already used with a different request.');
            }
            if ($row->status === null) {
                return Problem::make(409, 'Request in progress', 'The first request with this key is still being processed.', [], ['Retry-After' => '2']);
            }

            return new JsonResponse(json_decode((string) $row->body, true), (int) $row->status, ['Idempotent-Replayed' => 'true']);
        }
        try {
            $response = $next($request);
        } catch (\Throwable $e) {
            DB::table('idempotency_keys')->where(['user_id' => $userId, 'key' => $key])->delete();   // let the client retry
            throw $e;
        }
        if ($response->getStatusCode() >= 500 || $response->getStatusCode() === 429) {
            DB::table('idempotency_keys')->where(['user_id' => $userId, 'key' => $key])->delete();
        } else {
            DB::table('idempotency_keys')->where(['user_id' => $userId, 'key' => $key])->update(['status' => $response->getStatusCode(), 'body' => $response->getContent()]);
        }

        return $response;
    }
}
