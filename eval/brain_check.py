"""GPU check of interviewer/brain.py: is our faster writing loop really faster, and is its output identical?

    python3 eval/brain_check.py MODEL.gguf

Three real claim-checking prompts (tuning claims). For each: the runtime's own loop, then ours.
Also checks that a short time limit is respected.
"""
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "claim_bench"))
import bench  # noqa: E402
from interviewer.brain import Brain, LocalModel  # noqa: E402

MAX_TOKENS = 1500


def main(path):
    model = LocalModel(path)
    from llama_cpp.llama_grammar import LlamaGrammar
    setup = bench.VERSIONS[bench.LATEST]
    tuning = [c for c in bench.read_claims() if c["id"] in bench.tuning_ids()]
    same = True
    with tempfile.TemporaryDirectory() as tmp:
        for (candidate, repo, _), claims in list(bench.groups(tuning).items())[:3]:
            files, terms = bench.load_repo(candidate, repo, tmp)
            built = bench.build_prompt(bench.shown_files(files, setup), claims, terms, setup)
            user = built.split("<|im_start|>user\n", 1)[1].rsplit("<|im_end|>\n<|im_start|>assistant", 1)[0]
            schema, order = bench.schema(len(claims), setup), bench.key_order(len(claims), setup)

            tokens, first, pieces, text = model.prompt(setup.system, user), None, 0, ""
            model.llm.reset()
            began = time.perf_counter()
            grammar = LlamaGrammar.from_string(model.grammar(schema, order), verbose=False)
            for part in model.llm.create_completion(tokens, max_tokens=MAX_TOKENS, temperature=0.0, seed=0,
                                                    grammar=grammar, stream=True):
                first = first or time.perf_counter()
                pieces += 1
                text += part["choices"][0]["text"]
            ended = time.perf_counter()

            brain = Brain(model)
            reply = brain.ask(setup.system, user, schema, order, MAX_TOKENS, 600)
            call = brain.calls[0]
            equal = reply == json.loads(text)
            same = same and equal
            print("%-12s read %5d tokens | runtime %5.1f s (writes %4.1f/s) | ours %5.1f s, %d tokens, %s | identical: %s" % (
                repo, len(tokens), ended - began, (pieces - 1) / (ended - first), call["seconds"], call["tokens_out"],
                call["outcome"], equal), flush=True)
    brain = Brain(model)
    brain.ask(setup.system, user, schema, order, MAX_TOKENS, 3)
    print("3 s limit: %s after %.1f s" % (brain.calls[0]["outcome"], brain.calls[0]["seconds"]))
    print("RESULT:", "identical output" if same else "OUTPUT DIFFERS")


if __name__ == "__main__":
    main(sys.argv[1])
