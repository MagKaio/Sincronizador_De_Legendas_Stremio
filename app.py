"""Addon pessoal de legendas sincronizadas para Stremio - Fase 0 (prova de conceito).

Nesta fase o addon apenas:
- serve o manifest em /<token>/manifest.json;
- recebe pedidos de legenda em /<token>/subtitles/...;
- registra no terminal os dados enviados pelo Stremio (sem registrar o token);
- responde sempre {"subtitles": []}.

Nenhuma fonte externa de legendas e nenhum download são feitos ainda.
"""

from __future__ import annotations

import logging
import os
import re
import threading
import time
from collections import deque
from urllib.parse import parse_qsl

from flask import Flask, Response, jsonify, request
from werkzeug.exceptions import HTTPException
from werkzeug.serving import WSGIRequestHandler

# O addon escuta somente no endereço local e na porta fixa.
HOST = "127.0.0.1"
PORT = 7000

# Cabeçalho Host aceito: apenas o endereço local e a porta do addon.
HOSTS_PERMITIDOS = frozenset({f"{HOST}:{PORT}", f"localhost:{PORT}"})

# Limite de segurança: no máximo 60 requisições a cada 60 segundos.
LIMITE_REQUISICOES = 60
JANELA_REQUISICOES_SEGUNDOS = 60.0

# O token vem da variável de ambiente ADDON_TOKEN.
# Restringimos os caracteres para ele caber com segurança no caminho da URL.
TOKEN_TAMANHO_MIN = 16
TOKEN_TAMANHO_MAX = 128
TOKEN_REGEX = re.compile(
    rf"^[A-Za-z0-9_-]{{{TOKEN_TAMANHO_MIN},{TOKEN_TAMANHO_MAX}}}$"
)

# Manifest no formato do protocolo de addons do Stremio.
MANIFEST = {
    "id": "local.legendas.sincronizadas",
    "version": "0.1.0",
    "name": "Legendas Sincronizadas (local)",
    "description": "Addon pessoal local para legendas em português e inglês.",
    "resources": ["subtitles"],
    "types": ["movie", "series"],
    "idPrefixes": ["tt"],
    "catalogs": [],
}

log = logging.getLogger("addon")


def validar_token(token: object) -> str:
    """Confere se o token existe e tem formato seguro. Não mostra o valor na mensagem."""
    if not isinstance(token, str) or not TOKEN_REGEX.fullmatch(token):
        raise ValueError(
            "ADDON_TOKEN ausente ou inválido. Use de 16 a 128 caracteres "
            "entre letras, números, '-' e '_'."
        )
    return token


class LimiteRequisicoes:
    """Conta requisições em uma janela deslizante de tempo (em memória)."""

    def __init__(self, limite: int, janela_segundos: float) -> None:
        self.limite = limite
        self.janela_segundos = janela_segundos
        self._instantes: deque[float] = deque()
        self._trava = threading.Lock()

    def permitir(self) -> bool:
        agora = time.monotonic()
        inicio_da_janela = agora - self.janela_segundos
        with self._trava:
            while self._instantes and self._instantes[0] <= inicio_da_janela:
                self._instantes.popleft()
            if len(self._instantes) >= self.limite:
                return False
            self._instantes.append(agora)
            return True


class RequestHandlerSemLog(WSGIRequestHandler):
    """Desliga o log padrão do servidor, que registraria a URL com o token."""

    def log_request(self, code: object = "-", size: object = "-") -> None:
        return

    def log_error(self, format: str, *args: object) -> None:
        # Erros do meu código são tratados e registrados sem detalhes sensíveis.
        return


# Caracteres de controle não podem ir para o terminal (evitam forjar linhas de log).
_CARACTERES_DE_CONTROLE = re.compile(r"[\x00-\x1f\x7f-\x9f]+")


def _texto_para_log(valor: object, limite: int = 200) -> str:
    """Limpa e limita um valor antes de mostrá-lo no terminal."""
    if valor is None:
        return "-"
    texto = _CARACTERES_DE_CONTROLE.sub("?", str(valor)).strip()
    if not texto:
        return "-"
    if len(texto) > limite:
        texto = texto[:limite] + "...(cortado)"
    return texto


def _extra_bruto_da_requisicao() -> str | None:
    """Pega o trecho <extra> ainda codificado na URL original.

    O Stremio pode codificar um '&' dentro do nome do arquivo como %26.
    Se usássemos apenas o valor já decodificado, o '&' viraria separador de
    parâmetros. O SDK oficial faz o mesmo: lê a URL bruta e só depois decodifica.
    """
    uri_bruta = request.environ.get("RAW_URI") or request.environ.get("REQUEST_URI")
    if not uri_bruta:
        return None
    caminho = uri_bruta.split("?", 1)[0]
    segmento = caminho.rsplit("/", 1)[-1]
    if segmento.endswith(".json"):
        segmento = segmento[:-5]
    return segmento


def _ler_extra() -> dict[str, str]:
    """Lê os parâmetros extras (videoHash, videoSize, filename, ...)."""
    texto_extra = _extra_bruto_da_requisicao()
    if texto_extra is None:
        # Fallback para testes que não informam a URI bruta.
        texto_extra = (request.view_args or {}).get("extra", "") or ""
    return dict(parse_qsl(texto_extra, keep_blank_values=True))


def _registrar_pedido(tipo: str, id_video: str, extra: dict[str, str]) -> None:
    """Registra no terminal os cinco campos pedidos, sem o token."""
    log.info(
        "legenda | type=%s | id=%s | videoHash=%s | videoSize=%s | filename=%s",
        _texto_para_log(tipo),
        _texto_para_log(id_video),
        _texto_para_log(extra.get("videoHash")),
        _texto_para_log(extra.get("videoSize")),
        _texto_para_log(extra.get("filename")),
    )


def _resposta_erro(mensagem: str, status: int) -> Response:
    resposta = jsonify({"error": mensagem})
    resposta.status_code = status
    return resposta


def create_app(token: str) -> Flask:
    """Cria a aplicação Flask. O token é validado antes de qualquer rota existir."""
    validar_token(token)

    app = Flask(__name__)
    app.json.ensure_ascii = False
    app.json.sort_keys = False

    limite = LimiteRequisicoes(LIMITE_REQUISICOES, JANELA_REQUISICOES_SEGUNDOS)

    @app.before_request
    def verificar_host_e_limite() -> Response | None:
        # 1) Só aceita requisições destinadas a 127.0.0.1:7000 ou localhost:7000.
        host = (request.headers.get("Host") or "").strip().lower()
        if host not in HOSTS_PERMITIDOS:
            return _resposta_erro("host não permitido", 403)

        # 2) No máximo 60 requisições por minuto.
        if not limite.permitir():
            resposta = _resposta_erro(
                "muitas requisições; tente novamente em instantes", 429
            )
            resposta.headers["Retry-After"] = str(int(JANELA_REQUISICOES_SEGUNDOS))
            return resposta

        return None

    @app.after_request
    def adicionar_cabecalhos(resposta: Response) -> Response:
        # CORS obrigatório no protocolo de addons do Stremio.
        resposta.headers["Access-Control-Allow-Origin"] = "*"
        resposta.headers.setdefault("Cache-Control", "no-store")
        resposta.headers.setdefault("X-Content-Type-Options", "nosniff")
        return resposta

    @app.errorhandler(HTTPException)
    def tratar_erro_http(erro: HTTPException) -> tuple[Response, int]:
        mensagens = {
            403: "proibido",
            404: "não encontrado",
            405: "método não permitido",
        }
        status = erro.code or 500
        return _resposta_erro(mensagens.get(status, "erro na requisição"), status)

    @app.errorhandler(Exception)
    def tratar_erro_interno(_erro: Exception) -> tuple[Response, int]:
        # Nunca devolve stack trace ao cliente nem registra detalhes sensíveis.
        log.error("erro interno ao processar uma requisição")
        return _resposta_erro("erro interno", 500)

    def responder_subtitulos(
        tipo: str, id_video: str, extra: dict[str, str]
    ) -> Response:
        _registrar_pedido(tipo, id_video, extra)
        return jsonify({"subtitles": []})

    @app.get(f"/{token}/manifest.json")
    def manifest() -> Response:
        return jsonify(MANIFEST)

    @app.get(f"/{token}/subtitles/<tipo>/<id_video>.json")
    def subtitles_sem_extra(tipo: str, id_video: str) -> Response:
        return responder_subtitulos(tipo, id_video, {})

    @app.get(f"/{token}/subtitles/<tipo>/<id_video>/<path:extra>.json")
    def subtitles_com_extra(tipo: str, id_video: str, extra: str) -> Response:
        # O parâmetro 'extra' da rota é decodificado pelo Flask; para não quebrar
        # nomes de arquivo com '&', lemos novamente a partir da URL bruta.
        return responder_subtitulos(tipo, id_video, _ler_extra())

    return app


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )

    token = os.environ.get("ADDON_TOKEN", "")
    try:
        validar_token(token)
    except ValueError as erro:
        raise SystemExit(f"Erro: {erro}")

    app = create_app(token)

    log.info("Addon local ouvindo somente em http://%s:%s", HOST, PORT)
    log.info(
        "Para instalar no Stremio use http://%s:%s/<ADDON_TOKEN>/manifest.json "
        "(troque <ADDON_TOKEN> pelo valor da variável de ambiente).",
        HOST,
        PORT,
    )

    app.run(
        host=HOST,
        port=PORT,
        debug=False,  # nunca usar debug=True
        use_reloader=False,
        threaded=True,
        load_dotenv=False,  # o app não lê arquivo .env
        request_handler=RequestHandlerSemLog,
    )


if __name__ == "__main__":
    main()
