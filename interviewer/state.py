"""The interview's memory: evidence, findings, slots and state (design: docs/INTERVIEW_CONTROLLER.md).

Slice 1: evidence_id. Every later rule counts evidence (e.g. "1 strong answer, or 2 independent
weak ones"), so one fact must always get one ID:
- the same fact -> the same ID, whatever the key order or the spaces inside a quote;
- a different fact -> a different ID;
- the same input -> the same ID in every run (no counters, no random numbers).
"""

import hashlib
import json

ID_HASH_CHARS = 12   # 12 hex chars = 48 bits: a clash between two facts is about 1 in 10^14 for one pair


def _normalise(ref):
    """A copy of ref in which only the parts that define the fact are kept as they are.

    Quotes: the harness ignores differences in spaces and line breaks, so we collapse
    every run of whitespace to one space and trim the ends.
    """
    clean = dict(ref)
    if isinstance(clean.get("quote"), str):
        clean["quote"] = " ".join(clean["quote"].split())
    return clean


def evidence_id(ref):
    """A short, stable ID for one evidence object, e.g. "code:8b20e4c1a9f3".

    The ID is the evidence type plus a hash of the whole normalised object, written
    in one fixed form (keys sorted), so equal facts always give equal text to hash.
    """
    canonical = json.dumps(_normalise(ref), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:ID_HASH_CHARS]
    return "%s:%s" % (ref.get("type", "unknown"), digest)
