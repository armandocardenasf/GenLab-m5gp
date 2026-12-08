"""UMAD contract and source provenance; safe to import without CUDA."""
from __future__ import annotations

import hashlib
import importlib.metadata
import inspect
import json
import platform
import sys
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool

Seed = Annotated[int, Field(strict=True, ge=0, le=2**32 - 1)]


class OperatorParameters(BaseModel):
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)
    adaptive_umad: StrictBool = True
    operator_adaptation: Literal["legacy", "uniform", "parent"] = "legacy"
    adaptation_rate: float = Field(default=0.08, ge=0, le=1)
    adaptation_alpha_up: float | None = Field(default=None, ge=0)
    adaptation_beta_down: float | None = Field(default=None, ge=0, le=1)
    operator_epsilon: float = Field(default=0.02, ge=0, le=1)
    operator_temperature: float = Field(default=1.0, gt=0)
    random_state: Seed | None = None
    validation_random_state: Seed = 0


UMAD_KEYS = set(OperatorParameters.model_fields) - {"validation_random_state"}


def validate_operator_parameters(values: dict, task: str) -> dict:
    # Persist UMAD defaults, while an omitted evolutionary seed remains omitted.
    # The worker then resolves it from deployment settings. Explicit None stays None.
    checked = OperatorParameters.model_validate(values).model_dump()
    if "random_state" not in values:
        checked.pop("random_state")
    if task != "classification":
        checked.pop("validation_random_state")
    return {**values, **checked}


def require_updated_core(cls: type) -> None:
    missing = UMAD_KEYS - set(inspect.signature(cls.__init__).parameters)
    if missing:
        raise ValueError(
            "Core M5GP incompatible; actualice con tools/install_core_from_github.py. "
            "Faltan parámetros: " + ", ".join(sorted(missing))
        )


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def core_provenance(cls: type) -> dict:
    source = Path(inspect.getfile(cls)).resolve()
    info_file = source.with_name("SOURCE_INFO.json")
    info = json.loads(info_file.read_text(encoding="utf-8")) if info_file.is_file() else {}
    files = sorted(source.parent.glob("m5gp*.py"))
    hashes = {p.name: file_sha256(p) for p in files}
    expected = info.get("files", {})
    verified = bool(expected) and all(hashes.get(k) == v for k, v in expected.items())
    versions = {}
    for package in ("numpy", "scipy", "scikit-learn", "cuml", "cuml-cu12", "cudf-cu12", "cupy-cuda12x", "cupy-cuda13x", "numba", "numba-cuda"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            pass
    return {
        "repository": info.get("repository"),
        "commit": info.get("commit"),
        "installed_ref": info.get("ref"),
        "source_verified": verified,
        "source_sha256": hashes,
        "python": platform.python_version(),
        "packages": versions,
    }


def operator_payload(model, json_value) -> dict:
    module = sys.modules.get(type(model).__module__)
    globals_module = getattr(module, "gpG", None)
    labels = getattr(globals_module, "OPERADOR_POR_ID", {})
    history = json_value(getattr(model, "operator_history_", []))
    return {
        "schema_version": 1,
        "available": bool(history),
        "operator_names": {str(k): str(v) for k, v in labels.items()},
        "probability_scope": "conditional_on_operator_generation",
        "history": history,
    }


def ensure_gpu_runtime() -> None:
    """Fail clearly before original cudaSetup accesses unavailable imports."""
    from importlib import import_module
    modules = {}
    failures = []
    for name in ("numba.cuda", "torch", "cupy", "cuml"):
        try:
            modules[name] = import_module(name)
        except Exception as exc:
            failures.append(f"{name}: {exc}")
    if failures:
        raise RuntimeError("Entorno GPU incompleto. Use su entorno Conda RAPIDS/CUDA. "
                           + "; ".join(failures))
    if not modules["numba.cuda"].is_available() or not modules["torch"].cuda.is_available():
        raise RuntimeError("CUDA no disponible para Numba/PyTorch. Verifique GPU, driver y entorno Conda.")
