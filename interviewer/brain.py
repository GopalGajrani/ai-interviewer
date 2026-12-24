"""The only place that talks to the language model.

    brain = Brain.shared()                      # the model file is named by INTERVIEWER_MODEL
    reply = brain.ask(system, user, schema, order, max_tokens=300, seconds=12)
    if reply is None: ...                       # use the safe default (unverifiable, a template question, ...)

Rules:
- A reply is a dict of the requested shape, or None. ask() never raises, because an exception
  or a missed time limit ends the whole interview.
- Same question, same answer: always the most likely token (temperature 0), and replies are kept in memory.
- The caller redacts personal details first (redact.py) and checks the evidence afterwards (checks.py).
- `system` is our own text. `user` holds resumes, code and answers: untrusted, so it can never
  contain the control tokens that start a new chat turn.

Why our own writing loop: the runtime tests the format rules on every token of the vocabulary at
every step, which made writing 2-3 times slower (eval/claim_bench). We test the most likely token
first and look at the others only if the rules refuse it. The chosen token is the same one.
"""
import hashlib
import json
import os
import sys
import time

CONTEXT_TOKENS = 32768
READ_CHUNK = 512            # the clock is checked after every chunk
FIRST_LOOK = 64             # how many likely tokens to try before testing the whole vocabulary
MODEL_VARIABLE = "INTERVIEWER_MODEL"


def best_allowed(scores, allowed):
    """The highest-scoring token the format rules accept, or None. allowed(ids) -> list of True/False."""
    import numpy as np
    best = int(np.argmax(scores))
    if allowed([best])[0]:
        return best
    order = np.argsort(-scores, kind="stable")      # equal scores: lowest id first, so always the same
    for ids in (order[:FIRST_LOOK], order[FIRST_LOOK:]):
        for token, ok in zip(ids, allowed(ids)):
            if ok:
                return int(token)
    return None


class LocalModel:
    """llama-cpp-python 0.3.25. It uses the runtime's low-level functions, so the version is pinned."""

    def __init__(self, path):
        try:
            import torch  # noqa: F401  loads the CUDA libraries that llama.cpp needs
        except ImportError:
            pass
        import llama_cpp
        if not llama_cpp.llama_supports_gpu_offload():
            raise RuntimeError("llama.cpp was installed without GPU support")
        self.lib = llama_cpp
        self.llm = llama_cpp.Llama(model_path=str(path), n_gpu_layers=-1, n_ctx=CONTEXT_TOKENS,
                                   n_batch=READ_CHUNK, seed=0, verbose=False)
        self.vocab = self.llm._model.vocab
        self.rules = None
        self.name = os.path.basename(str(path))

    def prompt(self, system, user):
        """Qwen3.5 chat format, thinking off. Only our own text may produce control tokens (special=True)."""
        def tokens(text, special):
            return self.llm.tokenize(text.encode("utf-8"), add_bos=False, special=special)
        return (tokens("<|im_start|>system\n%s<|im_end|>\n<|im_start|>user\n" % system, True) + tokens(user, False)
                + tokens("<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n", True))

    def grammar(self, schema, order):
        from llama_cpp.llama_grammar import json_schema_to_gbnf
        return json_schema_to_gbnf(json.dumps(schema), list(order))

    def begin(self, schema, order):
        """Forget the previous question and load the format rules of this one."""
        self.llm.reset()
        self.end()
        self.rules = self.lib.llama_sampler_init_grammar(
            self.vocab, self.grammar(schema, order).encode("utf-8"), b"root")
        if not self.rules:
            raise RuntimeError("the format rules could not be read")

    def end(self):
        if self.rules:
            self.lib.llama_sampler_free(self.rules)
        self.rules = None

    def read(self, tokens):
        self.llm.eval(tokens)

    def next(self):
        """The next token, or None when the reply is complete."""
        import numpy as np
        scores = np.ctypeslib.as_array(self.lib.llama_get_logits_ith(self.llm._ctx.ctx, -1), shape=(self.llm.n_vocab(),))
        token = best_allowed(scores, self._allowed)
        if token is None or self.lib.llama_vocab_is_eog(self.vocab, token):
            return None
        self.lib.llama_sampler_accept(self.rules, token)
        return token

    def _allowed(self, ids):
        import ctypes
        import numpy as np
        rows = np.zeros(len(ids), dtype=[("id", np.int32), ("logit", np.float32), ("p", np.float32)])
        rows["id"] = ids
        array = self.lib.llama_token_data_array(
            data=ctypes.cast(rows.ctypes.data, self.lib.llama_token_data_p), size=len(ids), selected=-1, sorted=False)
        self.lib.llama_sampler_apply(self.rules, ctypes.byref(array))      # refused tokens get minus infinity
        return np.isfinite(rows["logit"]).tolist()

    def text(self, tokens):
        return self.llm.detokenize(tokens).decode("utf-8", errors="replace")


class Brain:
    _shared = None

    def __init__(self, model=None, clock=time.perf_counter):
        self.model = model          # None: every ask() returns None, and the system works without a model
        self.clock = clock
        self.saved = {}             # question -> reply text
        self.calls = []             # one dict per ask: for the latency report and for finding problems

    @classmethod
    def from_env(cls):
        path = os.environ.get(MODEL_VARIABLE)
        if not path:
            return cls()
        try:
            return cls(LocalModel(path))
        except Exception as error:      # a system without a model is still valid, a crash is not
            print("The model could not be loaded: %s" % type(error).__name__, file=sys.stderr)
            return cls()

    @classmethod
    def shared(cls):
        """One model per process: loading takes long, and two copies would not fit on the GPU."""
        if cls._shared is None:
            cls._shared = cls.from_env()
        return cls._shared

    def ask(self, system, user, schema, order, max_tokens, seconds):
        """The model's reply as a dict, or None (see self.calls for the reason)."""
        call = {"outcome": "no model", "seconds": 0.0, "tokens_in": 0, "tokens_out": 0}
        self.calls.append(call)
        if self.model is None:
            return None
        key = hashlib.sha256(json.dumps([self.model.name, system, user, schema, list(order), max_tokens],
                                        ensure_ascii=True).encode("ascii")).hexdigest()
        if key in self.saved:
            call["outcome"] = "saved"
            return json.loads(self.saved[key])
        began = self.clock()
        try:
            call["outcome"], text = self._generate(system, user, schema, order, max_tokens, began + seconds, call)
            reply = json.loads(text) if call["outcome"] == "ok" else None
        except ValueError:
            call["outcome"], reply = "unreadable", None
        except Exception as error:
            call["outcome"], reply = "error: %s" % type(error).__name__, None
        call["seconds"] = round(self.clock() - began, 2)
        if reply is not None:
            self.saved[key] = text
        return reply

    def _generate(self, system, user, schema, order, max_tokens, deadline, call):
        tokens = self.model.prompt(system, user)
        call["tokens_in"] = len(tokens)
        if len(tokens) + max_tokens > CONTEXT_TOKENS:
            return "too long", ""
        try:
            self.model.begin(schema, order)
            for start in range(0, len(tokens), READ_CHUNK):
                if self.clock() >= deadline:
                    return "out of time", ""
                self.model.read(tokens[start:start + READ_CHUNK])
            written = []
            while True:
                token = self.model.next()
                if token is None:
                    return "ok", self.model.text(written)
                if len(written) == max_tokens:
                    return "cut off", ""
                if self.clock() >= deadline:
                    return "out of time", ""
                written.append(token)
                call["tokens_out"] = len(written)
                self.model.read([token])
        finally:
            self.model.end()
