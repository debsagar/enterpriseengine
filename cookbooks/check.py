"""Run every Python block and compare what it prints with the text block after it."""

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def check(path, fix=False):
    text, ok = path.read_text(), True
    for code, expected in re.findall(r"```python\n(.*?)```\n\n```text\n(.*?)```", text, re.S):
        with tempfile.TemporaryDirectory() as folder:
            run = subprocess.run([sys.executable, "-c", code], cwd=folder, capture_output=True, text=True)
        if run.returncode or run.stdout != expected:
            ok = False
            print(f"{path.name}: expected\n{expected}got\n{run.stdout}{run.stderr[-600:]}")
            if fix and not run.returncode:
                text = text.replace(f"{code}```\n\n```text\n{expected}", f"{code}```\n\n```text\n{run.stdout}", 1)
    for command in re.findall(r"```bash\n(.*?)```", text, re.S):  # blocks marked not-run are skipped
        run = subprocess.run(
            [sys.executable, "-m", "environments.norvale.simulate", *command.split()[3:]],
            cwd=HERE.parent, capture_output=True, text=True, env=dict(os.environ),
        )
        if run.returncode:
            ok = False
            print(path.name, run.stderr[-300:])
    for link in re.findall(r"\]\(([^)#h][^)#]*)", re.sub(r"```.*?```", "", text, flags=re.S)):
        if not (path.parent / link).exists():
            ok = False
            print(f"{path.name}: dead link {link}")
    if fix:
        path.write_text(text)
    return ok


if __name__ == "__main__":
    results = [check(path, "--fix" in sys.argv) for path in sorted(HERE.glob("*.md"))]
    print(f"{sum(results)} of {len(results)} cookbooks pass")
    sys.exit(not all(results))
