#!/usr/bin/env python3
"""Runs the slow drawing steps on several processor cores. The result is the same as doing them one by one, and that is
also what happens when other processes cannot be started or one of them fails."""
import concurrent.futures as cf
import os


def count():
    """How many at once: one core is left for the player's PC. PTBR_JOBS=1 turns it off (tests compare both ways)."""
    try:
        n = int(os.environ.get('PTBR_JOBS', '0'))
    except ValueError:
        n = 0
    return max(1, min(8, n or (os.cpu_count() or 2) - 1))


def ordered(fn, items):
    """fn(item) for every item, handed back in order as they are ready. fn and the items must be picklable."""
    items = list(items)
    n = min(count(), len(items))
    done = 0
    if n > 1:
        pool = None
        try:
            pool = cf.ProcessPoolExecutor(n)
            for r in pool.map(fn, items):
                yield r
                done += 1
        except (OSError, ImportError, cf.process.BrokenProcessPool):
            pass                                    # the rest is done below, here
        finally:
            if pool:
                pool.shutdown(wait=True, cancel_futures=True)
    for it in items[done:]:
        yield fn(it)
