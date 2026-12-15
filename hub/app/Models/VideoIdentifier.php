<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;

class VideoIdentifier extends Model
{
    public const URL = 1;

    public const OSHASH = 2;

    public const IMDB = 3;

    public $timestamps = false;

    protected $guarded = [];
}
