"""Catch guides that name something the project no longer has, or miss something it does.

Only what can be compared by a program. Whether the sentences are still true needs a reader: see AGENTS.md.
"""
import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TRACKER = (ROOT / "scripts" / "track.py").read_text()  # read, never imported: test_track.py must be the first to load it

GUIDES = [ROOT / "README.md", ROOT / "AGENTS.md", ROOT / "PROGRESS.md", *sorted((ROOT / "docs").glob("*.md"))]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
CODE = "".join(p.read_text() for p in [*(ROOT / "scripts").glob("*.py"), *(ROOT / "site").glob("*.html"), *(ROOT / "docs").glob("*.py"), *WORKFLOWS])
FOLDERS = [ROOT / f for f in (".", "data", "docs", "site", "scripts", "tests", ".github", ".github/workflows")]


def anchors(path):
    """The addresses GitHub gives a page's headings."""
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in re.findall(r"^#+ (.+)$", path.read_text(), re.M)}


def setting(name):
    """The value given to a setting at the top of the tracker."""
    for node in ast.parse(TRACKER).body:
        if isinstance(node, ast.Assign):
            for target, value in ([(node.targets[0], node.value)] if isinstance(node.targets[0], ast.Name) else zip(node.targets[0].elts, getattr(node.value, "elts", []))):
                if getattr(target, "id", "") == name:
                    return eval(compile(ast.Expression(value), "track.py", "eval"), {})  # plain numbers only
    raise KeyError(name)


class Docs(unittest.TestCase):
    def test_names_in_the_guides_exist(self):
        for guide in GUIDES:
            for name in set(re.findall(r"`([^`\n]+)`", guide.read_text())):
                with self.subTest(guide=guide.name, name=name):
                    if re.fullmatch(r"[A-Z][A-Z_]{3,}", name):  # a setting, such as FOLLOW_FROM
                        self.assertRegex(CODE, rf"\b{name}\b")
                    elif re.fullmatch(r"[\w./<>-]+\.(py|json|yml|html|md)", name):
                        there = any(list(f.glob(re.sub(r"<.*?>", "*", name))) for f in FOLDERS) or name in (ROOT / ".gitignore").read_text().split()
                        self.assertTrue(there or f'"{Path(name).name}"' in CODE, "no such file, and no code that makes it")

    def test_links_between_the_guides_work(self):
        for guide in GUIDES:
            for link in re.findall(r"\]\(([^)\s]+)\)|(?:src|srcset|href)=\"([^\"]+)\"", guide.read_text()):
                link = link[0] or link[1]
                if link.startswith("http"):
                    continue
                path, _, heading = link.partition("#")
                target = (guide.parent / path).resolve() if path else guide
                with self.subTest(guide=guide.name, link=link):
                    self.assertTrue(target.exists())
                    if heading:
                        self.assertIn(heading, anchors(target))

    def test_every_data_file_is_described(self):
        text = (ROOT / "docs" / "data-files.md").read_text()
        for f in (ROOT / "data").glob("*.json"):
            self.assertIn(f"`{f.name}`", text)

    def test_every_command_is_listed(self):
        for command in set(re.findall(r'command == "([\w-]+)"', TRACKER)):
            self.assertRegex(ast.get_docstring(ast.parse(TRACKER)), rf"track\.py {command} ")

    def test_the_limits_in_the_guide_are_the_real_ones(self):
        text, limits = (ROOT / "docs" / "running.md").read_text(), setting("LIMITS")
        for words in (f"More than {limits['pages']} in 24 hours", f"{limits['errors']} or more since", f"Over {limits['main'] // 60} minutes for the main job, {limits['others'] // 60} for",
                      f"Over {limits['saved'] // 10**6} MB, or {limits['grown'] // 10**6} MB more", f"Over {limits['download'] // 10**6} MB, compressed"):
            self.assertIn(words, text)
        self.assertIn(f"once it has {setting("FOLLOW_FROM")} members** (`FOLLOW_FROM` in `scripts/track.py`), up to {setting("FOLLOW_MOST")} alliances", (ROOT / "docs" / "what-it-shows.md").read_text())


if __name__ == "__main__":
    unittest.main()
