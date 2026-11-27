"""의존성 없는 BM25(Okapi) 키워드 검색 (영어 논문용)."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Iterable

_TOKEN = re.compile(r"[a-z][a-z\-]+")
_STOP = set(
    """a an the and or of to in on for with by from as at is are was were be been being this that these those it its
    we our they their them he she his her you your i not no but if then than so such can could may might will would
    should do does did done have has had also more most less very into about over under between among within without
    which who whom whose what when where why how all any each both either neither other some many much one two three
    et al study studies result results using used use however therefore thus""".split()
)


def _stem(word: str) -> str:
    for suffix in ("ations", "ation", "ingly", "ings", "ing", "edly", "ies", "ied", "ers", "er", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)] + ("y" if suffix in ("ies", "ied") else "")
    return word


def tokenize(text: str) -> list[str]:
    return [_stem(t.strip("-")) for t in _TOKEN.findall(text.lower()) if t not in _STOP and len(t) > 2]


class BM25:
    def __init__(self, docs: Iterable[str], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1, self.b = k1, b
        self.doc_tfs = [Counter(tokenize(d)) for d in docs]
        self.doc_lens = [sum(tf.values()) for tf in self.doc_tfs]
        self.avgdl = sum(self.doc_lens) / max(1, len(self.doc_lens))
        df: Counter[str] = Counter()
        for tf in self.doc_tfs:
            df.update(tf.keys())
        n = len(self.doc_tfs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: str) -> list[float]:
        terms = tokenize(query)
        out = []
        for tf, dl in zip(self.doc_tfs, self.doc_lens):
            s = 0.0
            for t in terms:
                f = tf.get(t)
                if f:
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
            out.append(s)
        return out
