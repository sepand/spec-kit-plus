"""Installs everything into a real Spec Kit project. Needs the `specify` command."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.dont_write_bytecode = True
import install  # noqa: E402


ORDER = {
    "before_implement": ["plus-progress", "plus-quality-bar", "tdd"],
    "after_implement": ["plus-progress", "plus-mutation-check", "plus-quality-bar", "tdd", "plus-app-proof"],
    "after_tasks": ["tdd"], "after_converge": ["tdd", "plus-deep-review"],
    "after_specify": ["plus-deep-interview"], "after_plan": ["plus-design-options"],
}


@unittest.skipUnless(shutil.which("specify"), "the specify command is not installed")
class SpecKitCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = os.path.realpath(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, tmp, ignore_errors=True)
        cls.root = os.path.join(tmp, "p")
        install.specify(tmp, "init", "p", "--integration", "claude", "--script", "ps", "--ignore-agent-tools")

    def install(self, *args, code=0):
        r = subprocess.run([sys.executable, os.path.join(REPO, "install.py"), self.root, *args], capture_output=True, text=True)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def read(self, *rel):
        with open(os.path.join(self.root, *rel), encoding="utf-8") as f:
            return f.read()

    def hooks(self):
        """Return {event: [extension, ...]} in file order, which is the order Spec Kit runs them in."""
        out, event = {}, None
        for line in self.read(".specify", "extensions.yml").splitlines():
            m = re.match(r"  (\w+):$", line)
            event = m.group(1) if m else event
            m = re.match(r"\s*- extension: (\S+)", line)
            if m:
                out.setdefault(event, []).append(m.group(1))
        return out


class UpdateTests(SpecKitCase):
    def test_install_the_rest_later_and_update(self):
        self.install("--only", "tdd")
        self.assertIn("tdd needs /speckit-tdd-setup", self.install())
        self.assertEqual(self.hooks(), ORDER)
        install.specify(self.root, "extension", "disable", "tdd")
        self.assertIn("tdd: updated, still disabled", self.install())
        self.assertEqual(self.hooks(), ORDER)
        self.assertFalse(install.registry(self.root)["tdd"]["enabled"])


class CoexistTests(SpecKitCase):
    def test_vanilla_upgrade_and_removal(self):
        self.install()
        subprocess.run([sys.executable, ".specify/extensions/plus-progress/scripts/python/progress.py", "ensure"],
                       cwd=self.root, check=True, capture_output=True)
        # Every command file must become a skill with no unresolved placeholder.
        for name in install.ORDER:
            for f in os.listdir(os.path.join(install.source(name), "commands")) if name != "tdd" else []:
                text = self.read(".claude", "skills", f"speckit-{name}-{f[:-3]}", "SKILL.md")
                self.assertNotIn("__SPECKIT", text)
                self.assertNotIn("{SCRIPT}", text)
        self.assertIn("progress.py", self.read(".claude", "skills", "speckit-progress", "SKILL.md"))  # the short name
        # A new vanilla version must leave everything in place.
        install.specify(self.root, "integration", "upgrade", "claude", "--force")
        self.assertEqual(self.hooks(), ORDER)
        stop = json.loads(self.read(".claude", "settings.json"))["hooks"]["Stop"]
        self.assertIn("speckit.plus-quality-bar.check", json.dumps(stop))
        self.assertIn("launch.py", self.read(".claude", "settings.local.json"))
        # Removing one leaves the others.
        install.specify(self.root, "extension", "remove", "plus-quality-bar", "--force")
        self.assertNotIn("plus-quality-bar", self.read(".specify", "extensions.yml"))
        self.assertFalse(os.path.exists(os.path.join(self.root, ".claude", "settings.json"))
                         and "quality" in self.read(".claude", "settings.json"))
        self.assertIn("launch.py", self.read(".claude", "settings.local.json"))
        self.assertEqual(self.hooks()["after_implement"], ["plus-progress", "plus-mutation-check", "tdd", "plus-app-proof"])


class RefusalTests(unittest.TestCase):
    def test_refuses_a_folder_without_spec_kit(self):
        r = subprocess.run([sys.executable, os.path.join(REPO, "install.py"), REPO], capture_output=True, text=True)
        self.assertIn("has no .specify folder", r.stderr)


if __name__ == "__main__":
    unittest.main()
