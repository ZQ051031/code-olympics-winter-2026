"""Allow running Cronwise without an installation step."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
