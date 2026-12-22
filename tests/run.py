"""Run every test class at the same time. Usage: python tests/run.py"""
import os
import re
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
jobs = []
for name in sorted(os.listdir(here)):
    if name.startswith("test_") and name.endswith(".py"):
        with open(os.path.join(here, name), encoding="utf-8") as f:
            for cls in re.findall(r"^class (\w+Tests)\(", f.read(), re.M):
                target = f"{name[:-3]}.{cls}"
                jobs.append((target, subprocess.Popen([sys.executable, "-m", "unittest", target], cwd=here,
                                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT)))
total = failed = 0
for target, p in jobs:
    out = p.communicate()[0].decode("utf-8", "replace")
    ran = re.search(r"Ran (\d+) test", out)
    total += int(ran.group(1)) if ran else 0
    if p.returncode or not ran:
        failed += 1
        print(f"--- {target}\n{out}")
print(f"{total} tests in {len(jobs)} groups; {failed} group(s) failed")
sys.exit(1 if failed else 0)
