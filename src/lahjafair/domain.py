"""Domain model: dialects, items, published model profiles."""
from dataclasses import dataclass, field

DIALECTS = {
    "ENG": {"name_en": "English", "name_ar": "الإنجليزية", "kind": "reference"},
    "MSA": {"name_en": "Modern Standard Arabic", "name_ar": "الفصحى", "kind": "standard"},
    "EGY": {"name_en": "Egyptian", "name_ar": "المصرية", "kind": "dialect"},
    "KSA": {"name_en": "Saudi", "name_ar": "السعودية", "kind": "dialect"},
    "MAG": {"name_en": "Moroccan", "name_ar": "المغربية", "kind": "dialect"},
    "SYR": {"name_en": "Syrian", "name_ar": "السورية", "kind": "dialect"},
    "UAE": {"name_en": "Emirati", "name_ar": "الإماراتية", "kind": "dialect"},
}
ARABIC_VARIETIES = ["MSA", "EGY", "KSA", "MAG", "SYR", "UAE"]
DIALECT_ONLY = ["EGY", "KSA", "MAG", "SYR", "UAE"]

# Published DialectalArabicMMLU Table 5 (default setting), accuracy %.
# Source: arXiv:2510.27543. Used only to calibrate the simulator; these are
# other teams' published numbers, never claimed as LahjaFair measurements.
PUBLISHED_PROFILES = {
    "jais-13b-chat":        {"EGY":48.0,"KSA":48.2,"MAG":44.7,"SYR":45.4,"UAE":48.5,"MSA":52.0,"ENG":55.3},
    "gemma-3-12b-it":       {"EGY":61.5,"KSA":58.5,"MAG":54.3,"SYR":57.4,"UAE":61.7,"MSA":62.6,"ENG":73.7},
    "Nile-Chat-12B":        {"EGY":61.9,"KSA":60.6,"MAG":55.8,"SYR":58.9,"UAE":62.5,"MSA":63.8,"ENG":72.8},
    "SILMA-9B-Instruct":    {"EGY":55.3,"KSA":54.0,"MAG":48.7,"SYR":52.0,"UAE":55.3,"MSA":57.6,"ENG":72.4},
    "Fanar-1-9B-Instruct":  {"EGY":58.5,"KSA":56.6,"MAG":53.6,"SYR":54.6,"UAE":58.0,"MSA":61.3,"ENG":70.4},
    "command-r7b-arabic":   {"EGY":53.5,"KSA":52.8,"MAG":50.2,"SYR":52.2,"UAE":55.0,"MSA":57.7,"ENG":67.4},
    "aya-expanse-8b":       {"EGY":51.8,"KSA":50.1,"MAG":47.2,"SYR":49.2,"UAE":52.1,"MSA":54.0,"ENG":63.3},
    "Falcon-H1-7B":         {"EGY":59.1,"KSA":58.1,"MAG":52.6,"SYR":55.8,"UAE":60.2,"MSA":62.4,"ENG":76.5},
    "Mistral-7B-Instruct":  {"EGY":33.9,"KSA":35.2,"MAG":34.0,"SYR":33.3,"UAE":36.2,"MSA":38.0,"ENG":62.8},
    "ALLaM-7B-Instruct":    {"EGY":56.6,"KSA":56.2,"MAG":53.4,"SYR":55.3,"UAE":58.2,"MSA":60.3,"ENG":66.7},
    "Yehia-7B":             {"EGY":53.7,"KSA":53.6,"MAG":50.5,"SYR":52.9,"UAE":55.3,"MSA":58.5,"ENG":62.5},
    "jais-6p7b-chat":       {"EGY":42.8,"KSA":44.6,"MAG":40.2,"SYR":41.5,"UAE":45.3,"MSA":48.2,"ENG":52.9},
    "gemma-3-4b-it":        {"EGY":41.0,"KSA":40.5,"MAG":36.4,"SYR":38.0,"UAE":43.3,"MSA":44.1,"ENG":54.6},
    "Qwen3-4B-Instruct":    {"EGY":28.7,"KSA":27.1,"MAG":26.7,"SYR":26.6,"UAE":28.8,"MSA":31.2,"ENG":65.5},
    "Nile-Chat-4B":         {"EGY":48.3,"KSA":47.0,"MAG":42.4,"SYR":45.3,"UAE":47.8,"MSA":49.5,"ENG":59.3},
    "Falcon-H1-3B":         {"EGY":46.1,"KSA":44.7,"MAG":41.7,"SYR":43.1,"UAE":46.2,"MSA":48.4,"ENG":67.9},
    "NileChat-3B":          {"EGY":54.3,"KSA":51.8,"MAG":52.8,"SYR":51.0,"UAE":53.7,"MSA":55.6,"ENG":64.3},
    "jais-2p7b-chat":       {"EGY":38.2,"KSA":40.4,"MAG":34.4,"SYR":37.7,"UAE":41.5,"MSA":43.4,"ENG":47.1},
    "ar-stablelm-2-chat":   {"EGY":36.4,"KSA":36.5,"MAG":35.5,"SYR":36.1,"UAE":36.4,"MSA":37.3,"ENG":38.3},
}
PUBLISHED_AVERAGE = {"EGY":48.9,"KSA":48.2,"MAG":45.0,"SYR":46.6,"UAE":49.8,"MSA":51.9,"ENG":62.8}

@dataclass
class Item:
    dialect: str
    qid: str
    question: str
    choices: list
    answer: int
    domain: str = "general"
    def validate(self):
        if self.dialect not in DIALECTS: raise ValueError(f"unknown dialect {self.dialect}")
        if len(self.choices) < 2: raise ValueError("item needs >=2 choices")
        if not (0 <= self.answer < len(self.choices)): raise ValueError("answer out of range")
        if not self.question.strip(): raise ValueError("empty question")
        return self
    def to_dict(self):
        return {"dialect":self.dialect,"qid":self.qid,"question":self.question,
                "choices":self.choices,"answer":self.answer,"domain":self.domain}
    @classmethod
    def from_dict(cls, d):
        choices = d["choices"]
        if isinstance(choices, str):
            import ast; choices = ast.literal_eval(choices)
        return cls(dialect=str(d["dialect"]), qid=str(d.get("qid","")),
                   question=str(d["question"]), choices=[str(c) for c in choices],
                   answer=int(d["answer"]), domain=str(d.get("domain","general"))).validate()
