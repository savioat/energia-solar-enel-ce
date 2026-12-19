from __future__ import annotations

import argparse
import importlib
import importlib.metadata
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from enel_ce_solar.config import PipelineConfig, load_dotenv_if_present
from enel_ce_solar.web.server import find_available_port

REQUIRED_PACKAGES: list[tuple[str, str]] = [
    ("docling", "docling"),
    ("docling_core", "docling-core"),
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn"),
    ("pandas", "pandas"),
    ("pyarrow", "pyarrow"),
    ("pydantic", "pydantic"),
    ("pypdfium2", "pypdfium2"),
    ("python_multipart", "python-multipart"),
]

MIN_PYTHON = (3, 11)
MAX_PYTHON_EXCLUSIVE = (3, 14)


def check_python_version() -> dict[str, Any]:
    ver = sys.version_info[:3]
    ok = MIN_PYTHON <= ver[:2] < MAX_PYTHON_EXCLUSIVE
    return {
        "ok": ok,
        "version": f"{ver[0]}.{ver[1]}.{ver[2]}",
        "executable": sys.executable,
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "message": (
            f"Python {ver[0]}.{ver[1]}.{ver[2]} compatível."
            if ok
            else f"Python {ver[0]}.{ver[1]}.{ver[2]} fora da faixa suportada (>=3.11 e <3.14)."
        ),
    }


def check_dependencies() -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for import_name, dist_name in REQUIRED_PACKAGES:
        try:
            importlib.import_module(import_name)
            try:
                version = importlib.metadata.version(dist_name)
            except importlib.metadata.PackageNotFoundError:
                version = "instalado"
            results.append({"package": dist_name, "ok": True, "version": version, "error": None})
        except Exception as exc:
            results.append({"package": dist_name, "ok": False, "version": None, "error": str(exc)})
    return results


def check_accelerator() -> dict[str, Any]:
    try:
        import torch

        if torch.cuda.is_available():
            major, minor = torch.cuda.get_device_capability(0)
            arch = f"sm_{major}{minor}"
            supported = set(torch.cuda.get_arch_list() or [])
            if not supported or arch in supported:
                return {"device": "cuda", "detail": f"CUDA disponível ({torch.cuda.get_device_name(0)}, {arch})"}
            return {
                "device": "cpu",
                "detail": f"GPU {torch.cuda.get_device_name(0)} ({arch}) não suportada pelo build PyTorch; fallback automático para CPU.",
            }
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            return {"device": "cpu", "detail": "Apple Silicon MPS detectado; modo padrão seguro em CPU (use --device mps se desejar testar GPU)."}
        return {"device": "cpu", "detail": "CPU (sem GPU CUDA detectada)."}
    except Exception as exc:
        return {"device": "cpu", "detail": f"CPU (PyTorch/CUDA indisponível: {exc})."}


def check_and_create_directories(config: PipelineConfig) -> list[dict[str, Any]]:
    config.ensure_dirs()
    runs_dir = config.output_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)

    dirs_to_verify = [
        ("input", config.input_dir),
        ("processed", config.processed_dir),
        ("duplicates", config.duplicates_dir),
        ("intermediate", config.intermediate_dir),
        ("output_csv", config.csv_dir),
        ("output_parquet", config.parquet_dir),
        ("output_runs", runs_dir),
    ]
    results: list[dict[str, Any]] = []
    for label, path in dirs_to_verify:
        probe = path / ".enel_write_check.tmp"
        try:
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            results.append({"name": label, "path": str(path.resolve()), "ok": True, "error": None})
        except Exception as exc:
            results.append({"name": label, "path": str(path), "ok": False, "error": str(exc)})
    return results


def check_docling_models() -> dict[str, Any]:
    env_dir = (os.getenv("DOCLING_ARTIFACTS_PATH") or os.getenv("ENEL_DOCLING_MODELS_DIR") or "").strip()
    cache_dir = Path(env_dir).expanduser() if env_dir else (Path.home() / ".cache" / "docling" / "models")
    has_models = cache_dir.is_dir() and any(cache_dir.iterdir())
    return {
        "cached": has_models,
        "path": str(cache_dir),
        "message": (
            f"Modelos Docling já presentes em {cache_dir}."
            if has_models
            else f"Modelos Docling ainda não baixados em {cache_dir} (serão baixados na primeira leitura ou com --download-models)."
        ),
    }


def download_docling_models() -> tuple[bool, str]:
    """Baixa modelos essenciais do Docling (layout e tableformer) para uso offline posterior."""
    exe = shutil.which("docling-tools")
    if exe:
        cmd = [exe, "models", "download", "layout", "tableformer"]
    else:
        cmd = [sys.executable, "-m", "docling.cli.models", "download", "layout", "tableformer"]
    try:
        proc = subprocess.run(cmd, check=False)
        if proc.returncode == 0:
            return True, "Modelos Docling (layout e tableformer) baixados com sucesso."
        return False, f"Falha ao baixar modelos Docling (código {proc.returncode})."
    except Exception as exc:
        return False, f"Erro ao executar download de modelos Docling: {exc}"


def run_diagnostics(
    config: PipelineConfig,
    *,
    download_models: bool = False,
    port: int = 8000,
) -> dict[str, Any]:
    py_info = check_python_version()
    deps = check_dependencies()
    accel = check_accelerator()
    dirs = check_and_create_directories(config)

    if download_models:
        dl_ok, dl_msg = download_docling_models()
    else:
        dl_ok, dl_msg = None, None

    models = check_docling_models()
    try:
        free_port = find_available_port("127.0.0.1", port, strict=False)
        port_info = {"ok": True, "port": free_port}
    except OSError as exc:
        port_info = {"ok": False, "port": None, "error": str(exc)}

    all_ok = (
        py_info["ok"]
        and all(d["ok"] for d in deps)
        and all(d["ok"] for d in dirs)
        and port_info["ok"]
        and (dl_ok is not False)
    )
    return {
        "ok": all_ok,
        "python": py_info,
        "dependencies": deps,
        "accelerator": accel,
        "directories": dirs,
        "models": models,
        "download_result": {"ok": dl_ok, "message": dl_msg} if dl_ok is not None else None,
        "port": port_info,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="enel-doctor",
        description="Verifica dependências, cria/valida pastas e diagnostica o ambiente em Windows, macOS e Linux.",
    )
    parser.add_argument("--data-dir", type=Path, default=Path("data"), help="Pasta raiz de dados (padrão: ./data).")
    parser.add_argument("--port", type=int, default=8000, help="Porta inicial para teste de disponibilidade.")
    parser.add_argument(
        "--download-models",
        action="store_true",
        help="Baixa antecipadamente os modelos Docling (layout e tableformer) para o cache local.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    load_dotenv_if_present()
    args = build_parser().parse_args(argv)
    base = args.data_dir
    cfg = PipelineConfig(
        input_dir=base / "input",
        processed_dir=base / "processed",
        duplicates_dir=base / "duplicates",
        intermediate_dir=base / "intermediate",
        output_dir=base / "output",
    )

    report = run_diagnostics(cfg, download_models=args.download_models, port=args.port)

    print("=== Diagnóstico do Ambiente — Energia Solar Enel CE ===")
    py = report["python"]
    print(f"[{'OK' if py['ok'] else 'ERRO'}] Sistema: {py['os']} | {py['message']}")
    print(f"     Interpretador: {py['executable']}")

    print("\n--- Dependências Python ---")
    for dep in report["dependencies"]:
        if dep["ok"]:
            print(f"[OK]   {dep['package']} ({dep['version']})")
        else:
            print(f"[ERRO] {dep['package']} ausente: {dep['error']}")

    print(f"\n--- Aceleração ---\n[INFO] {report['accelerator']['detail']}")

    print("\n--- Estrutura de Pastas (leitura/escrita) ---")
    for d in report["directories"]:
        if d["ok"]:
            print(f"[OK]   {d['name']:<15} -> {d['path']}")
        else:
            print(f"[ERRO] {d['name']:<15} -> {d['path']} ({d['error']})")

    print("\n--- Modelos de IA (Docling) ---")
    models = report["models"]
    tag = "OK" if models["cached"] else "AVISO"
    print(f"[{tag:<5}] {models['message']}")
    if report["download_result"]:
        dr = report["download_result"]
        print(f"[{'OK' if dr['ok'] else 'ERRO'}] {dr['message']}")

    print("\n--- Porta Web Local ---")
    pinfo = report["port"]
    if pinfo["ok"]:
        print(f"[OK]   Porta livre detectada: http://127.0.0.1:{pinfo['port']}/dashboard")
    else:
        print(f"[ERRO] Nenhuma porta livre encontrada: {pinfo.get('error')}")

    print("\n" + ("Ambiente validado e pronto para uso!" if report["ok"] else "Corrija os itens marcados com [ERRO] antes de executar."))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
