import socket
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from enel_ce_solar.config import PipelineConfig
from enel_ce_solar.web.app import create_app
from enel_ce_solar.web.server import find_available_port


def test_find_available_port_skips_occupied_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen(1)
        busy_port = busy.getsockname()[1]

        chosen = find_available_port("127.0.0.1", busy_port, strict=False)
        assert chosen > busy_port

        with pytest.raises(OSError):
            find_available_port("127.0.0.1", busy_port, strict=True)


def test_web_upload_run_logs_and_table_endpoints(tmp_path: Path, synthetic_enel_pdf):
    cfg = PipelineConfig(
        input_dir=tmp_path / "input",
        processed_dir=tmp_path / "processed",
        duplicates_dir=tmp_path / "duplicates",
        intermediate_dir=tmp_path / "intermediate",
        output_dir=tmp_path / "output",
        enable_ocr=False,
        enable_table_structure=True,
    )
    app = create_app(cfg)
    client = TestClient(app)

    # 1. Interface HTML e ativos estáticos
    res_index = client.get("/")
    assert res_index.status_code == 200
    assert "Energia Solar — Enel CE" in res_index.text
    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/static/app.js").status_code == 200

    # 2. Rejeita arquivo que não é PDF válido
    res_bad = client.post(
        "/api/files/upload",
        files=[("files", ("fake.pdf", b"nao-e-pdf", "application/pdf"))],
        data={"auto_run": "false"},
    )
    assert res_bad.status_code == 400

    # 3. Envia PDF sintético válido da Enel CE com execução automática
    pdf_path = synthetic_enel_pdf(tmp_path / "enel_upload.pdf")

    res_up = client.post(
        "/api/files/upload",
        files=[("files", ("enel_upload.pdf", pdf_path.read_bytes(), "application/pdf"))],
        data={"auto_run": "true", "enable_ocr": "false", "force_docling": "false"},
    )
    assert res_up.status_code == 200
    payload = res_up.json()
    assert len(payload["saved"]) == 1
    run_id = payload["run"]["run_id"]

    # 4. Aguarda conclusão da execução na fila de background
    deadline = time.monotonic() + 90.0
    final_run = None
    while time.monotonic() < deadline:
        res_run = client.get(f"/api/runs/{run_id}")
        assert res_run.status_code == 200
        run_detail = res_run.json()["run"]
        if run_detail["status"] in {"completed", "completed_with_errors", "failed"}:
            final_run = run_detail
            break
        time.sleep(0.25)

    assert final_run is not None, "Execução não terminou dentro do prazo."
    assert final_run["status"] == "completed"
    assert final_run["ok_count"] == 1
    assert final_run["error_count"] == 0
    assert len(final_run["logs"]) >= 4

    # 5. Lista arquivos (agora arquivado em uc/ano/mes/enel_uc_yyyymm.pdf), execuções, manifesto, prévia e downloads
    files_after = client.get("/api/files").json()["files"]
    assert len(files_after) == 1
    assert files_after[0]["filename"] == "20987654/2025/09/enel_20987654_202509.pdf"
    assert files_after[0]["scope"] == "processed"
    assert any(r["run_id"] == run_id for r in client.get("/api/runs").json()["runs"])

    tables_manifest = client.get("/api/tables").json()
    assert tables_manifest["tabelas"]["faturas"]["linhas"] == 1

    preview = client.get("/api/tables/faturas/preview?limit=10").json()
    assert preview["total_rows"] == 1
    assert preview["rows"][0]["uc"] == "20987654"

    dl_csv = client.get("/api/tables/faturas/download?fmt=csv")
    assert dl_csv.status_code == 200
    assert "20987654" in dl_csv.text

    dl_parquet = client.get("/api/tables/faturas/download?fmt=parquet")
    assert dl_parquet.status_code == 200
    assert dl_parquet.content[:4] == b"PAR1"

    # 6. Remoção segura de arquivo arquivado na hierarquia
    res_del = client.delete("/api/files/20987654/2025/09/enel_20987654_202509.pdf?scope=processed")
    assert res_del.status_code == 200
    assert client.get("/api/files").json()["files"] == []


def test_encrypted_pdf_with_password_and_no_secret_leak(tmp_path: Path, synthetic_enel_pdf):
    cfg = PipelineConfig(
        input_dir=tmp_path / "input",
        processed_dir=tmp_path / "processed",
        duplicates_dir=tmp_path / "duplicates",
        intermediate_dir=tmp_path / "intermediate",
        output_dir=tmp_path / "output",
        enable_ocr=False,
        enable_table_structure=True,
    )
    app = create_app(cfg)
    client = TestClient(app)

    # Verifica presença dos novos controles na UI
    html = client.get("/").text
    assert 'id="pdf-password"' in html
    assert 'id="btn-copy-logs"' in html

    secret_pwd = "12345"
    enc_pdf = synthetic_enel_pdf(tmp_path / "fatura_protegida.pdf", user_password=secret_pwd)

    # 1. Envia sem senha e executa -> deve orientar sobre senha
    res_up = client.post(
        "/api/files/upload",
        files=[("files", ("fatura_protegida.pdf", enc_pdf.read_bytes(), "application/pdf"))],
        data={"auto_run": "true"},
    )
    assert res_up.status_code == 200
    run1_id = res_up.json()["run"]["run_id"]

    deadline = time.monotonic() + 60.0
    run1 = None
    while time.monotonic() < deadline:
        r = client.get(f"/api/runs/{run1_id}").json()["run"]
        if r["status"] in {"completed", "completed_with_errors", "failed"}:
            run1 = r
            break
        time.sleep(0.2)

    assert run1 is not None
    assert run1["error_count"] == 1
    assert any("protegido por senha" in log["message"] for log in run1["logs"])

    # 2. Reexecuta informando CPF formatado (deve derivar o prefixo 12345 automaticamente)
    res_run2 = client.post(
        "/api/runs",
        json={"enable_ocr": False, "force_docling": False, "device": "auto", "pdf_password": "123.456.789-00"},
    )
    assert res_run2.status_code == 200
    run2_id = res_run2.json()["run"]["run_id"]

    deadline = time.monotonic() + 90.0
    run2 = None
    while time.monotonic() < deadline:
        r = client.get(f"/api/runs/{run2_id}").json()["run"]
        if r["status"] in {"completed", "completed_with_errors", "failed"}:
            run2 = r
            break
        time.sleep(0.25)

    assert run2 is not None
    assert run2["status"] == "completed"
    assert run2["ok_count"] == 1
    assert run2["error_count"] == 0
    assert run2["options"]["has_pdf_password"] is True

    # Garante que a senha não foi gravada no JSON de execução em disco
    persisted_text = (cfg.output_dir / "runs" / f"{run2_id}.json").read_text(encoding="utf-8")
    assert secret_pwd not in persisted_text
    assert "123.456.789-00" not in persisted_text

