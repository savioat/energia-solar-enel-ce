from __future__ import annotations

import json
import queue
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from enel_ce_solar.config import PipelineConfig, parse_password_candidates
from enel_ce_solar.pipeline import run_pipeline


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class RunRecord:
    run_id: str
    status: str  # queued | running | completed | completed_with_errors | failed
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    options: dict[str, Any] = field(default_factory=dict)
    total_files: int = 0
    processed_files: int = 0
    ok_count: int = 0
    partial_count: int = 0
    duplicate_count: int = 0
    ignored_count: int = 0
    error_count: int = 0
    current_file: str | None = None
    table_counts: dict[str, int] = field(default_factory=dict)
    error_message: str | None = None
    logs: list[dict[str, Any]] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "status": self.status,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "options": self.options,
            "total_files": self.total_files,
            "processed_files": self.processed_files,
            "ok_count": self.ok_count,
            "partial_count": self.partial_count,
            "duplicate_count": self.duplicate_count,
            "ignored_count": self.ignored_count,
            "error_count": self.error_count,
            "current_file": self.current_file,
            "table_counts": self.table_counts,
            "error_message": self.error_message,
            "log_count": len(self.logs),
        }

    def detail(self) -> dict[str, Any]:
        return asdict(self)


class RunManager:
    """Gerencia fila sequencial de execuções do pipeline, logs em tempo real e persistência em disco."""

    def __init__(self, base_config: PipelineConfig) -> None:
        self.base_config = base_config
        self.runs_dir = base_config.output_dir / "runs"
        self.runs_dir.mkdir(parents=True, exist_ok=True)

        self._lock = threading.RLock()
        self._runs: dict[str, RunRecord] = {}
        self._run_passwords: dict[str, list[str]] = {}
        self._subscribers: dict[str, list[queue.Queue[dict[str, Any] | None]]] = {}
        self._queue: queue.Queue[str] = queue.Queue()
        self._load_persisted_runs()

        self._worker = threading.Thread(
            target=self._worker_loop,
            name="enel-ce-run-worker",
            daemon=True,
        )
        self._worker.start()

    def _run_file(self, run_id: str) -> Path:
        return self.runs_dir / f"{run_id}.json"

    def _load_persisted_runs(self) -> None:
        if not self.runs_dir.exists():
            return
        for path in sorted(self.runs_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                record = RunRecord(**data)
                if record.status in {"queued", "running"}:
                    record.status = "failed"
                    record.error_message = "Execução interrompida por reinício do servidor."
                    record.finished_at = record.finished_at or _utc_now()
                    self._persist_run(record)
                self._runs[record.run_id] = record
            except Exception:
                continue

    def _persist_run(self, record: RunRecord) -> None:
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        tmp = self._run_file(record.run_id).with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(record.detail(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(self._run_file(record.run_id))

    def _broadcast(self, run_id: str, payload: dict[str, Any] | None) -> None:
        with self._lock:
            subs = list(self._subscribers.get(run_id, []))
        for sub_q in subs:
            try:
                sub_q.put_nowait(payload)
            except queue.Full:
                pass

    def subscribe(self, run_id: str) -> queue.Queue[dict[str, Any] | None]:
        sub_q: queue.Queue[dict[str, Any] | None] = queue.Queue(maxsize=500)
        with self._lock:
            self._subscribers.setdefault(run_id, []).append(sub_q)
        return sub_q

    def unsubscribe(self, run_id: str, sub_q: queue.Queue[dict[str, Any] | None]) -> None:
        with self._lock:
            subs = self._subscribers.get(run_id)
            if subs and sub_q in subs:
                subs.remove(sub_q)

    def enqueue(
        self,
        *,
        enable_ocr: bool = False,
        force_docling: bool = False,
        device: str = "auto",
        pdf_password: str | None = None,
        source_dir: str | None = None,
        move_source_files: bool = True,
    ) -> RunRecord:
        run_id = f"run-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
        candidates = parse_password_candidates(pdf_password)
        for base_pwd in self.base_config.pdf_passwords:
            if base_pwd not in candidates:
                candidates.append(base_pwd)
        # Fallback para variáveis de ambiente se nenhuma senha foi passada na requisição
        if not candidates:
            candidates = parse_password_candidates(None)

        cleaned_source = (source_dir or "").strip() or None

        record = RunRecord(
            run_id=run_id,
            status="queued",
            created_at=_utc_now(),
            options={
                "enable_ocr": enable_ocr,
                "force_docling": force_docling,
                "device": device,
                "source_dir": cleaned_source,
                "move_source_files": bool(move_source_files),
                "has_pdf_password": bool(candidates),
            },
            logs=[
                {
                    "ts": _utc_now(),
                    "level": "info",
                    "stage": "queued",
                    "message": "Execução adicionada à fila.",
                }
            ],
        )
        with self._lock:
            self._runs[run_id] = record
            if candidates:
                self._run_passwords[run_id] = candidates
            self._persist_run(record)
        self._queue.put(run_id)
        return record

    def list_runs(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._lock:
            ordered = sorted(
                self._runs.values(),
                key=lambda r: r.created_at,
                reverse=True,
            )
            return [r.summary() for r in ordered[:limit]]

    def get_run(self, run_id: str) -> RunRecord | None:
        with self._lock:
            return self._runs.get(run_id)

    def _worker_loop(self) -> None:
        while True:
            run_id = self._queue.get()
            try:
                self._execute_run(run_id)
            finally:
                self._queue.task_done()

    def _execute_run(self, run_id: str) -> None:
        with self._lock:
            record = self._runs.get(run_id)
            if record is None:
                return
            passwords = self._run_passwords.pop(run_id, [])
            record.status = "running"
            record.started_at = _utc_now()
            start_log = {
                "ts": record.started_at,
                "level": "info",
                "stage": "start",
                "message": "Iniciando execução do pipeline Docling -> Parquet/CSV.",
            }
            record.logs.append(start_log)
            self._persist_run(record)

        self._broadcast(run_id, {"type": "state", "run": record.summary(), "log": start_log})

        opts = record.options
        source_dir_opt = opts.get("source_dir")
        run_cfg = PipelineConfig(
            input_dir=self.base_config.input_dir,
            source_dir=Path(source_dir_opt).expanduser() if source_dir_opt else None,
            processed_dir=self.base_config.processed_dir,
            duplicates_dir=self.base_config.duplicates_dir,
            intermediate_dir=self.base_config.intermediate_dir,
            output_dir=self.base_config.output_dir,
            archive_processed=self.base_config.archive_processed,
            move_source_files=bool(opts.get("move_source_files", True)),
            enable_ocr=bool(opts.get("enable_ocr", self.base_config.enable_ocr)),
            enable_table_structure=self.base_config.enable_table_structure,
            force_docling=bool(opts.get("force_docling", False)),
            device=str(opts.get("device", self.base_config.device)),
            artifacts_path=self.base_config.artifacts_path,
            pdf_passwords=passwords,
            export_csv=self.base_config.export_csv,
            export_parquet=self.base_config.export_parquet,
            recursive=self.base_config.recursive,
        )

        def _on_event(event: dict[str, Any]) -> None:
            log_entry = {
                "ts": event.get("ts", _utc_now()),
                "level": event.get("level", "info"),
                "stage": event.get("stage", "info"),
                "message": event.get("message", ""),
            }
            with self._lock:
                record.logs.append(log_entry)
                if "total" in event:
                    record.total_files = int(event["total"])
                if "processed" in event:
                    record.processed_files = int(event["processed"])
                if "ok_count" in event:
                    record.ok_count = int(event["ok_count"])
                if "partial_count" in event:
                    record.partial_count = int(event["partial_count"])
                if "duplicate_count" in event:
                    record.duplicate_count = int(event["duplicate_count"])
                if "ignored_count" in event:
                    record.ignored_count = int(event["ignored_count"])
                if "error_count" in event:
                    record.error_count = int(event["error_count"])
                if event.get("stage") == "file_start":
                    record.current_file = event.get("file")
                elif event.get("stage") in {"file_done", "file_error", "done"}:
                    record.current_file = None
                if "table_counts" in event:
                    record.table_counts = dict(event["table_counts"])
                self._persist_run(record)
                summary = record.summary()

            self._broadcast(run_id, {"type": "state", "run": summary, "log": log_entry})

        try:
            result = run_pipeline(run_cfg, on_event=_on_event)
            with self._lock:
                record.total_files = result.pdf_count
                record.processed_files = result.pdf_count
                record.ok_count = result.ok_count
                record.partial_count = result.partial_count
                record.duplicate_count = result.duplicate_count
                record.ignored_count = result.ignored_count
                record.error_count = result.error_count
                record.current_file = None
                record.table_counts = {
                    k: int(v["linhas"]) for k, v in result.manifest["tabelas"].items()
                }
                record.status = (
                    "completed" if result.error_count == 0 else "completed_with_errors"
                )
                record.finished_at = _utc_now()
                self._persist_run(record)
                summary = record.summary()

            self._broadcast(run_id, {"type": "done", "run": summary})
        except Exception as exc:
            err_msg = f"{type(exc).__name__}: {exc}"
            fail_log = {
                "ts": _utc_now(),
                "level": "error",
                "stage": "failed",
                "message": f"Falha fatal na execução: {err_msg}",
            }
            with self._lock:
                record.status = "failed"
                record.error_message = err_msg
                record.current_file = None
                record.finished_at = _utc_now()
                record.logs.append(fail_log)
                self._persist_run(record)
                summary = record.summary()

            self._broadcast(run_id, {"type": "done", "run": summary, "log": fail_log})
        finally:
            self._broadcast(run_id, None)
