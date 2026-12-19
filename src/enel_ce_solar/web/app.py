from __future__ import annotations

import asyncio
import json
import queue
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from enel_ce_solar.config import PipelineConfig
from enel_ce_solar.docling_reader import compute_sha256
from enel_ce_solar.models import TABLE_SCHEMAS
from enel_ce_solar.pipeline import discover_pdfs
from enel_ce_solar.web.analytics import (
    build_dashboard_payload,
    load_uc_roles,
    resolve_invoice_pdf_path,
    save_uc_role,
)
from enel_ce_solar.web.jobs import RunManager

STATIC_DIR = Path(__file__).parent / "static"
MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MiB por arquivo PDF
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._\-]+")


class CreateRunRequest(BaseModel):
    enable_ocr: bool = False
    force_docling: bool = False
    device: str = "auto"
    pdf_password: str | None = None
    source_dir: str | None = None
    move_source_files: bool = True


class UpdateUcRoleRequest(BaseModel):
    papel: str = "auto"
    apelido: str | None = None


def _sanitize_pdf_filename(raw_name: str) -> str:
    base = Path(raw_name or "").name.strip()
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    if not cleaned:
        cleaned = "fatura_enel_ce.pdf"
    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned}.pdf"
    return cleaned


def _list_pdf_dir(directory: Path, scope: str) -> list[dict[str, Any]]:
    files: list[dict[str, Any]] = []
    root = directory.resolve()
    for pdf_path in discover_pdfs(directory, recursive=True):
        stat = pdf_path.stat()
        try:
            rel = pdf_path.resolve().relative_to(root).as_posix()
        except ValueError:
            rel = pdf_path.name
        files.append(
            {
                "filename": rel,
                "basename": pdf_path.name,
                "scope": scope,
                "size_bytes": stat.st_size,
                "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
                .replace(microsecond=0)
                .isoformat(),
                "sha256_short": compute_sha256(pdf_path)[:12],
            }
        )
    files.sort(key=lambda item: item["filename"], reverse=True)
    return files


def _list_all_files(cfg: PipelineConfig) -> list[dict[str, Any]]:
    pending = _list_pdf_dir(cfg.input_dir, "input")
    archived = (
        _list_pdf_dir(cfg.processed_dir, "processed")
        if cfg.archive_processed and cfg.processed_dir.resolve() != cfg.input_dir.resolve()
        else []
    )
    return pending + archived


def create_app(config: PipelineConfig | None = None) -> FastAPI:
    cfg = config or PipelineConfig()
    cfg.ensure_dirs()
    manager = RunManager(cfg)

    app = FastAPI(
        title="Energia Solar Enel CE — Extrator Docling",
        version="0.1.0",
    )
    app.state.config = cfg
    app.state.run_manager = manager

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        html_path = STATIC_DIR / "index.html"
        if not html_path.exists():
            raise HTTPException(status_code=500, detail="Interface web não encontrada.")
        return HTMLResponse(html_path.read_text(encoding="utf-8"))

    @app.get("/dashboard", response_class=HTMLResponse)
    def dashboard_page() -> HTMLResponse:
        html_path = STATIC_DIR / "dashboard.html"
        if not html_path.exists():
            raise HTTPException(status_code=500, detail="Dashboard não encontrado.")
        return HTMLResponse(html_path.read_text(encoding="utf-8"))

    @app.get("/api/dashboard")
    def dashboard_data(
        uc: str | None = Query(default=None),
        endereco: str | None = Query(default=None),
        start_ref: str | None = Query(default=None),
        end_ref: str | None = Query(default=None),
    ) -> dict[str, Any]:
        return build_dashboard_payload(
            cfg,
            uc=uc,
            endereco=endereco,
            start_ref=start_ref,
            end_ref=end_ref,
        )

    @app.get("/api/invoices/{fatura_id}/pdf")
    def open_invoice_pdf(fatura_id: str) -> FileResponse:
        resolved = resolve_invoice_pdf_path(cfg, fatura_id)
        if resolved is None:
            raise HTTPException(
                status_code=404,
                detail="PDF da fatura não encontrado no armazenamento local.",
            )
        pdf_path, filename = resolved
        return FileResponse(
            path=pdf_path,
            media_type="application/pdf",
            filename=filename,
            content_disposition_type="inline",
        )

    @app.get("/api/ucs/roles")
    def get_uc_roles() -> dict[str, Any]:
        return {"roles": load_uc_roles(cfg)}

    @app.put("/api/ucs/{uc}/role")
    def update_uc_role(uc: str, body: UpdateUcRoleRequest) -> dict[str, Any]:
        if body.papel not in {"geradora", "beneficiaria", "auto"}:
            raise HTTPException(
                status_code=400,
                detail="Papel inválido. Use 'geradora', 'beneficiaria' ou 'auto'.",
            )
        roles = save_uc_role(cfg, uc, papel=body.papel, apelido=body.apelido)
        return {"uc": uc, "roles": roles}

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "input_dir": str(cfg.input_dir),
            "processed_dir": str(cfg.processed_dir),
            "output_dir": str(cfg.output_dir),
        }

    @app.get("/api/files")
    def list_files() -> dict[str, Any]:
        return {"files": _list_all_files(cfg)}

    @app.post("/api/files/upload")
    async def upload_files(
        files: list[UploadFile] = File(...),
        auto_run: bool = Form(default=False),
        enable_ocr: bool = Form(default=False),
        force_docling: bool = Form(default=False),
        pdf_password: str | None = Form(default=None),
    ) -> dict[str, Any]:
        if not files:
            raise HTTPException(status_code=400, detail="Selecione ao menos um arquivo PDF.")

        saved: list[dict[str, Any]] = []
        rejected: list[dict[str, str]] = []

        for upload in files:
            orig_name = upload.filename or ""
            if not orig_name.lower().endswith(".pdf"):
                rejected.append({"filename": orig_name or "(sem nome)", "reason": "Apenas arquivos .pdf são aceitos."})
                continue

            content = await upload.read()
            if not content:
                rejected.append({"filename": orig_name, "reason": "Arquivo vazio."})
                continue
            if len(content) > MAX_UPLOAD_BYTES:
                rejected.append({"filename": orig_name, "reason": "Arquivo excede o limite de 50 MB."})
                continue
            if not content[:5].startswith(b"%PDF-"):
                rejected.append({"filename": orig_name, "reason": "Assinatura PDF inválida."})
                continue

            safe_name = _sanitize_pdf_filename(orig_name)
            dest = cfg.input_dir / safe_name
            dest.write_bytes(content)
            saved.append(
                {
                    "filename": safe_name,
                    "size_bytes": len(content),
                    "sha256_short": compute_sha256(dest)[:12],
                }
            )

        if not saved:
            raise HTTPException(
                status_code=400,
                detail=rejected[0]["reason"] if rejected else "Nenhum PDF válido enviado.",
            )

        run_summary: dict[str, Any] | None = None
        if auto_run:
            run_record = manager.enqueue(
                enable_ocr=enable_ocr,
                force_docling=force_docling,
                device=cfg.device,
                pdf_password=pdf_password,
            )
            run_summary = run_record.summary()

        return {
            "saved": saved,
            "rejected": rejected,
            "run": run_summary,
        }

    @app.delete("/api/files/{filepath:path}")
    def delete_file(
        filepath: str,
        scope: str = Query(default="auto", pattern="^(auto|input|processed)$"),
    ) -> dict[str, Any]:
        if "\\" in filepath or ".." in Path(filepath).parts:
            raise HTTPException(status_code=400, detail="Caminho de arquivo inválido.")

        roots: list[Path] = []
        if scope in {"auto", "input"}:
            roots.append(cfg.input_dir.resolve())
        if scope in {"auto", "processed"} and cfg.archive_processed:
            roots.append(cfg.processed_dir.resolve())

        for root in roots:
            target = (root / filepath).resolve()
            if target.is_relative_to(root) and target.is_file():
                target.unlink()
                return {"deleted": filepath}

        raise HTTPException(status_code=404, detail="Arquivo não encontrado.")

    @app.get("/api/runs")
    def list_runs(limit: int = Query(default=30, ge=1, le=200)) -> dict[str, Any]:
        return {"runs": manager.list_runs(limit=limit)}

    @app.post("/api/runs")
    def start_run(body: CreateRunRequest) -> dict[str, Any]:
        if body.device not in {"auto", "cpu", "cuda", "mps"}:
            raise HTTPException(status_code=400, detail="Dispositivo inválido.")
        cleaned_source: str | None = None
        if body.source_dir and body.source_dir.strip():
            # Remove aspas externas (comum ao usar "Copiar como caminho" no Windows)
            raw_dir = body.source_dir.strip().strip('"').strip("'")
            src_path = Path(raw_dir).expanduser()
            if not src_path.exists() or not src_path.is_dir():
                raise HTTPException(
                    status_code=400,
                    detail=f"Pasta não encontrada no computador: {src_path}",
                )
            cleaned_source = str(src_path)

        record = manager.enqueue(
            enable_ocr=body.enable_ocr,
            force_docling=body.force_docling,
            device=body.device,
            pdf_password=body.pdf_password,
            source_dir=cleaned_source,
            move_source_files=body.move_source_files,
        )
        return {"run": record.summary()}

    @app.get("/api/runs/{run_id}")
    def get_run(run_id: str) -> dict[str, Any]:
        record = manager.get_run(run_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Execução não encontrada.")
        return {"run": record.detail()}

    @app.get("/api/runs/{run_id}/events")
    async def stream_run_events(run_id: str) -> StreamingResponse:
        record = manager.get_run(run_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Execução não encontrada.")

        async def event_generator():
            sub_q = manager.subscribe(run_id)
            try:
                snapshot = manager.get_run(run_id)
                if snapshot is not None:
                    yield f"data: {json.dumps({'type': 'snapshot', 'run': snapshot.detail()}, ensure_ascii=False)}\n\n"
                    if snapshot.status in {"completed", "completed_with_errors", "failed"}:
                        return

                while True:
                    try:
                        item = await asyncio.to_thread(sub_q.get, True, 15.0)
                    except queue.Empty:
                        yield ": keep-alive\n\n"
                        current = manager.get_run(run_id)
                        if current and current.status in {"completed", "completed_with_errors", "failed"}:
                            yield f"data: {json.dumps({'type': 'done', 'run': current.summary()}, ensure_ascii=False)}\n\n"
                            return
                        continue

                    if item is None:
                        return
                    yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
                    if item.get("type") == "done":
                        return
            finally:
                manager.unsubscribe(run_id, sub_q)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        )

    @app.get("/api/tables")
    def list_tables() -> dict[str, Any]:
        manifest_path = cfg.output_dir / "schema_manifest.json"
        if not manifest_path.exists():
            return {"gerado_em": None, "tabelas": {}}
        return json.loads(manifest_path.read_text(encoding="utf-8"))

    @app.get("/api/tables/{table_name}/preview")
    def preview_table(
        table_name: str,
        limit: int = Query(default=50, ge=1, le=500),
    ) -> dict[str, Any]:
        if table_name not in TABLE_SCHEMAS:
            raise HTTPException(status_code=404, detail="Tabela desconhecida.")
        parquet_path = cfg.parquet_dir / f"{table_name}.parquet"
        csv_path = cfg.csv_dir / f"{table_name}.csv"
        if parquet_path.exists():
            df = pd.read_parquet(parquet_path)
        elif csv_path.exists():
            df = pd.read_csv(csv_path)
        else:
            return {"table": table_name, "columns": [c for c, _ in TABLE_SCHEMAS[table_name]], "rows": [], "total_rows": 0}

        total_rows = int(len(df))
        head = df.head(limit)
        records = json.loads(head.to_json(orient="records", force_ascii=False))
        return {
            "table": table_name,
            "columns": list(df.columns),
            "rows": records,
            "total_rows": total_rows,
        }

    @app.get("/api/tables/{table_name}/download")
    def download_table(
        table_name: str,
        fmt: str = Query(default="csv", pattern="^(csv|parquet)$"),
    ) -> FileResponse:
        if table_name not in TABLE_SCHEMAS:
            raise HTTPException(status_code=404, detail="Tabela desconhecida.")
        if fmt == "parquet":
            path = cfg.parquet_dir / f"{table_name}.parquet"
            media_type = "application/octet-stream"
        else:
            path = cfg.csv_dir / f"{table_name}.csv"
            media_type = "text/csv; charset=utf-8"

        if not path.exists():
            raise HTTPException(status_code=404, detail="Arquivo ainda não gerado. Execute o pipeline primeiro.")
        return FileResponse(path=str(path), filename=path.name, media_type=media_type)

    return app
