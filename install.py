#!/usr/bin/env python3
"""Install or update spec-kit-plus in a Spec Kit project.

  python install.py <project folder>                     everything
  python install.py <project folder> --only plus-progress plus-quality-bar
  python install.py <project folder> --without tdd

Run it again to update. An extension that you disabled stays disabled.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# The order matters: Spec Kit runs hooks in the order they were installed. quality-bar must remember
# the starting state before tdd writes code, and must check the code before app-proof uses the app. mutation-check
# adds tests after implement, so it comes before quality-bar, which then checks those tests too.
ORDER = ["plus-progress", "plus-mutation-check", "plus-quality-bar", "tdd", "plus-app-proof", "plus-deep-review",
         "plus-deep-interview", "plus-design-options"]


FOLDERS = {"plus-progress": "speckit-progress"}  # named after its command; every other folder is named after its ID


def source(name):
    return os.path.join(HERE, "vendor" if name == "tdd" else "extensions", FOLDERS.get(name, name))


def registry(project):
    try:
        with open(os.path.join(project, ".specify", "extensions", ".registry"), encoding="utf-8") as f:
            return json.load(f)["extensions"]
    except (OSError, ValueError, KeyError):
        return {}


def specify(project, *args):
    env = dict(os.environ, PYTHONUTF8="1", NO_COLOR="1")
    r = subprocess.run([shutil.which("specify"), *args], cwd=project, env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit(f"specify {' '.join(args)} failed:\n{r.stdout}{r.stderr}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("project")
    p.add_argument("--only", nargs="+", choices=ORDER, metavar="ID")
    p.add_argument("--without", nargs="+", choices=ORDER, default=[], metavar="ID")
    a = p.parse_args()
    project = os.path.abspath(a.project)
    if not os.path.isdir(os.path.join(project, ".specify")):
        sys.exit(f"{project} has no .specify folder. Run `specify init` there first.")
    if not shutil.which("specify"):
        sys.exit("The `specify` command was not found. Install GitHub Spec Kit first.")
    before = registry(project)
    # Reinstall the ones already there too, so that the hook order stays right.
    names = [n for n in ORDER if n not in a.without and (not a.only or n in a.only or n in before)]
    for name in names:
        specify(project, "extension", "add", "--dev", source(name), "--force")
        if before.get(name, {}).get("enabled") is False:
            specify(project, "extension", "disable", name)
            print(f"{name}: updated, still disabled")
        else:
            print(f"{name}: {'updated' if name in before else 'installed'}")
    print("\nStart a new Claude Code session in the project to load the new commands.")
    if "tdd" in names:
        print("tdd needs /speckit-tdd-setup once per project, and /speckit-tdd-plan after /speckit-tasks for each feature.\n"
              "Without them it stops /speckit-implement. To do without it: specify extension disable tdd")


if __name__ == "__main__":
    main()
