"""The domain layer must not depend on CadQuery, OCP, Flask or the CAD worker."""

from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC = PROJECT_ROOT / "src"
DOMAIN_DIR = SRC / "fastener_studio" / "domain"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "datasets"

FORBIDDEN_IMPORTS = (
    "import cadquery",
    "from cadquery",
    "import OCP",
    "from OCP",
    "import flask",
    "from flask",
    "fastener_studio.cad",
    "WorkerClient",
)

ISOLATED_SCRIPT = textwrap.dedent(
    """
    import sys

    BLOCKED = {"cadquery", "OCP", "vtk", "flask"}

    class Blocker:
        def find_spec(self, name, path=None, target=None):
            if name.split(".")[0] in BLOCKED:
                raise ImportError("domain layer must not import " + name)
            return None

    sys.meta_path.insert(0, Blocker())
    sys.path.insert(0, sys.argv[1])

    from fastener_studio.domain.catalogue import load_catalogue
    from fastener_studio.domain.classification import HeadedSelection
    from fastener_studio.domain.resolver import resolve
    from fastener_studio.domain.units import parse_length_um

    catalogue = load_catalogue(sys.argv[2])
    resolved = resolve(
        catalogue,
        HeadedSelection(
            head="hex",
            drive="external_hex",
            diameter_um=parse_length_um("6"),
            pitch_um=parse_length_um("1.0"),
            length_um=parse_length_um("20"),
            thread_coverage="full",
        ),
    )
    assert resolved.standard.designation == "SYNTH 9001:2019", resolved.standard.designation
    for module in ("cadquery", "OCP", "vtk", "flask"):
        assert module not in sys.modules, module
    print("isolated-ok")
    """
)


def test_domain_resolves_with_cadquery_ocp_and_flask_blocked() -> None:
    completed = subprocess.run(
        [sys.executable, "-c", ISOLATED_SCRIPT, str(SRC), str(FIXTURES)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    assert "isolated-ok" in completed.stdout


def test_domain_sources_do_not_reference_cad_or_http_layers() -> None:
    offenders: list[str] = []
    for path in sorted(DOMAIN_DIR.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for needle in FORBIDDEN_IMPORTS:
            if needle in text:
                offenders.append(f"{path.name}: {needle}")
    assert offenders == []


def test_resolution_does_not_spawn_a_process(monkeypatch) -> None:
    import subprocess as subprocess_module

    from fastener_studio.domain.catalogue import load_catalogue
    from fastener_studio.domain.classification import WasherSelection
    from fastener_studio.domain.resolver import resolve
    from fastener_studio.domain.units import parse_length_um

    spawned: list[tuple] = []
    monkeypatch.setattr(
        subprocess_module, "Popen", lambda *args, **kwargs: spawned.append(args)
    )

    catalogue = load_catalogue(FIXTURES)
    resolved = resolve(catalogue, WasherSelection(geometry="flat", diameter_um=parse_length_um("8")))
    assert resolved.standard.designation == "SYNTH 9040:2019"
    assert spawned == []


def test_app_import_does_not_load_cad_or_generation_service() -> None:
    script = textwrap.dedent(
        """
        import sys
        sys.path.insert(0, sys.argv[1])
        import fastener_studio.app
        assert "fastener_studio.geometry.generation" not in sys.modules
        assert "cadquery" not in sys.modules
        assert "OCP" not in sys.modules
        print("app-import-ok")
        """
    )
    completed = subprocess.run([sys.executable, "-c", script, str(SRC)], capture_output=True, text=True, timeout=120)
    assert completed.returncode == 0, completed.stderr
    assert "app-import-ok" in completed.stdout


def test_cache_service_import_does_not_load_cad() -> None:
    script = textwrap.dedent(
        """
        import sys
        sys.path.insert(0, sys.argv[1])
        import fastener_studio.cad.cache
        assert "cadquery" not in sys.modules
        assert "OCP" not in sys.modules
        print("cache-import-ok")
        """
    )
    completed = subprocess.run([sys.executable, "-c", script, str(SRC)], capture_output=True, text=True, timeout=120)
    assert completed.returncode == 0, completed.stderr
    assert "cache-import-ok" in completed.stdout
