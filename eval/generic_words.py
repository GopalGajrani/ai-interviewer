"""Build the list of words that say nothing about one particular project.

    python3 eval/generic_words.py LAB_RUN/personas

A word that simulated candidates used about 3 or more different sample candidates is generic ("file", "check", "format").
interview.code_details() ignores these words. Two files are written:
- interviewer/generic_words.txt: from all samples. This is what the system uses.
- eval/generic_words_without.json: for each sample, the list made WITHOUT that sample. The lab uses these, so a sample is
  never tested with a list that has seen its own answers.
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from interviewer.search import words        # noqa: E402

CANDIDATES_NEEDED = 3


def generic(said, leave_out=None):
    count = Counter(w for name, found in said.items() if name != leave_out for w in found)
    return sorted(w for w, n in count.items() if n >= CANDIDATES_NEEDED)


def main(folder):
    said = defaultdict(set)
    for path in sorted(Path(folder).glob("*/persona.json")):
        run = json.loads(path.read_text(encoding="utf-8"))
        for turn in run["turns"]:
            said[run["candidate"]] |= set(words(turn["answer"] or ""))
    (ROOT / "interviewer/generic_words.txt").write_text("\n".join(generic(said)) + "\n", encoding="utf-8", newline="\n")
    (ROOT / "eval/generic_words_without.json").write_text(
        json.dumps({name: generic(said, name) for name in sorted(said)}), encoding="utf-8", newline="\n")
    print("%d generic words from %d candidates" % (len(generic(said)), len(said)))


if __name__ == "__main__":
    main(sys.argv[1])
