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

class RecordedPredictions:
    """Predictions produced elsewhere (any LLM) imported as {qid|dialect: idx}."""
    def __init__(self, mapping, name="recorded"):
        self.mapping, self.name = mapping, name
    def predict(self, items):
        preds, missing = [], 0
        for it in items:
            key = f"{it.qid}|{it.dialect}"
            if key in self.mapping: preds.append(int(self.mapping[key]))
            elif it.qid in self.mapping: preds.append(int(self.mapping[it.qid]))
            else: preds.append(0); missing += 1
        self.missing = missing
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
