"""Everything we measure on a GPU, in one command. Uses two T4s at once when the machine has them.

    INTERVIEWER_MODEL=4b.gguf PERSONA_MODEL=9b.gguf python3 eval/gpu_lab.py OUT [--minutes 90]

1. eval/screen_bench.py: false denials and missed steering on labelled answers (a minute or two, so a mistake shows early).
2. eval/interviewer_run.py: every sample through the real harness, twice for the first one (same brief?).
3. eval/personas.py: simulated candidates with known right verdicts.
4. eval/persona_score.py: the numbers.
"""
import argparse
import os
import resource
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPLIT = (["candidate_01", "candidate_05", "candidate_02"], ["candidate_03", "candidate_04", "candidate_06"])
SHOWN = ("SUMMARY", "RESULT", "RUN ", "STOPPED", "FAILED", "SKIPPED", "WARNING", "Traceback", "The model", "GUARD")


def gpus():
    listed = subprocess.run(["nvidia-smi", "--query-gpu=index", "--format=csv,noheader"], capture_output=True, text=True)
    return listed.stdout.split() or ["0"]


def watch_memory(peak, stop):
    """Highest memory use seen on each GPU, in MB."""
    while not stop.wait(2):
        seen = subprocess.run(["nvidia-smi", "--query-gpu=index,memory.used", "--format=csv,noheader,nounits"],
                              capture_output=True, text=True).stdout
        for line in seen.splitlines():
            index, used = line.split(",")
            peak[index] = max(peak.get(index, 0), int(used))


def run(command, gpu, log):
    """Run one of our scripts on one GPU. Its full output goes to a log file, the important lines to the screen."""
    with open(log, "a", encoding="utf-8") as f:
        child = subprocess.Popen([sys.executable, "-u", *map(str, command)], cwd=ROOT, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, env=dict(os.environ, CUDA_VISIBLE_DEVICES=gpu))
        for line in child.stdout:
            f.write(line)
            f.flush()
            if line.startswith(SHOWN):
                print("[gpu %s] %s" % (gpu, line.rstrip()[:400]), flush=True)
        return child.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--minutes", type=float, default=90)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    found, end = gpus(), time.monotonic() + 60 * args.minutes
    peak, stop = {}, threading.Event()
    watcher = threading.Thread(target=watch_memory, args=(peak, stop), daemon=True)

    def personas(gpu, candidates):
        left = (end - time.monotonic()) / 60
        code = run(["eval/personas.py", args.out / "personas", "--minutes", "%.1f" % left, "--candidates", *candidates],
                   gpu, args.out / ("personas-%s.txt" % gpu))
        print("[gpu %s] personas ended with exit code %d" % (gpu, code), flush=True)

    second = threading.Thread(target=personas, args=(found[1], SPLIT[1])) if len(found) > 1 else None
    if second:
        second.start()
    watcher.start()
    run(["eval/screen_bench.py", args.out / "screen_bench.json"], found[0], args.out / "screen_bench.txt")
    code = run(["eval/interviewer_run.py", args.out / "samples"], found[0], args.out / "samples.txt")
    alone = peak.get(found[0])
    ram = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024      # largest child process so far, model file pages included
    print("SAMPLES exit code %d | highest GPU memory with only the interviewer: %s MB | highest RAM: %d MB" % (code, alone, ram), flush=True)
    personas(found[0], SPLIT[0] if second else SPLIT[0] + SPLIT[1])
    if second:
        second.join()
    stop.set()
    (args.out / "memory.txt").write_text("interviewer alone: %s MB\nRAM of the interviewer: %d MB\npeak per GPU: %s\n" % (alone, ram, peak), encoding="utf-8")
    subprocess.run([sys.executable, "eval/persona_score.py", str(args.out / "personas")], cwd=ROOT)


if __name__ == "__main__":
    main()
