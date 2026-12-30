#!/usr/bin/env python3
"""Entry point of enhance: delegates everything to enhancer.cli."""
import sys

from enhancer.cli import main

if __name__ == "__main__":
    sys.exit(main())
