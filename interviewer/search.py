"""Find the code that belongs to a question, by shared words (BM25). No model is needed.

BM25 ranks a chunk higher when it holds rare words of the query, and stops rewarding repeats.
Identifiers are split first, so "lap timer" finds lapTimer and lap_timer.
"""
import math
import re
from collections import Counter

K1, B = 1.5, 0.75           # the usual BM25 constants; not tuned on our data
STOP = frozenset("a an and are as at be by can did do does for from how i in is it my of on or our so that the this to "
                 "was we were what when which why with you your would".split())


def words(text):
    """Lower-case words; camelCase and snake_case are split, a final plural s is dropped."""
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    found = re.findall(r"[^\W_]+", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in found if w not in STOP]


class Index:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.counts = [Counter(words(c.path + "\n" + c.text)) for c in self.chunks]
        self.sizes = [sum(c.values()) for c in self.counts]
        self.mean = (sum(self.sizes) / len(self.sizes)) if self.sizes else 0
        seen = Counter(w for c in self.counts for w in c)
        n = len(self.chunks)
        self.rare = {w: math.log(1 + (n - d + 0.5) / (d + 0.5)) for w, d in seen.items()}

    def scores(self, query):
        terms = sorted(set(words(query)) & set(self.rare))
        out = []
        for count, size in zip(self.counts, self.sizes):
            length = K1 * (1 - B + B * size / (self.mean or 1))
            out.append(sum(self.rare[t] * count[t] * (K1 + 1) / (count[t] + length) for t in terms if count[t]))
        return out

    def matched(self, query):
        """The most words of the query that one chunk holds."""
        terms = set(words(query))
        return max((len(terms & set(c)) for c in self.counts), default=0)

    def top(self, query, limit):
        """The best chunks with a score above zero, without overlapping ones. Ties keep file order."""
        scores, picked = self.scores(query), []
        for i in sorted(range(len(scores)), key=lambda i: (-scores[i], i)):
            chunk = self.chunks[i]
            if scores[i] <= 0 or len(picked) == limit:
                break
            if not any(p.path == chunk.path and p.start_line <= chunk.end_line and chunk.start_line <= p.end_line
                       for p in picked):
                picked.append(chunk)
        return picked


def fit(files, index, query, budget):
    """What to show the model: (files, False) if all fits in `budget` bytes, else (the best part, True).

    Files are taken whole, best match first. Of a file that is too large, only its best chunks are kept:
    its other lines become None, so every line keeps its real number.
    """
    def cost_of(line):          # None: a line that guard.py has hidden
        return 0 if line is None else len(line[:300].encode("utf-8", "replace")) + 6

    size = {p: sum(map(cost_of, lines)) + len(p) + 20 for p, lines in files.items()}
    if sum(size.values()) <= budget:
        return files, False
    scored = sorted(zip(index.scores(query), index.chunks), key=lambda item: (-item[0], item[1].path, item[1].start_line))
    best = {}
    for score, chunk in scored:
        best.setdefault(chunk.path, score)
    kept, large = {}, budget // 2           # one large file may use half of the room, so other files are still seen
    for path in sorted(files, key=lambda p: (-best.get(p, 0), p)):
        if size[path] <= min(budget, large):
            kept[path] = files[path]
            budget -= size[path]
            continue
        room, lines = min(budget, large), [None] * len(files[path])
        for _, chunk in scored:
            part = range(chunk.start_line - 1, min(chunk.end_line, len(lines)))
            cost = sum(cost_of(files[path][i]) for i in part) if chunk.path == path else 0
            if cost and cost <= room:
                room, budget = room - cost, budget - cost
                for i in part:
                    lines[i] = files[path][i]
        if any(line is not None for line in lines):
            kept[path] = lines
    return kept, True
