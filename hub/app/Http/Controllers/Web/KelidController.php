<?php

namespace App\Http\Controllers\Web;

use App\Domain\Captcha\CaptchaVerifier;
use App\Domain\Site\Settings;
use App\Http\Controllers\Controller;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;

class KelidController extends Controller
{
    private const ACTIONS = ['signup', 'login', 'reset', 'verify_resend', 'device', 'report', 'contact', 'costly'];

    public function challenge(Request $request, CaptchaVerifier $captcha): JsonResponse
    {
        $action = (string) $request->query('action', '');
        abort_unless(in_array($action, self::ACTIONS, true), 422, 'Unknown action');
        $challenge = $captcha->challenge($action, (string) Settings::get('captcha.level'));
        abort_if($challenge === null, 503, 'Captcha is unavailable');

        return response()->json($challenge, 200, ['Cache-Control' => 'no-store']);
    }
}
