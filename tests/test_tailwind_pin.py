"""SEC-19 : l'exécutable Tailwind téléchargé au build est figé et vérifié."""

import re
from pathlib import Path

from django.conf import settings

ROOT = Path(__file__).resolve().parents[1]


def test_tailwind_cli_version_is_pinned():
    assert re.fullmatch(r"\d+\.\d+\.\d+", settings.TAILWIND_CLI_VERSION)


def test_render_build_verifies_the_pinned_binary_before_running_it():
    build = (ROOT / "render.yaml").read_text()
    binary = f".django_tailwind_cli/tailwindcss-linux-x64-{settings.TAILWIND_CLI_VERSION}"
    check = re.search(r'echo "([0-9a-f]{64})  ' + re.escape(binary) + r'" \| sha256sum -c -', build)
    assert check, "empreinte absente ou version différente de TAILWIND_CLI_VERSION"
    steps = [step.strip() for step in build.split("&&")]
    download = next(i for i, s in enumerate(steps) if "tailwind download_cli" in s)
    verify = next(i for i, s in enumerate(steps) if "sha256sum -c" in s)
    run = next(i for i, s in enumerate(steps) if "tailwind build" in s)
    assert download < verify < run
