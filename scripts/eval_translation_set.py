"""Fixed English test set with reference Persian subtitles, written by hand (technical terms, idioms, numbers, inline math,
questions and short fragments). `GLOSSARY` is the rendering the references use, for the glossary-consistency metric."""
from pardeh.services.glossary import Term

GLOSSARY = [
    Term("gradient descent", "گرادیان کاهشی"),
    Term("neural network", "شبکه عصبی"),
    Term("learning rate", "نرخ یادگیری"),
    Term("overfitting", "بیش‌برازش"),
    Term("GPU", keep=True),
    Term("PyTorch", keep=True),
]

# (English, reference Persian)
SET: list[tuple[str, str]] = [
    ("Welcome back to the channel, everyone.", "به کانال خوش برگشتید، دوستان."),
    ("Today we're going to talk about how a neural network actually learns.", "امروز می‌خواهیم درباره‌ی این صحبت کنیم که یک شبکه عصبی در واقع چطور یاد می‌گیرد."),
    ("It sounds complicated, but it really isn't.", "پیچیده به نظر می‌رسد، ولی واقعاً این‌طور نیست."),
    ("The core idea is called gradient descent.", "ایده‌ی اصلی گرادیان کاهشی نام دارد."),
    ("Imagine you're standing on a hill in thick fog.", "تصور کنید در مه غلیظ روی یک تپه ایستاده‌اید."),
    ("You can't see the valley, so you feel the slope under your feet.", "دره را نمی‌بینید، پس شیب زمین زیر پایتان را حس می‌کنید."),
    ("Then you take a small step downhill.", "بعد یک قدم کوچک به سمت پایین برمی‌دارید."),
    ("The size of that step is the learning rate.", "اندازه‌ی آن قدم همان نرخ یادگیری است."),
    ("If it's too big, you overshoot the valley.", "اگر زیاد بزرگ باشد، از دره رد می‌شوید."),
    ("If it's too small, you'll be walking all day.", "اگر زیاد کوچک باشد، تمام روز باید راه بروید."),
    ("So how do we pick a good value?", "پس چطور مقدار مناسبی انتخاب کنیم؟"),
    ("Honestly, it's mostly trial and error.", "راستش بیشتر آزمون و خطاست."),
    ("Let's say the loss is L equals x squared plus 3x.", "فرض کنید تابع زیان L = x² + 3x باشد."),
    ("The derivative is 2x + 3.", "مشتق آن 2x + 3 است."),
    ("At x = 4 the slope is 11.", "در x = 4 شیب برابر 11 است."),
    ("We update x by subtracting the learning rate times the slope.", "x را با کم کردن حاصل‌ضرب نرخ یادگیری در شیب به‌روز می‌کنیم."),
    ("With a learning rate of 0.01, that's a tiny move.", "با نرخ یادگیری 0.01، این حرکت بسیار کوچکی است."),
    ("Now, run it on a GPU and it's about 50 times faster.", "حالا اگر آن را روی GPU اجرا کنید حدود 50 برابر سریع‌تر می‌شود."),
    ("In PyTorch, you call loss.backward() and it does the rest.", "در PyTorch فقط loss.backward() را صدا می‌زنید و بقیه‌ی کارها خودش انجام می‌شود."),
    ("Wait, what about overfitting?", "صبر کنید، بیش‌برازش چه می‌شود؟"),
    ("Great question.", "سؤال عالی‌ای است."),
    ("That's when the model memorizes the training data instead of learning from it.", "وقتی است که مدل به‌جای یادگرفتن از داده‌های آموزشی، آن‌ها را حفظ می‌کند."),
    ("It works great on the data it has seen, and falls flat on anything new.", "روی داده‌هایی که دیده عالی عمل می‌کند و روی هر چیز تازه‌ای شکست می‌خورد."),
    ("That's a recipe for disaster.", "این یک نسخه‌ی تضمینی برای فاجعه است."),
    ("Okay.", "باشه."),
    ("Right?", "درسته؟"),
    ("Here's the thing, though.", "ولی نکته این‌جاست."),
    ("You can't just throw more layers at every problem.", "نمی‌شود برای هر مشکلی فقط لایه‌ی بیشتری اضافه کرد."),
    ("Keep an eye on the validation curve, and stop early when it starts to rise.", "منحنی اعتبارسنجی را زیر نظر داشته باشید و وقتی شروع به بالا رفتن کرد زودتر متوقف کنید."),
    ("That's it for today, and I'll see you in the next one.", "برای امروز همین بود و در ویدیوی بعدی می‌بینمتان."),
]
