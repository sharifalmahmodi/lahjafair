"""Arabic text normalisation and lexical-overlap measurement."""
import re, collections

_DIACRITICS = re.compile(r"[\u064b-\u0652\u0640]")
_FOLD = str.maketrans("إأآٱىةؤئ", "اااايهوي")
_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)

def normalize_arabic(s, fold=True):
    s = _DIACRITICS.sub("", s.lower())
    if fold: s = s.translate(_FOLD)
    return " ".join(s.split())

def tokens(s, fold=True):
    return _TOKEN.findall(normalize_arabic(s, fold))

def char_ngrams(s, ns=(3,4,5), fold=True):
    s = " " + normalize_arabic(s, fold) + " "
    out = collections.Counter()
    for n in ns:
        for i in range(len(s)-n+1): out[s[i:i+n]] += 1
    return out

def vocabulary(items, fold=True):
    v = set()
    for it in items: v.update(tokens(it.question + " " + " ".join(it.choices), fold))
    return v

def lexical_overlap(items_by_dialect, reference="MSA"):
    """Jaccard vocabulary overlap of each variety with the reference."""
    vocabs = {d: vocabulary(items) for d, items in items_by_dialect.items()}
    ref = vocabs.get(reference, set())
    out = {}
    for d, v in vocabs.items():
        union = len(v | ref)
        out[d] = {"vocab": len(v), "jaccard_vs_ref": round(len(v & ref)/union, 4) if union else 0.0,
                  "shared_share": round(len(v & ref)/len(v), 4) if v else 0.0}
    return out
