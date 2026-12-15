<?php

namespace App\Domain\Releases;

/** Picks the primary file per system for the landing cards; the downloads page lists every file. */
final class DownloadCards
{
    /**
     * @param  array{assets: list<array<string, mixed>>}|null  $release
     * @param  array<string, mixed>  $s  landing strings
     * @return list<array{key: string, label: string, asset: array<string, mixed>|null}>
     */
    public static function build(?array $release, array $s): array
    {
        $assets = $release['assets'] ?? [];
        $find = function (string $platform, array $arches, array $kinds) use ($assets): ?array {
            foreach ($kinds as $kind) {
                foreach ($arches as $arch) {
                    foreach ($assets as $a) {
                        if ($a['platform'] === $platform && $a['arch'] === $arch && $a['kind'] === $kind) {
                            return $a;
                        }
                    }
                }
            }

            return null;
        };

        return [
            ['key' => 'windows', 'label' => $s['dlWindows'], 'asset' => $find('windows', ['x64'], ['exe', 'msi'])],
            ['key' => 'mac-arm', 'label' => $s['dlMacArm'], 'asset' => $find('macos', ['arm64', 'universal'], ['dmg'])],
            ['key' => 'mac-intel', 'label' => $s['dlMacIntel'], 'asset' => $find('macos', ['x64', 'universal'], ['dmg'])],
            ['key' => 'linux', 'label' => $s['dlLinux'], 'asset' => $find('linux', ['x64'], ['appimage', 'deb', 'rpm'])],
        ];
    }

    /**
     * The Android button: the arm64 APK by default (the universal one when there is no arm64), then 32-bit ARM. Every other APK
     * of the release (x86_64, or an ARM build that is not the primary) goes to the small "other builds" list. No APK means null.
     *
     * @param  array{assets: list<array<string, mixed>>}|null  $release
     * @return array{primary: array<string, mixed>|null, others: list<array{asset: array<string, mixed>, label: string}>}
     */
    public static function android(?array $release): array
    {
        $apks = array_values(array_filter($release['assets'] ?? [], fn ($a) => $a['platform'] === 'android' && $a['kind'] === 'apk'));
        $primary = null;
        foreach (['arm64', 'universal', 'armv7'] as $arch) {
            foreach ($apks as $a) {
                if ($a['arch'] === $arch) {
                    $primary = $a;
                    break 2;
                }
            }
        }
        $labels = ['arm64' => 'apkArm64', 'armv7' => 'apkArmv7', 'x64' => 'apkX64', 'universal' => 'apkUniversal'];
        $others = [];
        foreach ($apks as $a) {
            if ($primary !== null && $a['id'] !== $primary['id'] && isset($labels[$a['arch']])) {
                $others[] = ['asset' => $a, 'label' => $labels[$a['arch']]];
            }
        }

        return ['primary' => $primary, 'others' => $others];
    }

    public static function size(int $bytes): string
    {
        return $bytes >= 1048576 ? number_format($bytes / 1048576, 0).' MB' : number_format(max($bytes, 1) / 1024, 0).' KB';
    }
}
