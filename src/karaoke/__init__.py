"""Soprano: karaoke per Windows."""
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # prima di numpy: si riserva 32 MB per processore (500 MB) che qui non servono

__version__ = "1.6.1"
