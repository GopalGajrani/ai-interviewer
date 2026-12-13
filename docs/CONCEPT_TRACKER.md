# Concept tracker (M2 onwards)

Every AI concept this project uses, and only those. Claude keeps this file; the student's own notes go in
`LEARNING_LOG.md` and `EXPERIMENTS.md`.

**Mastered** = all three, checked by a `/quiz`:
- **Explain:** about 2 minutes, one concrete example, no notes.
- **Experiment:** ran it in the notebook and can quote the real numbers.
- **Interview:** answers 2–3 industry questions, including a trade-off or "what breaks if…".

Already met in M1 (10 Dec Colab experiment): embeddings basics, cosine similarity, WordPiece, topic ≠ truth.

| # | Concept | Piece | Where it shows up in our system | Explain | Experiment | Interview |
|---|---------|-------|---------------------------------|:-:|:-:|:-:|
| 1 | Tokenization (BPE vs WordPiece), token counts | 1 | repo size in tokens, context budget | ⬜ | ✅ 12 Dec | ⬜ |
| 2 | Transformer in one picture (embeddings → attention Q/K/V → logits) | 1 | what the model does with our prompt | ⬜ | ⬜ | ⬜ |
| 3 | Softmax and sampling: greedy, temperature, top-p | 1 | temperature 0 for same-input-same-output | ⬜ | ⬜ | ⬜ |
| 4 | Context window and KV cache | 1 | whole repo in context or not | ⬜ | ⬜ | ⬜ |
| 5 | Base vs instruction-tuned, chat templates, system prompts | 1 | how `brain.py` builds a prompt | ⬜ | ⬜ | ⬜ |
| 6 | Hallucination, and why | 1 | why Python checks every citation | ⬜ | ⬜ | ⬜ |
| 7 | Structured output (JSON schema, constrained decoding) | 1 | replies Python can validate | ⬜ | ⬜ | ⬜ |
| 8 | Number formats and quantisation (fp16, bf16, int8, int4; GPTQ / AWQ / GGUF) | 1 | which model file fits a T4 | ⬜ | ⬜ | ⬜ |
| 9 | Inference runtimes (transformers, llama.cpp, vLLM); prefill vs decode | 1 | how the notebook runs the model | ⬜ | ⬜ | ⬜ |
| 10 | VRAM = weights + KV cache + activations; T4 limits (no bf16); batching | 1 | fitting in 16 GB, speed | ⬜ | ⬜ | ⬜ |
| 11 | Engineering for LLM code: fakes in tests, caching, timeouts, fallbacks, pinning | 1 | `brain.py` and its tests | ⬜ | ⬜ | ⬜ |
| 12 | Embeddings in depth: bi- vs cross-encoder, pooling, thresholds, reranking | 2 | `job_fit` contender | ⬜ | ⬜ | ⬜ |
| 13 | Evaluation metrics: confusion matrix, precision, recall, F1, error analysis | 2 | `job_fit` benchmark score | ⬜ | ⬜ | ⬜ |
| 14 | Experimental design: baseline, one variable, tune/test split, leakage | 2 | `job_fit` benchmark setup | ⬜ | ⬜ | ⬜ |
| 15 | Retrieval: chunking, BM25 vs dense vs hybrid, top-k | 3 | big repos that don't fit | ⬜ | ⬜ | ⬜ |
| 16 | Long context vs retrieval, "lost in the middle" | 3 | whole-repo strategy | ⬜ | ⬜ | ⬜ |
| 17 | Grounding and citation checking | 3 | `checks.py` | ⬜ | ⬜ | ⬜ |
| 18 | Prompt injection (direct and indirect), separating data from instructions | 3 | repo text, candidate answers | ⬜ | ⬜ | ⬜ |
| 19 | Output validation, least privilege, PII redaction | 3 | redaction before every LLM call | ⬜ | ⬜ | ⬜ |
| 20 | Agent state outside the model, state machines, stopping rules | 4 | `suggest` / `record` loop, AI-only stop | ⬜ | ⬜ | ⬜ |
| 21 | Tool / function calling, planning loops | 4 | choosing the next question | ⬜ | ⬜ | ⬜ |
| 22 | LLM-as-judge and its biases (length, fluency, position); rubrics | 4 | judging answers fairly | ⬜ | ⬜ | ⬜ |
| 23 | Determinism and regression testing of LLM systems | 5 | same inputs → same report | ⬜ | ⬜ | ⬜ |
| 24 | Latency profiling on a T4 | 5 | 10 min / 20 s limits | ⬜ | ⬜ | ⬜ |
