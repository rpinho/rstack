#!/usr/bin/env python3
"""Allow calls from legacy settings entries for the retired November 30 hooks."""

from pathlib import Path
import sys

import _hookfail


def allow(event):
    return 0


if __name__ == '__main__':
    sys.exit(_hookfail.run(Path(sys.argv[0]).name, allow, on_error='warn'))
