import pathlib
import tempfile

from app.core.config import load_settings
from app.services.companion import Companion


def make_companion(**overrides):
    tmp = pathlib.Path(tempfile.mkdtemp())
    settings = load_settings(db_path=tmp / "t.sqlite", index_dir=tmp / "idx",
                             embedder={"backend": "hashing"}, **overrides)
    comp = Companion(settings)
    comp.bootstrap()
    return comp, settings
