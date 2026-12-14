"""PyInstaller entry point (the frozen equivalent of `python -m pardeh.main`)."""
from multiprocessing import freeze_support

from pardeh.main import main

if __name__ == "__main__":
    freeze_support()
    main()
