"""The answer key's grader: what must score full marks, what must score none, and what must not leak."""

from unittest import TestCase

from environments.norvale.native.reference import score


def fact(relation, subject, obj, day, seen=None, observable=True, **more):
    row = dict(relation=relation, subject=subject, object=obj, date=day, observable=observable)
    return dict(row, observable_from=seen or day, **more)


KEY = [
    fact("pays", "P1", "I1", "2027-01-05"),
    fact("pays", "P2", "I2", "2027-01-20"),
    fact("delivers", "D1", "S1", "2027-01-04", seen="2027-01-06"),
    fact("delivers", "D2", "S9", "2027-01-04", observable=False),
    fact("under_pressure", "demand", "2027-01-03", "2027-01-03"),
]


def said(*facts):
    return [dict(relation=r, subject=s, object=o) for r, s, o in facts]


class Grader(TestCase):
    def test_the_key_itself_scores_one(self):
        self.assertEqual(score(KEY, KEY)["mean_f1"], 1)

    def test_saying_nothing_scores_zero(self):
        self.assertEqual(score(KEY, [])["mean_f1"], 0)

    def test_shuffled_links_score_zero(self):
        wrong = said(("pays", "P1", "I2"), ("pays", "P2", "I1"), ("delivers", "D1", "S2"))
        self.assertEqual(score(KEY, wrong)["mean_f1"], 0)

    def test_a_fact_from_after_the_cutoff_is_wrong(self):
        table = score(KEY, said(("pays", "P1", "I1"), ("pays", "P2", "I2")), until="2027-01-10")["relations"]
        self.assertEqual(table["pays"]["precision"], 0.5)

    def test_a_fact_the_archive_cannot_show_yet_is_not_expected_or_punished(self):
        table = score(KEY, said(("delivers", "D1", "S1")), until="2027-01-05")["relations"]
        self.assertNotIn("delivers", {name for name, row in table.items() if row["truth"]})
        self.assertEqual(score(KEY, said(("delivers", "D2", "S9")))["relations"]["delivers"]["answered"], 0)

    def test_one_relation_cannot_hide_another(self):
        self.assertEqual(score(KEY, KEY[:2])["mean_f1"], 0.5)

    def test_hidden_causes_stay_out_of_the_headline(self):
        out = score(KEY, KEY[:4])
        self.assertEqual((out["mean_f1"], out["hidden_f1"]["under_pressure"]), (1, 0))

    def test_guessing_every_pair_is_punished(self):
        guesses = said(*(("pays", p, i) for p in ("P1", "P2", "P3") for i in ("I1", "I2", "I3")))
        self.assertLess(score(KEY, guesses)["relations"]["pays"]["f1"], 0.4)

    def test_a_withdrawn_fact_is_not_expected(self):
        key = [fact("decided", "X", "R:hold", "2027-01-02", withdrawn="2027-01-09")]
        self.assertEqual(score(key, [])["relations"], {})

    def test_an_undated_key_refuses_a_cutoff(self):
        with self.assertRaises(ValueError):
            score([fact("pays", "P", "I", None)], [], until="2027-01-02")
