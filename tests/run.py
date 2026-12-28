#!/usr/bin/env python3
"""Run test_wiki.py in parallel processes, one per CPU core: run.py [-j N] [part of a test name]

The tests mostly wait for git and wiki.py processes, and each has its own temporary home, so they are safe side by side.
"""
import argparse
import concurrent.futures
import os
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHUNK = 5  # tests per process: small enough to balance the load, large enough to share a prepared vault


def names(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from names(t)
        else:
            yield t.id().replace("__main__.", "").replace("test_wiki.", "", 1)


def run(chunk):
    return subprocess.run([sys.executable, str(HERE / "test_wiki.py"), *chunk], input="",
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-j", type=int, default=os.cpu_count() or 2, help="processes (default: one per core)")
    p.add_argument("match", nargs="?", default="", help="only tests whose name contains this")
    args = p.parse_args()
    sys.path.insert(0, str(HERE))
    tests = [n for n in names(unittest.defaultTestLoader.loadTestsFromName("test_wiki")) if args.match in n]
    start, ran, failed = time.time(), 0, 0
    groups = -(-len(tests) // CHUNK)
    with concurrent.futures.ThreadPoolExecutor(args.j) as pool:
        for r in pool.map(run, [tests[i::groups] for i in range(groups)]):  # spreads out the slow tests of one class
            count = re.search(r"^Ran (\d+) test", r.stdout, re.M)
            ran += int(count[1]) if count else 0
            if r.returncode:
                failed += 1
                print(f"exit {r.returncode}: {r.args[2:]}\n{r.stdout}")
    print(f"{ran} of {len(tests)} tests ran in {time.time() - start:.0f} s, {args.j} at a time; "
          + (f"FAILED in {failed} group(s)" if failed else "OK"))
    return 1 if failed or ran != len(tests) or not tests else 0


if __name__ == "__main__":
    sys.exit(main())
