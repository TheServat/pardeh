<?php

namespace App\Http\Controllers\Api;

use App\Domain\Identity\DeviceLogin;
use App\Http\Controllers\Controller;
use App\Http\Requests\DeviceCodeRequest;
use App\Http\Requests\DeviceTokenRequest;
use App\Support\Problem;
use Illuminate\Http\JsonResponse;

class DeviceController extends Controller
{
    public function code(DeviceCodeRequest $request, DeviceLogin $login): JsonResponse
    {
        $code = $login->start($request->validated('name'), $request->validated('platform'));

        return response()->json($code + ['verification_uri' => url('/device')], 201);
    }

    /** RFC 8628 style polling: 202 pending, 200 with the token exactly once, 400 for denied / expired. */
    public function token(DeviceTokenRequest $request, DeviceLogin $login): JsonResponse
    {
        $r = $login->poll($request->validated('device_code'));

        return match ($r['status']) {
            'approved' => response()->json(['access_token' => $r['token'], 'token_type' => 'Bearer', 'device_id' => $r['device_id']]),
            'pending' => response()->json(['error' => 'authorization_pending'], 202),
            'slow_down' => Problem::make(429, 'Polling too fast', null, ['error' => 'slow_down'], ['Retry-After' => (string) DeviceLogin::INTERVAL_SECONDS]),
            'denied' => Problem::make(400, 'Access denied', 'The request was denied.', ['error' => 'access_denied']),
            default => Problem::make(400, 'Code expired', 'Start the sign-in again.', ['error' => 'expired_token']),
        };
    }
}
