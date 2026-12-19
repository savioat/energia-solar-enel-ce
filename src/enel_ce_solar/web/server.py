from __future__ import annotations

import argparse
import socket
import threading
import webbrowser
from pathlib import Path

import uvicorn

from enel_ce_solar.config import PipelineConfig, load_dotenv_if_present, parse_password_candidates
from enel_ce_solar.web.app import create_app


def find_available_port(
    host: str,
    preferred_port: int,
    *,
    strict: bool = False,
    max_attempts: int = 100,
) -> int:
    """Retorna a porta desejada se estiver livre, ou busca a próxima porta livre."""
    attempts = 1 if strict else max(1, max_attempts)
    last_error: OSError | None = None

    for offset in range(attempts):
        candidate = preferred_port + offset
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((host, candidate))
                return candidate
            except OSError as exc:
                last_error = exc

    raise OSError(
        f"Não foi possível encontrar porta livre em {host} a partir de {preferred_port}: {last_error}"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="enel-web",
        description="Inicia a interface web para envio de PDFs da Enel CE e monitoramento de execuções e logs.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Endereço de escuta (padrão: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=8000, help="Porta HTTP preferencial (padrão: 8000).")
    parser.add_argument(
        "--strict-port",
        action="store_true",
        help="Falha em vez de escolher outra porta caso --port já esteja em uso.",
    )
    parser.add_argument("--input", type=Path, default=Path("data/input"), help="Pasta de entrada dos PDFs.")
    parser.add_argument(
        "--processed",
        type=Path,
        default=Path("data/processed"),
        help="Pasta de faturas arquivadas com nome UC_VENCIMENTO.pdf.",
    )
    parser.add_argument(
        "--duplicates",
        type=Path,
        default=Path("data/duplicates"),
        help="Pasta de destino para PDFs duplicados ignorados.",
    )
    parser.add_argument(
        "--intermediate",
        type=Path,
        default=Path("data/intermediate"),
        help="Pasta de cache JSON/Markdown do Docling.",
    )
    parser.add_argument("--output", type=Path, default=Path("data/output"), help="Pasta de saída.")
    parser.add_argument(
        "--device",
        choices=("auto", "cpu", "cuda", "mps"),
        default="auto",
        help="Dispositivo de inferência do Docling.",
    )
    parser.add_argument(
        "--pdf-password",
        default=None,
        help="Senha padrão (ou senhas separadas por vírgula) para PDFs protegidos. Também lê ENEL_PDF_PASSWORDS.",
    )
    parser.add_argument(
        "--open-browser",
        action="store_true",
        help="Abre o dashboard automaticamente no navegador padrão após iniciar o servidor.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    load_dotenv_if_present()
    args = build_parser().parse_args(argv)
    chosen_port = find_available_port(args.host, args.port, strict=args.strict_port)
    if chosen_port != args.port:
        print(f"Aviso: porta {args.port} já está em uso. Usando porta livre {chosen_port}.")
    dashboard_url = f"http://{args.host}:{chosen_port}/dashboard"
    print(f"Dashboard:     {dashboard_url}")
    print(f"Upload e Logs: http://{args.host}:{chosen_port}/")

    cfg = PipelineConfig(
        input_dir=args.input,
        processed_dir=args.processed,
        duplicates_dir=args.duplicates,
        intermediate_dir=args.intermediate,
        output_dir=args.output,
        device=args.device,
        pdf_passwords=parse_password_candidates(args.pdf_password),
    )
    app = create_app(cfg)
    if args.open_browser:
        threading.Timer(1.2, lambda: webbrowser.open(dashboard_url)).start()
    uvicorn.run(app, host=args.host, port=chosen_port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
