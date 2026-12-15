<?php

namespace App\Domain\Moderation;

/** A public item loaded for scanning: what it is, a hash of the scanned content, and the text. */
final class Subject
{
    public function __construct(
        public readonly string $type,
        public readonly int $id,
        public readonly string $hash,
        public readonly string $title,
        public readonly string $text,
        public readonly ?string $youtubeId = null,
    ) {}

    /** The bounded text an external provider may receive: the title and evenly sampled pieces of the body. */
    public function excerpt(): string
    {
        $limit = (int) config('moderation.excerpt_chars');
        $body = $this->text;
        if (mb_strlen($body) > $limit) {
            $part = intdiv($limit, 3);
            $body = mb_substr($body, 0, $part)."\n…\n".mb_substr($body, intdiv(mb_strlen($body), 2), $part)."\n…\n".mb_substr($body, -$part);
        }

        return mb_substr(trim($this->title."\n".$body), 0, $limit);
    }
}
