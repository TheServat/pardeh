import pytest

from pardeh.domain.persian import ZWNJ, normalize

Z = ZWNJ


def test_arabic_letters_become_persian():
    assert normalize("كتاب علي") == "کتاب علی"
    assert normalize("مصطفى") == "مصطفی"
    assert normalize("سلــام") == "سلام"  # tatweel removed


def test_mi_prefix_gets_half_space():
    assert normalize("او می رود و نمی داند") == f"او می{Z}رود و نمی{Z}داند"
    assert normalize(f"می{Z}رود") == f"می{Z}رود"
    assert normalize("می") == "می"  # alone: untouched
    assert normalize("چای می") == "چای می"


def test_suffixes_get_half_space():
    assert normalize("کتاب ها و خانه های بزرگ تر") == f"کتاب{Z}ها و خانه{Z}های بزرگ{Z}تر"
    assert normalize("بهترین ها") == f"بهترین{Z}ها"
    assert normalize("ترین") == "ترین"
    assert normalize("خانه ای") == f"خانه{Z}ای"
    assert normalize("خانه ی من") == f"خانه{Z}ی من"
    assert normalize("ای خدا") == "ای خدا"  # vocative is not a suffix


def test_compounds():
    assert normalize("نرم افزار و سخت افزار") == f"نرم{Z}افزار و سخت{Z}افزار"
    assert normalize("برنامه نویسی") == f"برنامه{Z}نویسی"
    assert normalize("پیش فرض") == f"پیش{Z}فرض"


def test_persian_punctuation_and_spacing():
    assert normalize("سلام , دنیا ; چطوری ?") == "سلام، دنیا؛ چطوری؟"
    assert normalize("سلام،دنیا") == "سلام، دنیا"
    assert normalize("چرا؟نمی دانم") == f"چرا؟ نمی{Z}دانم"
    assert normalize("خوب   است   .") == "خوب است."
    assert normalize("( سلام )") == "(سلام)"
    assert normalize("یک\n  دو  \n سه") == "یک\nدو\nسه"


def test_quotes_become_guillemets():
    assert normalize('او گفت "سلام" و رفت') == "او گفت «سلام» و رفت"
    assert normalize("او گفت “سلام”") == "او گفت «سلام»"
    assert normalize('یک " دو') == 'یک " دو'  # unbalanced stays


def test_no_persian_letters_means_no_persian_punctuation():
    assert normalize("Hello , world ?") == "Hello, world?"
    assert normalize('He said "hi"') == 'He said "hi"'


def test_digits_are_kept_by_default_and_configurable():
    assert normalize("در 2024 و ۱۲۳ و ٤٥٦") == "در 2024 و ۱۲۳ و ٤٥٦"
    assert normalize("در 2024 و 3.5 و 10,000", digits="persian") == "در ۲۰۲۴ و ۳٫۵ و ۱۰٬۰۰۰"
    assert normalize("در ۲۰۲۴ و ٤٥٦", digits="latin") == "در 2024 و 456"


def test_numbers_with_commas_keep_their_separators():
    assert normalize("قیمت 10,000 تومان, نه کمتر") == "قیمت 10,000 تومان، نه کمتر"


@pytest.mark.parametrize("run", ["Python", "machine learning", "x^2 + 3x = 7", "f(x) = a*b", "node.js", "state-of-the-art",
                                 "`for i in range(3):`", "https://example.com/a?b=1,2", "user@example.com", "iPhone 15 Pro", "GPT-4", "$E = mc^2$"])
def test_ltr_runs_are_untouched(run):
    out = normalize(f"او از {run} استفاده می کند , و ?")
    assert run in out
    assert out == f"او از {run} استفاده می{Z}کند، و؟"


def test_code_with_arabic_looking_and_spaces_is_kept_verbatim():
    code = "`print( 'ي' ,  1 )`"
    assert code in normalize(f"دستور {code} را بزن")


def test_space_before_punctuation_after_ltr_run():
    assert normalize("از Python .") == "از Python."
    assert normalize("از Python , و Java") == "از Python، و Java"
    assert normalize("از .NET استفاده کن") == "از .NET استفاده کن"


def test_sentence_final_dot_after_latin_is_not_part_of_the_run():
    assert normalize("من Python را دوست دارم و ایشان Java.") == "من Python را دوست دارم و ایشان Java."


def test_idempotent():
    samples = ["كتاب ها می روند , و 'x' ? نرم افزار", "از Python , و `a  b` ?", "او گفت \"سلام\"  ", "10,000 و x^2 = 4"]
    for s in samples:
        once = normalize(s)
        assert normalize(once) == once
        for mode in ("keep", "persian", "latin"):
            o = normalize(s, digits=mode)
            assert normalize(o, digits=mode) == o


def test_edge_cases():
    assert normalize("") == ""
    assert normalize("   ") == ""
    assert normalize("…") == "…"
    assert normalize(f"{Z}سلام{Z}") == "سلام"
    assert normalize(f"سلام{Z}{Z}دنیا") == f"سلام{Z}دنیا"
    assert normalize(" سلام") == "سلام"  # the private mask char never leaks


def test_wild_inputs_never_raise_and_keep_order_of_ltr_runs():
    out = normalize("Alpha و Beta , Gamma ? Delta")
    assert out.index("Alpha") < out.index("Beta") < out.index("Gamma") < out.index("Delta")
