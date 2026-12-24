#!/usr/bin/env python3
"""Mirror other people's skills from the upstream repos listed in skills/sources.json.

    scripts/update-skills.py             update every skill to its latest upstream commit
    scripts/update-skills.py NAME...     update only these
    scripts/update-skills.py --pinned    download "pinned" skills at their locked commit

Copies go to skills/vendor/ and are committed. Skills marked "pinned": true are too big
for that: only their commit is committed, and the files live in skills/.cache/.

Each skill becomes an exact copy of its upstream folder, so local edits are lost: to
customise one, copy it to skills/own/ under a new name. skills/sources.lock.json records
the commit each copy came from. Review the diff before committing; skills are
instructions your agents will follow.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SKILLS = Path(__file__).resolve().parent.parent / "skills"
VENDOR = SKILLS / "vendor"
CACHE = SKILLS / ".cache"
LOCK = SKILLS / "sources.lock.json"


def git(*args, cwd=None):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run(
        ["git", *args], cwd=cwd, env=env, check=True, text=True, stdout=subprocess.PIPE
    ).stdout.strip()


def fetch(source, ref, checkout):
    """Shallow, sparse checkout of just the skill folder (plus root files, for LICENSE)."""
    repo = source["repo"]
    url = repo if "://" in repo else f"https://github.com/{repo}.git"
    git("init", "-q", str(checkout))
    git("remote", "add", "origin", url, cwd=checkout)
    git("sparse-checkout", "set", source["path"], cwd=checkout)
    git("fetch", "-q", "--depth=1", "--filter=blob:none", "origin", ref, cwd=checkout)
    git("checkout", "-q", "FETCH_HEAD", cwd=checkout)
    return {
        "commit": git("rev-parse", "HEAD", cwd=checkout),
        "tree": git("rev-parse", f"HEAD:{source['path']}", cwd=checkout),
    }


def validate(name, folder):
    skill = folder / "SKILL.md"
    if not skill.is_file():
        raise ValueError("no SKILL.md at that path upstream (moved or renamed?)")
    declared = re.search(r"^name:\s*[\"']?([^\"'\s]+)", skill.read_text("utf-8"), re.M)
    if not declared or declared[1] != name:
        raise ValueError(f"upstream calls this skill {declared and declared[1]!r}; use that as the key")
    root = folder.resolve()
    for path in folder.rglob("*"):
        if path.is_symlink() and not path.resolve().is_relative_to(root):
            raise ValueError(f"symlink points outside the skill: {path.relative_to(folder)}")


def stamp(name):
    return CACHE / f"{name}.commit"


def discard(name):
    """Delete this skill's copies, wherever they are."""
    stamp(name).unlink(missing_ok=True)
    for copy in (VENDOR / name, CACHE / name):
        if copy.exists():
            shutil.rmtree(copy)


def update(name, source, ref=None):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
        raise ValueError("invalid skill name")
    with tempfile.TemporaryDirectory() as tmp:
        checkout = Path(tmp) / "repo"
        got = fetch(source, ref or source.get("ref", "HEAD"), checkout)
        folder = checkout / source["path"]
        validate(name, folder)
        if not any(folder.glob("LICENSE*")):
            for license_file in checkout.glob("LICENSE*"):
                shutil.copy2(license_file, folder / license_file.name)
        pinned = source.get("pinned", False)
        dest = (CACHE if pinned else VENDOR) / name
        discard(name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(folder, dest, symlinks=True)
        if pinned:
            stamp(name).write_text(got["commit"])
    return got


def attempt(job):
    try:
        return update(*job), None
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        return None, error


def pinned_jobs(sources, lock):
    """Pinned skills whose cached copy is missing or isn't the locked commit."""
    for name, source in sources.items():
        if source.get("pinned"):
            if name not in lock:
                sys.exit(f"{name} has no locked commit; run scripts/update-skills.py {name}")
            commit = lock[name]["commit"]
            cached = (CACHE / name).is_dir() and stamp(name).exists() and stamp(name).read_text()
            if cached != commit:
                yield name, source, commit


def main():
    sources = json.loads((SKILLS / "sources.json").read_text())
    lock = json.loads(LOCK.read_text()) if LOCK.exists() else {}
    args = sys.argv[1:]
    if args == ["--pinned"]:
        jobs = list(pinned_jobs(sources, lock))
    else:
        if unknown := [n for n in args if n not in sources]:
            sys.exit(f"not in skills/sources.json: {', '.join(unknown)}")
        jobs = [(name, sources[name]) for name in args or sources]

    failed = False
    with ThreadPoolExecutor(max_workers=4) as pool:
        for (name, source, *_), (got, error) in zip(jobs, pool.map(attempt, jobs)):
            if error:
                print(f"  ✗ {name}: {error}", file=sys.stderr)
                failed = True
                continue
            old = lock.get(name, {})
            origin = {"repo": source["repo"], "path": source["path"]}
            if old == {**origin, "commit": old.get("commit"), "tree": got["tree"]}:
                # The repo moved on but this skill didn't, so keep the lock (and cache) as is.
                if stamp(name).exists():
                    stamp(name).write_text(old["commit"])
                print(f"  ✓ {name}: no changes")
                continue
            lock[name] = {**origin, **got}
            print(f"  ✓ {name}: {old.get('commit', 'new')[:10]} → {got['commit'][:10]}")
    if args != ["--pinned"]:
        for name in [name for name in lock if name not in sources]:
            discard(name)
            del lock[name]
            print(f"  ✓ {name}: removed, no longer in sources.json")
        lock = dict(sorted(lock.items()))
        LOCK.write_text(json.dumps(lock, indent=2) + "\n")
    sys.exit(failed)


if __name__ == "__main__":
    main()
