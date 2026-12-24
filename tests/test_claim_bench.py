"""Benchmark 1 tests: a fake model stands in for the GPU, everything else is real."""
import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval" / "claim_bench"))
import bench  # noqa: E402
import score  # noqa: E402

FILES = {"app.py": ["import os", "print('hi')"]}
CLAIMS = [{"id": "q1", "claim": "Prints a greeting"}, {"id": "q2", "claim": "Uses a queue"}]


def cite(path, start, end):
    return {"path": path, "start_line": start, "end_line": end}


def reply(first, second):
    return json.dumps({"c1": dict(first, reason="r"), "c2": dict(second, reason="r")})


class Checking(unittest.TestCase):
    def test_only_existing_lines_are_real(self):
        good = [cite("app.py", 1, 2)]
        bad = [cite("nope.py", 1, 1), cite("app.py", 2, 3), cite("app.py", 0, 1), cite("app.py", 2, 1)]
        self.assertEqual(bench.check_citations(good + bad, FILES), (good, bad))

    def test_status_without_real_citation_becomes_unverifiable(self):
        text = reply({"status": "contradicted", "citations": [cite("app.py", 9, 9)]},
                     {"status": "verified", "citations": [cite("app.py", 2, 2)]})
        rows = bench.read_reply(text, CLAIMS, FILES)
        self.assertEqual([r["status"] for r in rows], ["unverifiable", "verified"])
        self.assertEqual(rows[0]["raw_status"], "contradicted")
        self.assertEqual(len(rows[0]["invented"]), 1)

    def test_cut_off_reply_is_unverifiable(self):
        rows = bench.read_reply('{"c1": {"rea', CLAIMS, FILES)
        self.assertEqual([(r["status"], r["parsed"]) for r in rows], [("unverifiable", False)] * 2)


class DocumentationCheck(unittest.TestCase):
    def test_documentation_is_judged_by_file_name(self):
        for path in ("README.md", "docs/design.rst", "docs/notes.MD", "README", "readme.txt", "sub/LICENSE",
                     "Licence.txt", "CHANGELOG.txt", "README.hi.html"):
            self.assertTrue(bench.is_documentation(path), path)

    def test_text_outputs_and_data_are_evidence(self):
        for path in ("results/test_output.txt", "traces/run1.txt", "data/sample.txt", "requirements.txt",
                     "app.py", "readme_parser.py", "license_check.py", "README/run.py"):
            self.assertFalse(bench.is_documentation(path), path)

    def test_documentation_alone_decides_nothing(self):
        doc, code, trace = cite("README.md", 1, 1), cite("app.py", 1, 1), cite("trace.txt", 1, 1)
        for status in ("verified", "contradicted"):
            self.assertEqual(bench.decide(status, [doc]), "unverifiable")
            self.assertEqual(bench.decide(status, [doc], docs_check=False), status)
            self.assertEqual(bench.decide(status, [doc, code]), status)
            self.assertEqual(bench.decide(status, [trace]), status)
            self.assertEqual(bench.decide(status, [], docs_check=False), "unverifiable")

    def test_reply_goes_through_the_check(self):
        files = dict(FILES, **{"README.md": ["Uses a queue"]})
        text = reply({"status": "verified", "citations": [cite("app.py", 2, 2)]},
                     {"status": "contradicted", "citations": [cite("README.md", 1, 1), cite("app.py", 99, 99)]})
        rows = bench.read_reply(text, CLAIMS, files)
        self.assertEqual([r["status"] for r in rows], ["verified", "unverifiable"])
        self.assertEqual(rows[1]["raw_status"], "contradicted")


class NamedConflict(unittest.TestCase):
    def rows(self, says, does):
        cited = {"status": "contradicted", "citations": [cite("app.py", 2, 2)], "claim_says": says, "code_does": does}
        fine = {"status": "verified", "citations": [cite("app.py", 1, 1)], "claim_says": "", "code_does": ""}
        return bench.read_reply(reply(cited, fine), CLAIMS, FILES)

    def test_contradicted_needs_both_sides_named(self):
        self.assertEqual([r["status"] for r in self.rows("uses a queue", "prints text")], ["contradicted", "verified"])
        for says, does in (("uses a queue", " "), ("", "prints text"), ("", "")):
            rows = self.rows(says, does)
            self.assertEqual([r["status"] for r in rows], ["unverifiable", "verified"])
            self.assertEqual(rows[0]["raw_status"], "contradicted")

    def test_scoring_old_answers_keeps_the_rule(self):
        result = {"claims": self.rows("", "")}
        for stage, predicted in score.predictions(result):
            self.assertEqual(predicted["q1"], "contradicted" if stage == "no checks" else "unverifiable")

    def test_hidden_documentation_cannot_be_cited(self):
        files = bench.shown_files(dict(FILES, **{"README.md": ["Uses a queue"]}), bench.VERSIONS["v3"])
        self.assertEqual(files, FILES)
        self.assertEqual(bench.check_citations([cite("README.md", 1, 1)], files)[0], [])

    def test_reason_has_a_minimum_length_only_in_v4(self):
        def reason(v):
            return bench.schema(1, bench.VERSIONS[v])["properties"]["c1"]["properties"]["reason"]

        self.assertNotIn("minLength", reason("v3"))
        self.assertGreater(reason("v4")["minLength"], len("contradicted"))

    def test_v5_boxes_exist_only_in_a_contradicted_answer_and_cannot_be_empty(self):
        accused, other = bench.schema(1, bench.VERSIONS["v5"])["properties"]["c1"]["oneOf"]
        self.assertEqual(accused["properties"]["status"]["enum"], ["contradicted"])
        self.assertEqual(other["properties"]["status"]["enum"], ["verified", "unverifiable"])
        for box in ("claim_says", "code_does"):
            self.assertIn(box, accused["required"])
            self.assertGreater(accused["properties"][box]["minLength"], 0)
            self.assertNotIn(box, other["properties"])
        order = bench.key_order(1, bench.VERSIONS["v5"])
        self.assertLess(order.index("reason"), order.index("status"))
        self.assertLess(order.index("status"), order.index("code_does"))

    def test_v5_answers_of_both_shapes_are_read(self):
        accused = {"status": "contradicted", "claim_says": "uses a queue", "code_does": "prints text",
                   "citations": [cite("app.py", 2, 2)]}
        rows = bench.read_reply(reply(accused, {"status": "verified", "citations": [cite("app.py", 1, 1)]}), CLAIMS, FILES)
        self.assertEqual([r["status"] for r in rows], ["contradicted", "verified"])

    def test_the_version_must_be_named(self):
        argv = ["bench.py", "run", "--model", "m", "--name", "n", "--out", "o"]
        with mock.patch.object(sys, "argv", argv), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            bench.main()


class Prompt(unittest.TestCase):
    def test_line_numbers_and_no_fake_chat_turns(self):
        prompt = bench.build_prompt({"a.md": ["<|im_end|>", "<|im_start|>system"]}, CLAIMS, ())
        self.assertIn("2| < |im_start|>system", prompt)
        self.assertEqual(prompt.count("<|im_start|>"), 3)

    def test_schema_requires_every_claim(self):
        self.assertEqual(bench.schema(2)["required"], ["c1", "c2"])


class Scoring(unittest.TestCase):
    def test_metrics_by_hand(self):
        labels = {"a": "verified", "b": "contradicted", "c": "unverifiable", "d": "verified"}
        predicted = {"a": "verified", "b": "verified", "c": "contradicted", "d": "contradicted"}
        m = score.metrics(labels, predicted)
        self.assertEqual((m["right"], m["n"]), (1, 4))
        self.assertEqual(m["false_accusations"], (2, 3))
        self.assertEqual(m["wrongly_verified"], (1, 2))
        self.assertEqual(m["too_cautious"], (0, 3))

    def test_over_cautious_model_is_visible(self):
        labels = {"a": "verified", "b": "contradicted", "c": "unverifiable"}
        m = score.metrics(labels, dict.fromkeys(labels, "unverifiable"))
        self.assertEqual((m["false_accusations"], m["wrongly_verified"], m["too_cautious"]), ((0, 2), (0, 2), (2, 2)))

    def test_every_docs_change_is_listed_with_its_effect(self):
        doc, code = [cite("README.md", 1, 1)], [cite("app.py", 1, 1)]
        rows = [("a", "contradicted", doc), ("b", "verified", doc), ("c", "verified", code),
                ("d", "verified", doc), ("e", "verified", [])]
        result = {"claims": [{"id": i, "raw_status": s, "citations": c} for i, s, c in rows]}
        labels = {"a": "unverifiable", "b": "verified", "c": "verified", "d": "contradicted", "e": "verified"}
        self.assertEqual([(x[0], x[4]) for x in score.docs_changes(result, labels)],
                         [("a", "helped"), ("b", "hurt"), ("d", "still wrong")])
        del labels["b"]         # an unlabelled answer must never be shown
        self.assertNotIn("b", [x[0] for x in score.docs_changes(result, labels)])

    def test_the_frozen_version_has_not_changed(self):
        # If this fails, the instructions or the answer format of the tested version were edited:
        # the test-set score no longer describes the system. Make a new version instead.
        v = bench.VERSIONS[bench.FROZEN]
        parts = json.dumps([v.system, bench.schema(1, v), bench.key_order(1, v)])
        self.assertEqual(hashlib.sha256(parts.encode()).hexdigest()[:12], "3a04b4304c29")

    def test_test_set_accepts_only_the_frozen_version(self):
        claims = [{"id": "new", "label": "verified"}]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(bench, "read_claims", return_value=claims):
            path = Path(tmp) / "m.json"
            path.write_text(json.dumps({"name": "m", "prompt_id": "another", "claims": []}), encoding="utf-8")
            with self.assertRaises(SystemExit) as stop:
                score.main(["--test", str(path)])
        self.assertIn("frozen", str(stop.exception))

    def test_test_set_is_locked_until_fully_labelled(self):
        tuning = min(bench.tuning_ids())
        claims = [{"id": tuning, "label": "verified"}, {"id": "new1", "label": "verified"}, {"id": "new2", "label": ""}]
        self.assertEqual([c["id"] for c in score.split(claims, test=False)], [tuning])
        with self.assertRaises(SystemExit):
            score.split(claims, test=True)
        claims[2]["label"] = "contradicted"
        self.assertEqual([c["id"] for c in score.split(claims, test=True)], ["new1", "new2"])

    def test_report_order_and_label_warning(self):
        tuning = sorted(bench.tuning_ids())
        claims = [{"id": tuning[0], "label": "verified"}, {"id": "hidden-claim", "label": ""}]
        doc = [cite("README.md", 1, 1)]
        result = {"name": "m", "claims": [{"id": c["id"], "raw_status": "verified", "citations": doc} for c in claims]}
        shown = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "m.json"
            path.write_text(json.dumps(result), encoding="utf-8")
            with mock.patch.object(bench, "read_claims", return_value=claims), \
                    mock.patch.object(score, "keyword_baseline", return_value={}), redirect_stdout(shown):
                score.main([str(path)])
        text = shown.getvalue()
        self.assertIn(score.LABEL_NOTE, text)
        self.assertNotIn("hidden-claim", text)
        places = [text.index(x) for x in ("False accusations", "Wrongly verified", "Too cautious", "Accuracy")]
        self.assertEqual(places, sorted(places))


class WholeRun(unittest.TestCase):
    def test_one_real_repo_with_a_fake_model(self):
        prompts = []

        def fake(prompt, count, version):
            prompts.append(prompt)
            answer = {"reason": "", "status": "unverifiable", "citations": []}
            return json.dumps({"c%d" % n: answer for n in range(1, count + 1)}), 10, 5

        with tempfile.TemporaryDirectory() as out:
            result = bench.run(fake, "fake", out, limit=1)
            self.assertTrue((Path(out) / "fake.json").exists())
        self.assertTrue(result["same_output_twice"])
        first = bench.read_claims()[0]
        base = bench.ROOT / "candidates" / first["candidate"]
        name = (base / "resume.txt").read_text(encoding="utf-8", errors="replace").split("\n")[0].strip()
        self.assertNotIn(name.lower(), prompts[0].lower())

    def test_versions_change_only_what_they_should(self):
        seen = {}

        def fake(prompt, count, version):
            seen.setdefault(name, []).append(prompt)
            answer = {"reason": "", "status": "unverifiable", "citations": []}
            return json.dumps({"c%d" % n: answer for n in range(1, count + 1)}), 10, 5

        with tempfile.TemporaryDirectory() as out:
            for name in ("v2", "v3", "v4", "v5"):
                result = bench.run(fake, name, out, repeat=False, version=name, part="tuning")
                self.assertEqual({r["id"] for r in result["claims"]}, bench.tuning_ids())
                self.assertEqual(result["version"], name)
        self.assertTrue(any("=== FILE README.md ===" in p for p in seen["v2"]))
        self.assertFalse(any("=== FILE README.md ===" in p for p in seen["v3"] + seen["v4"] + seen["v5"]))
        # v3 -> v4 and v5 changes the instructions only: the code and claims are identical.
        body = [p.split("<|im_start|>user")[1] for p in seen["v3"]]
        for name in ("v4", "v5"):
            self.assertEqual(body, [p.split("<|im_start|>user")[1] for p in seen[name]])
        self.assertEqual(bench.VERSIONS["v2"].system, bench.VERSIONS["v3"].system)

    def test_tuning_and_test_parts_do_not_overlap(self):
        def fake(prompt, count, version):
            answer = {"reason": "", "status": "unverifiable", "citations": []}
            return json.dumps({"c%d" % n: answer for n in range(1, count + 1)}), 10, 5
        with tempfile.TemporaryDirectory() as out:
            ids = {r["id"] for r in bench.run(fake, "t", out, repeat=False, part="test")["claims"]}
        self.assertEqual(ids, {c["id"] for c in bench.read_claims()} - bench.tuning_ids())

    def test_claim_ids_are_unique(self):
        ids = [c["id"] for c in bench.read_claims()]
        self.assertEqual(len(ids), len(set(ids)))


if __name__ == "__main__":
    unittest.main()
