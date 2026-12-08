from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    installation_dir: Path
    run_root: Path
    model_roots: tuple[Path, ...]
    timeout_seconds: float = 300.0
    third_party_dir: Path | None = None
    fortran_source_roots: tuple[Path, ...] = ()
    ses_documentation_roots: tuple[Path, ...] = ()
    source_index_root: Path | None = None
    source_mapping_file: Path | None = None
    source_max_file_bytes: int = 5_000_000
    source_max_files: int = 10_000
    source_result_limit: int = 100
    network_diagram_roots: tuple[Path, ...] = ()

    @property
    def executable(self) -> Path:
        return self.installation_dir / "SES41.exe"

    @property
    def printer_control(self) -> Path:
        return self.installation_dir / "Printer.ctl"

    @property
    def scenario_root(self) -> Path:
        return self.run_root / "scenarios"

    @property
    def generation_root(self) -> Path:
        return self.run_root / "model_drafts"

    @property
    def allowed_model_roots(self) -> tuple[Path, ...]:
        return (*self.model_roots, self.scenario_root, self.generation_root)

    @property
    def managed_source_index_root(self) -> Path:
        return self.source_index_root or self.run_root / "source-index"


def load_settings(config_path: str | Path | None = None) -> Settings:
    if config_path is None:
        config_path = os.environ.get("SES_MCP_CONFIG")
    if config_path:
        path = Path(config_path).expanduser().resolve()
        data = json.loads(path.read_text(encoding="utf-8"))
        base = path.parent
    else:
        base = Path.cwd()
        data = {}

    def resolved(value: str | Path) -> Path:
        path = Path(value).expanduser()
        return (base / path).resolve() if not path.is_absolute() else path.resolve()

    installation = resolved(data.get("installation_dir", "SES Version 4.1"))
    run_root = resolved(data.get("run_root", "runs"))
    roots = tuple(resolved(item) for item in data.get("model_roots", ["SES Version 4.1/Samples"]))
    return Settings(
        installation_dir=installation,
        run_root=run_root,
        model_roots=roots,
        timeout_seconds=float(data.get("timeout_seconds", 300)),
        third_party_dir=resolved(data["third_party_dir"]) if data.get("third_party_dir") else installation / "in and output",
        fortran_source_roots=tuple(resolved(item) for item in data.get("fortran_source_roots", [])),
        ses_documentation_roots=tuple(resolved(item) for item in data.get("ses_documentation_roots", [])),
        source_index_root=resolved(data["source_index_root"]) if data.get("source_index_root") else run_root / "source-index",
        source_mapping_file=resolved(data["source_mapping_file"]) if data.get("source_mapping_file") else None,
        source_max_file_bytes=int(data.get("source_max_file_bytes", 5_000_000)),
        source_max_files=int(data.get("source_max_files", 10_000)),
        source_result_limit=int(data.get("source_result_limit", 100)),
        network_diagram_roots=tuple(
            resolved(item)
            for item in data.get("network_diagram_roots", ["NetworkDiagramExamples"])
        ),
    )

