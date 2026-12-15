<?php

namespace App\Social;

/**
 * A kind of content the social module can attach reactions, saves and comments to. A feature registers one implementation
 * (see SocialServiceProvider) and gets the whole module for its own table, without the module knowing the feature.
 */
interface Attachable
{
    /** Stable short key stored in `subject_type` (at most 16 characters), for example "revision" or "roadmap". */
    public function type(): string;

    /**
     * Which of these ids may be shown publicly right now: the item exists, is not hidden or deleted, and its owner is not
     * banned. Hidden items must not collect new reactions or comments. @param list<int> $ids @return list<int>
     */
    public function visible(array $ids): array;

    /** The user who owns the item (receives notifications and points), or null. */
    public function owner(int $id): ?int;

    /** Public page of the item, relative to the site root, for a language ("fa" or "en"). */
    public function url(int $id, string $lang): string;

    /** Short human label for notifications. */
    public function label(int $id): string;
}
