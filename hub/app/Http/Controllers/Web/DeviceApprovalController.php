<?php

namespace App\Http\Controllers\Web;

use App\Domain\Identity\DeviceLogin;
use App\Http\Controllers\Controller;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\View\View;

class DeviceApprovalController extends Controller
{
    public function show(Request $request): View
    {
        return view('device', ['code' => (string) $request->query('code', '')]);
    }

    /** The signed-in user approves or denies the code an app is displaying. */
    public function decide(Request $request, DeviceLogin $login): RedirectResponse
    {
        $data = $request->validate(['user_code' => ['required', 'string', 'max:12'], 'action' => ['required', 'in:approve,deny']]);
        $ok = $login->decide($request->user(), $data['user_code'], $data['action'] === 'approve');

        return back()->with($ok ? 'status' : 'error', $ok ? ($data['action'] === 'approve' ? 'device.approved' : 'device.denied') : 'device.invalid');
    }
}
