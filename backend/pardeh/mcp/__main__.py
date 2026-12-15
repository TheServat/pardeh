"""`python -m pardeh.mcp [--client NAME]`: the stdio launcher (what `oly-mcp` and `oly --mcp-stdio` run)."""
import sys

from .stdio import main

raise SystemExit(main(sys.argv[1:]))
