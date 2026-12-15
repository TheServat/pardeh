<?php

namespace App\Domain\Releases;

/**
 * Classifies a release asset by file name. Installers are named by the Tauri defaults with the product prefix:
 * Oly_<version>_x64-setup.exe, Oly_<version>_x64_en-US.msi, Oly_<version>_aarch64.dmg, Oly_<version>_amd64.AppImage,
 * Oly_<version>_amd64.deb, Oly-<version>-1.x86_64.rpm, Oly_<version>_universal.apk. Android builds are one APK per ABI: arm64-v8a (arm64), armeabi-v7a (armv7), x86_64 (x64), or universal.
 */
final class AssetMatcher
{
    /** @return array{platform: string, arch: string, kind: string}|null null for signatures, checksums and updater files */
    public static function match(string $name): ?array
    {
        if (! preg_match('/^Oly[_-]/i', $name) || preg_match('/\.(sig|json|txt|blockmap|yml|yaml)$|\.tar\.gz$|\.zip$/i', $name)) {
            return null;
        }
        $lower = strtolower($name);
        $arch = match (true) {
            (bool) preg_match('/(aarch64|arm64)/', $lower) => 'arm64',
            (bool) preg_match('/(armeabi|armv7|arm32)/', $lower) => 'armv7',
            str_contains($lower, 'universal') => 'universal',
            default => 'x64',
        };
        $kinds = [
            'exe' => ['windows', '/\.exe$/'], 'msi' => ['windows', '/\.msi$/'], 'dmg' => ['macos', '/\.dmg$/'],
            'appimage' => ['linux', '/\.appimage$/'], 'deb' => ['linux', '/\.deb$/'], 'rpm' => ['linux', '/\.rpm$/'], 'apk' => ['android', '/\.apk$/'],
        ];
        foreach ($kinds as $kind => [$platform, $re]) {
            if (preg_match($re, $lower)) {
                if ($platform === 'android' && ! preg_match('/(x64|x86|arm64|aarch64|armeabi|armv7|arm32)/', $lower)) {
                    $arch = 'universal';
                }

                return ['platform' => $platform, 'arch' => $arch, 'kind' => $kind];
            }
        }

        return null;
    }
}
