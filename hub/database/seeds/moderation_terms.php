<?php

// Starting term lists: [category, language, weight (1 weak .. 3 strong), terms]. Admins edit them in the panel afterwards;
// a hit only sends an item to the review queue, it never deletes anything.
return [
    ['adult', 'en', 3, ['porn', 'porno', 'pornhub', 'pornography', 'xxx', 'hentai', 'blowjob', 'handjob', 'cumshot', 'creampie', 'milf', 'nsfw', 'xvideos', 'onlyfans leak', 'sex tape']],
    ['adult', 'en', 2, ['sex', 'sexy', 'nude', 'nudes', 'naked', 'erotic', 'orgasm', 'strip tease', 'fetish', 'escort service']],
    ['adult', 'fa', 3, ['سکس', 'پورن', 'پورنو', 'سکسی', 'کص', 'کیر', 'جنده', 'ساک زدن', 'فیلم سکسی']],
    ['adult', 'fa', 2, ['لخت', 'برهنه', 'عکس لخت', 'شهوت', 'شهوتی', 'عشق بازی', 'اروتیک']],
    ['political', 'en', 2, ['election', 'elections', 'president', 'parliament', 'referendum', 'regime', 'political party', 'propaganda', 'sanctions', 'protest', 'protesters', 'dictator', 'opposition leader']],
    ['political', 'en', 1, ['politics', 'political', 'government', 'minister', 'senator', 'campaign', 'vote for']],
    ['political', 'fa', 2, ['انتخابات', 'ریاست جمهوری', 'رئیس جمهور', 'مجلس شورا', 'همه پرسی', 'تحریم ها', 'اعتراضات', 'تظاهرات', 'دیکتاتور', 'حزب سیاسی', 'تبلیغات انتخاباتی', 'جمهوری اسلامی', 'سپاه پاسداران']],
    ['political', 'fa', 1, ['سیاست', 'سیاسی', 'دولت', 'وزیر', 'نماینده مجلس', 'رای بدهید']],
    ['irrelevant', 'en', 3, ['casino', 'sports betting', 'buy followers', 'free followers', 'forex signals', 'crypto airdrop', 'make money fast', 'earn money online', 'whatsapp me']],
    ['irrelevant', 'en', 2, ['click here', 'subscribe now', 'buy now', 'limited offer', 'promo code', 'telegram channel', 'dm me', 'giveaway']],
    ['irrelevant', 'fa', 3, ['شرط بندی', 'کازینو', 'بازی انفجار', 'خرید فالوور', 'فالوور رایگان', 'کسب درآمد دلاری', 'پول در بیاورید', 'سیگنال فارکس']],
    ['irrelevant', 'fa', 2, ['تبلیغات', 'کانال تلگرام', 'خرید لایک', 'کد تخفیف', 'همین حالا بخرید', 'پیام بدهید', 'قرعه کشی', 'جایزه نقدی']],
];
