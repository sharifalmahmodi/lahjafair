"""Model adapters: built-in baselines, recorded predictions, HTTP endpoint."""
import json, math, collections, urllib.request
from .text import tokens, char_ngrams

class LongestChoice:
    name = "longest-choice"
    def predict(self, items):
        return [max(range(len(it.choices)), key=lambda i: len(it.choices[i])) for it in items]

class FirstChoice:
    name = "first-choice"
    def predict(self, items): return [0]*len(items)

class KeywordOverlap:
    """TF-IDF question/choice overlap answerer (weak baseline, printed as such).
    adapted=True folds Arabic orthography (alef/ya/ta-marbuta, diacritics)."""
    def __init__(self, adapted=True):
        self.adapted = adapted
        self.name = "keyword-overlap-adapted" if adapted else "keyword-overlap-plain"
    def predict(self, items):
        df = collections.Counter()
        for it in items:
            for t in set(tokens(it.question+" "+" ".join(it.choices), self.adapted)): df[t] += 1
        n = len(items)
        idf = {t: math.log((n+1)/(c+1))+1 for t, c in df.items()}
        preds = []
        for it in items:
            q = set(tokens(it.question, self.adapted))
            scores = []
            for ch in it.choices:
                ct = set(tokens(ch, self.adapted))
                scores.append(sum(idf.get(t,1.0) for t in ct & q)/math.sqrt(len(ct)+1))
            preds.append(max(range(len(scores)), key=lambda i: scores[i]))
        return preds

class PredictionIdentityError(ValueError):
    """A recorded-prediction key cannot be matched to exactly one item."""

def prediction_key(item):
    """Canonical recorded-prediction key: ``domain|qid|dialect``.

    qid alone does not identify an item: in DialectalArabicMMLU the same
    qid recurs across domains (100 qids x 32 domains), so the pre-0.3.0
    ``qid|dialect`` key silently overwrote predictions for other domains.
    """
    return f"{item.domain}|{item.qid}|{item.dialect}"

class RecordedPredictions:
    """Predictions produced elsewhere (any LLM), keyed by prediction_key().

    Legacy ``qid|dialect`` and bare-``qid`` keys are accepted only when they
    match exactly one item in the set being scored; an ambiguous legacy key
    is refused rather than guessed. Missing predictions are refused by
    default (they used to default silently to choice 0); pass
    ``allow_missing=True`` to opt into that default explicitly, in which
    case ``self.missing`` counts them. Values must be integer choice
    indices inside the item's choice range.
    """
    def __init__(self, mapping, name="recorded", allow_missing=False):
        self.mapping, self.name = mapping, name
        self.allow_missing = allow_missing
        self.missing = 0
        self.key_forms = {"canonical": 0, "legacy_qid_dialect": 0,
                          "legacy_qid": 0, "missing": 0}
    def _value(self, key, item):
        v = self.mapping[key]
        if isinstance(v, bool) or not isinstance(v, int):
            raise PredictionIdentityError(
                f"prediction for {key!r} is {v!r}, not an integer choice index")
        if not 0 <= v < len(item.choices):
            raise PredictionIdentityError(
                f"prediction for {key!r} is {v}, outside 0..{len(item.choices)-1}")
        return v
    def predict(self, items):
        legacy, bare = {}, {}
        for it in items:
            legacy.setdefault(f"{it.qid}|{it.dialect}", set()).add(prediction_key(it))
            bare.setdefault(it.qid, set()).add(prediction_key(it))
        preds, missing_keys = [], []
        self.key_forms = {"canonical": 0, "legacy_qid_dialect": 0,
                          "legacy_qid": 0, "missing": 0}
        for it in items:
            key = prediction_key(it)
            if key in self.mapping:
                preds.append(self._value(key, it)); self.key_forms["canonical"] += 1
                continue
            matched = False
            for form, cand, table in (
                    ("legacy_qid_dialect", f"{it.qid}|{it.dialect}", legacy),
                    ("legacy_qid", it.qid, bare)):
                if cand in self.mapping:
                    n = len(table[cand])
                    if n > 1:
                        raise PredictionIdentityError(
                            f"legacy prediction key {cand!r} matches {n} different "
                            f"items (qid repeats across domains/dialects); use "
                            f"canonical domain|qid|dialect keys, e.g. {key!r}")
                    preds.append(self._value(cand, it)); self.key_forms[form] += 1
                    matched = True
                    break
            if not matched:
                missing_keys.append(key); preds.append(0)
                self.key_forms["missing"] += 1
        self.missing = len(missing_keys)
        if missing_keys and not self.allow_missing:
            raise PredictionIdentityError(
                f"{len(missing_keys)} of {len(items)} items have no recorded "
                f"prediction (first: {missing_keys[:5]}); refusing to default "
                f"them to choice 0 — supply canonical domain|qid|dialect keys "
                f"or pass allow_missing=True / --allow-missing-predictions")
        return preds

class HTTPEndpoint:
    """OpenAI-compatible chat endpoint adapter. The API key is read from the
    environment by the caller and never stored by LahjaFair."""
    def __init__(self, base_url, model, api_key=None, timeout=60):
        self.base_url = base_url.rstrip("/"); self.model = model
        self.api_key = api_key; self.timeout = timeout
        self.name = f"http:{model}"
    def _ask(self, item):
        letters = "ABCD"
        prompt = item.question + "\n" + "\n".join(
            f"{letters[i]}. {c}" for i, c in enumerate(item.choices)) + \
            "\nAnswer with a single letter only."
        body = json.dumps({"model": self.model, "temperature": 0,
                           "messages": [{"role":"user","content":prompt}]}).encode()
        req = urllib.request.Request(self.base_url+"/chat/completions", data=body,
                                     headers={"Content-Type":"application/json",
                                              **({"Authorization":f"Bearer {self.api_key}"} if self.api_key else {})})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            data = json.load(r)
        text = data["choices"][0]["message"]["content"].strip().upper()
        for ch in text:
            if ch in letters[:len(item.choices)]: return letters.index(ch)
        return 0
    def predict(self, items): return [self._ask(it) for it in items]

ADAPTERS = {"longest": LongestChoice, "first": FirstChoice,
            "keyword": lambda: KeywordOverlap(True),
            "keyword-plain": lambda: KeywordOverlap(False)}
