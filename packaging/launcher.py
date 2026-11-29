"""Entry point of SlowUnfollow.exe. With no arguments it opens the app; otherwise it takes the same
arguments as `python -m slowunfollow` (the app starts the engine and the sign-in window this way)."""

import sys

from slowunfollow.__main__ import main

if __name__ == "__main__":
    main(sys.argv[1:] or ["app"])
