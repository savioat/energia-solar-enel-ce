import os
from pathlib import Path

from enel_ce_solar.config import PipelineConfig, load_dotenv_if_present
from enel_ce_solar.doctor import run_diagnostics


def test_doctor_creates_directories_and_validates_environment(tmp_path: Path):
    base = tmp_path / "data"
    cfg = PipelineConfig(
        input_dir=base / "input",
        processed_dir=base / "processed",
        duplicates_dir=base / "duplicates",
        intermediate_dir=base / "intermediate",
        output_dir=base / "output",
    )

    report = run_diagnostics(cfg, download_models=False, port=18900)
    assert report["ok"] is True
    assert report["python"]["ok"] is True
    assert all(d["ok"] for d in report["dependencies"])
    assert all(d["ok"] for d in report["directories"])
    assert report["port"]["ok"] is True

    # Garante que todas as pastas esperadas foram criadas automaticamente
    for expected in (
        base / "input",
        base / "processed",
        base / "duplicates",
        base / "intermediate",
        base / "output" / "csv",
        base / "output" / "parquet",
        base / "output" / "runs",
    ):
        assert expected.is_dir()


def test_load_dotenv_if_present_respects_existing_env(tmp_path: Path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comentario\n"
        "ENEL_TEST_A=valor_a\n"
        "ENEL_TEST_B=\"valor com espacos\"\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("ENEL_TEST_A", raising=False)
    monkeypatch.setenv("ENEL_TEST_B", "ja_definido")

    load_dotenv_if_present(env_file)
    assert os.environ["ENEL_TEST_A"] == "valor_a"
    # Não sobrescreve variável já presente no SO
    assert os.environ["ENEL_TEST_B"] == "ja_definido"
