"""The skill's instructions must match the files and scripts they name."""

import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skill"
FILES = sorted(SKILL.glob("*.md")) + sorted(SKILL.glob("helpers/*.md"))
MENTION = re.compile(r"~/\.claude/skills/ai-search-report-card/([A-Za-z0-9_./-]+\.\w+)")


def read(path):
    return path.read_text(encoding="utf-8")


def missing(text):
    return sorted({name for name in MENTION.findall(text) if not (SKILL / name).is_file()})


class Mentions(unittest.TestCase):

    def test_every_file_the_instructions_name_exists(self):
        self.assertEqual(len(FILES), 8)
        seen = 0
        for path in FILES:
            seen += len(MENTION.findall(read(path)))
            self.assertEqual(missing(read(path)), [], str(path))
        self.assertGreater(seen, 15)
        self.assertEqual(missing("~/.claude/skills/ai-search-report-card/scripts/no.py"),
                         ["scripts/no.py"])

    def test_only_this_skills_folder_is_named(self):
        for path in FILES:
            self.assertNotRegex(read(path), r"\.claude/(?!skills/ai-search-report-card)", str(path))

    def test_the_header(self):
        header = read(SKILL / "SKILL.md").split("---")[1]
        self.assertIn("\nname: ai-search-report-card\n", header)
        for path in FILES:
            if path.name != "SKILL.md":
                self.assertFalse(read(path).startswith("---"), str(path))

    def test_both_ways_to_start_it(self):
        for path in (SKILL / "SKILL.md", REPO / "README.md"):
            self.assertIn("/ai-search-report-card ", read(path))
            self.assertIn("$ai-search-report-card ", read(path))

    def test_rules_that_stop_something_that_went_wrong_in_a_real_run(self):
        for name, words in {
            "SKILL.md": ("start all five at once, every time", "by its process id",
                         "Never close programs by name", "Report the problem and stop there"),
            "DATA-FORMAT.md": ("from this computer's own clock",),
        }.items():
            for sentence in words:
                self.assertIn(sentence, read(SKILL / name), name)


class DataFormat(unittest.TestCase):

    text = read(SKILL / "DATA-FORMAT.md")

    def test_the_example_is_the_sample_that_ships(self):
        block = re.search(r"```json\n(.*?)\n```", self.text.split("## A complete small example")[1], re.S)
        self.assertEqual(json.loads(block.group(1)), json.loads(read(SKILL / "samples" / "sample-data.json")))

    def test_the_id_list_matches_the_catalogue(self):
        section = self.text.split("## The IDs", 1)[1].split("\n---", 1)[0]
        listed = re.findall(r"^\| `([A-Z0-9-]+)` \|", section, re.M)
        entries = json.loads(read(SKILL / "scripts" / "finding_catalog.json"))["findings"]
        self.assertEqual(sorted(listed), sorted(e["id"] for e in entries))


class License(unittest.TestCase):

    def test_the_notice_is_still_there(self):
        text = read(REPO / "LICENSE")
        self.assertTrue(text.startswith("MIT License"))
        self.assertRegex(text, r"Copyright \(c\) \d{4} .*Zubair Trabzada")
        self.assertIn("geo-seo-claude by Zubair Trabzada", read(REPO / "README.md"))


if __name__ == "__main__":
    unittest.main()
