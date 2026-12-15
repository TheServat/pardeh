<?php

namespace App\Domain\Moderation;

use App\Domain\Moderation\Provider\Classifier;
use App\Domain\Moderation\Provider\LlmClassifier;
use App\Domain\Moderation\Provider\OpenAiModeration;
use App\Domain\Moderation\Provider\ProviderUnavailable;
use App\Domain\Moderation\Provider\YoutubeMetadata;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;

/**
 * Scans one public item through layer 1 (term lists, always) and the optional external layers, then records flags.
 *
 * Idempotent: a scan is keyed on (item, content hash, signature). The signature holds the rules version and the layers that
 * answered, so the same content under the same rules is never scanned twice, and an item scanned while a provider was down
 * is picked up again by `moderation:rescan` once it is back. Results are written only if the content still has the hash
 * that was scanned (checked under the item's row lock); otherwise they are dropped as stale and a newer scan owns the item.
 */
final class Scanner
{
    public const SCANNED = 'scanned';

    public const UNCHANGED = 'unchanged';

    public const STALE = 'stale';

    public const GONE = 'gone';

    /** @var list<Classifier> */
    private array $classifiers;

    public function __construct(private readonly Subjects $subjects, private readonly Actions $actions, OpenAiModeration $openai, LlmClassifier $llm, YoutubeMetadata $youtube)
    {
        $this->classifiers = [$openai, $llm, $youtube];
    }

    /** The signature a fully answered scan of this item type has under the current rules and configuration. */
    public function expectedSignature(string $type): string
    {
        $letters = ['t'];
        foreach ($this->classifiers as $c) {
            if ($c->enabled() && ($c->name() !== 'youtube' || $type === 'video')) {
                $letters[] = self::letter($c);
            }
        }
        sort($letters);

        return 'r'.Rules::version().':'.implode('', $letters);
    }

    public function scan(string $type, int $id, bool $force = false): string
    {
        $subject = $this->subjects->load($type, $id);
        if ($subject === null) {
            return self::GONE;
        }
        $expected = $this->expectedSignature($type);
        $last = DB::table('moderation_scans')->where(['subject_type' => $type, 'subject_id' => $id])->first();
        if (! $force && $last !== null && $last->content_hash === $subject->hash && $last->signature === $expected) {
            return self::UNCHANGED;
        }

        $findings = $this->termFindings($subject);
        $answered = ['t'];
        $sources = ['terms'];
        foreach ($this->classifiers as $c) {
            if (! $c->enabled() || ($c->name() === 'youtube' && $type !== 'video')) {
                continue;
            }
            try {
                array_push($findings, ...$c->classify($subject));
                $answered[] = self::letter($c);
                $sources[] = $c->name();
            } catch (ProviderUnavailable $e) {
                Log::warning('moderation layer unavailable', ['layer' => $c->name(), 'reason' => $e->getMessage()]);   // degrade to the layers that work
            }
        }
        sort($answered);
        $signature = 'r'.Rules::version().':'.implode('', $answered);

        return DB::transaction(function () use ($subject, $findings, $sources, $signature): string {
            DB::table(Subjects::TABLES[$subject->type])->where('id', $subject->id)->lockForUpdate()->value('id');
            if ($this->subjects->currentHash($subject->type, $subject->id) !== $subject->hash) {
                return self::STALE;   // edited or hidden while scanning: the result describes content that no longer exists
            }
            $this->record($subject, $findings, $sources);
            DB::table('moderation_scans')->upsert([['subject_type' => $subject->type, 'subject_id' => $subject->id, 'content_hash' => $subject->hash, 'signature' => $signature, 'scanned_at' => now()]],
                ['subject_type', 'subject_id'], ['content_hash', 'signature', 'scanned_at']);

            return self::SCANNED;
        });
    }

    /** @return list<Finding> */
    private function termFindings(Subject $subject): array
    {
        $result = Rules::matcher()->match($subject->title."\n".$subject->text);
        $out = [];
        foreach ($result['scores'] as $category => $score) {
            if ($score >= (float) config('moderation.min_score')) {
                $out[] = new Finding($category, $score, 'terms', 'terms-r'.Rules::version(), ['matches' => $result['evidence'][$category] ?? []]);
            }
        }

        return $out;
    }

    /**
     * @param  list<Finding>  $findings
     * @param  list<string>  $sources  layers that answered; flags of other layers are left alone
     */
    private function record(Subject $subject, array $findings, array $sources): void
    {
        $key = ['subject_type' => $subject->type, 'subject_id' => $subject->id];
        $seen = [];
        $autoHide = false;
        foreach ($findings as $f) {
            $seen[$f->source.'/'.$f->category] = true;
            $unique = $key + ['category' => $f->category, 'source' => $f->source, 'content_hash' => $subject->hash];
            $values = ['rules_version' => Rules::version(), 'score' => $f->score, 'model' => $f->model, 'evidence' => json_encode($f->evidence, JSON_UNESCAPED_UNICODE), 'updated_at' => now()];
            DB::table('moderation_flags')->insertOrIgnore($unique + $values + ['status' => 'open', 'version' => 1, 'created_at' => now()]);
            // An open flag is refreshed; a dismissed or confirmed one is a human decision and stays (no re-raise for unchanged content).
            // Only a system "superseded" dismissal is reopened.
            DB::table('moderation_flags')->where($unique)->where(fn ($q) => $q->where('status', 'open')->orWhere(fn ($r) => $r->where('status', 'dismissed')->where('note', 'superseded')->whereNull('handled_by')))
                ->update($values + ['status' => 'open', 'note' => null]);
            $autoHide = $autoHide || ($f->category === 'adult' && $f->score >= Rules::autoHideThreshold());
        }
        // Flags of older content, and of answered layers that no longer find anything, are closed by the system.
        DB::table('moderation_flags')->where($key)->where('status', 'open')->get(['id', 'content_hash', 'source', 'category'])->each(function (object $flag) use ($subject, $sources, $seen): void {
            $obsolete = $flag->content_hash !== $subject->hash || (in_array($flag->source, $sources, true) && ! isset($seen[$flag->source.'/'.$flag->category]));
            if ($obsolete) {
                DB::table('moderation_flags')->where('id', $flag->id)->where('status', 'open')->update(['status' => 'dismissed', 'note' => 'superseded', 'handled_at' => now(), 'version' => DB::raw('version + 1'), 'updated_at' => now()]);
            }
        });
        if ($autoHide && Rules::autoHideEnabled()) {
            $this->actions->setHidden(null, $subject->type, $subject->id, true, false, 'adult content above the automatic threshold', 'auto_hidden');
        }
    }

    private static function letter(Classifier $c): string
    {
        return match ($c->name()) {
            'openai' => 'o', 'llm' => 'l', default => 'y',
        };
    }
}
