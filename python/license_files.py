"""License texts that ship inside the desktop apps.

The project license (LICENSE) and the vendored libraries' licenses (LICENSES/)
live at the top of the repository. A local checkout may hide them with
`git sparse-checkout`; the builds then take them from the last commit instead.
"""

import io
import subprocess
import tarfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
LICENSE_PATHS = ("LICENSE", "LICENSES")
APP_FOLDER = "LICENSES"


def license_datas(stage_dir, repo_root=REPO_ROOT):
    """Return PyInstaller `datas` entries that put every license in LICENSES/.

    Uses the files in the working tree when they are there, otherwise extracts
    them from git HEAD into `stage_dir`.
    """
    root = Path(repo_root)
    if not all((root / path).exists() for path in LICENSE_PATHS):
        root = Path(stage_dir)
        _extract_from_git(repo_root, root)
    return [(str(root / path), APP_FOLDER) for path in LICENSE_PATHS]


def _extract_from_git(repo_root, stage_dir):
    archive = subprocess.run(
        ["git", "-C", str(repo_root), "archive", "--format=tar", "HEAD", *LICENSE_PATHS],
        check=True,
        capture_output=True,
    ).stdout
    stage_dir.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(stage_dir, filter="data")
