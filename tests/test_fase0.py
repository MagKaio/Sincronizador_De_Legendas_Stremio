"""Testes da Fase 0: manifest, rotas, seguranca basica e log dos campos."""

import logging

import pytest

import app as addon

TOKEN = "token-de-teste-seguro-1234567890"
HOST_CERTO = {"Host": "127.0.0.1:7000"}


@pytest.fixture()
def client():
    aplicacao = addon.create_app(TOKEN)
    return aplicacao.test_client()


def test_manifest_tem_os_campos_obrigatorios_e_cors(client):
    resposta = client.get(f"/{TOKEN}/manifest.json", headers=HOST_CERTO)

    assert resposta.status_code == 200
    assert resposta.headers["Access-Control-Allow-Origin"] == "*"

    manifest = resposta.get_json()
    assert manifest["id"] == "local.legendas.sincronizadas"
    assert manifest["version"] == "0.1.0"
    assert manifest["name"]
    assert manifest["description"]
    assert manifest["resources"] == ["subtitles"]
    assert manifest["types"] == ["movie", "series"]
    assert manifest["idPrefixes"] == ["tt"]
    assert manifest["catalogs"] == []


def test_subtitles_sem_extra_responde_lista_vazia(client):
    resposta = client.get(f"/{TOKEN}/subtitles/movie/tt0133093.json", headers=HOST_CERTO)

    assert resposta.status_code == 200
    assert resposta.get_json() == {"subtitles": []}
    assert resposta.headers["Access-Control-Allow-Origin"] == "*"


def test_subtitles_de_serie_com_id_composto(client):
    resposta = client.get(
        f"/{TOKEN}/subtitles/series/tt0944947:1:1.json", headers=HOST_CERTO
    )

    assert resposta.status_code == 200
    assert resposta.get_json() == {"subtitles": []}


def test_subtitles_com_extra_registra_campos_sem_token(client, caplog):
    url = (
        f"/{TOKEN}/subtitles/movie/tt0133093/"
        "videoHash=0123456789abcdef&videoSize=123456789&filename=Matrix.1999.mkv.json"
    )

    with caplog.at_level(logging.INFO, logger="addon"):
        resposta = client.get(url, headers=HOST_CERTO)

    assert resposta.status_code == 200
    assert resposta.get_json() == {"subtitles": []}

    mensagens = [registro.getMessage() for registro in caplog.records]
    assert any(
        "type=movie" in mensagem
        and "id=tt0133093" in mensagem
        and "videoHash=0123456789abcdef" in mensagem
        and "videoSize=123456789" in mensagem
        and "filename=Matrix.1999.mkv" in mensagem
        for mensagem in mensagens
    )
    assert all(TOKEN not in mensagem for mensagem in mensagens)


def test_campos_ausentes_aparecem_como_traco(client, caplog):
    with caplog.at_level(logging.INFO, logger="addon"):
        resposta = client.get(
            f"/{TOKEN}/subtitles/series/tt0944947:1:2.json", headers=HOST_CERTO
        )

    assert resposta.status_code == 200
    texto = "\n".join(registro.getMessage() for registro in caplog.records)
    assert "type=series" in texto
    assert "id=tt0944947:1:2" in texto
    assert "videoHash=-" in texto
    assert "videoSize=-" in texto
    assert "filename=-" in texto


def test_extra_usa_url_bruta_para_nao_quebrar_com_em_nome_de_arquivo(client, caplog):
    caminho_bruto = (
        f"/{TOKEN}/subtitles/movie/tt0133093/"
        "videoHash=abc123&filename=A%26B.mkv.json"
    )

    with caplog.at_level(logging.INFO, logger="addon"):
        resposta = client.get(
            caminho_bruto,
            headers=HOST_CERTO,
            environ_overrides={"RAW_URI": caminho_bruto, "REQUEST_URI": caminho_bruto},
        )

    assert resposta.status_code == 200
    texto = "\n".join(registro.getMessage() for registro in caplog.records)
    assert "videoHash=abc123" in texto
    assert "filename=A&B.mkv" in texto


def test_caracteres_de_controle_sao_limpos_no_log(client, caplog):
    caminho_bruto = (
        f"/{TOKEN}/subtitles/movie/tt0133093/filename=Ruim%09falso.mkv.json"
    )

    with caplog.at_level(logging.INFO, logger="addon"):
        resposta = client.get(
            caminho_bruto,
            headers=HOST_CERTO,
            environ_overrides={"RAW_URI": caminho_bruto, "REQUEST_URI": caminho_bruto},
        )

    assert resposta.status_code == 200
    mensagens = [registro.getMessage() for registro in caplog.records]
    assert any("filename=Ruim?falso.mkv" in mensagem for mensagem in mensagens)
    assert all("\t" not in mensagem for mensagem in mensagens)


def test_texto_para_log_remove_quebra_de_linha_e_limita_tamanho():
    assert addon._texto_para_log("Ruim\nfalso.mkv") == "Ruim?falso.mkv"
    assert addon._texto_para_log("") == "-"
    assert addon._texto_para_log(None) == "-"
    longo = addon._texto_para_log("a" * 500)
    assert longo.endswith("...(cortado)")
    assert len(longo) < 250


def test_token_errado_retorna_404_em_json_com_cors(client):
    resposta = client.get("/token-errado-1234567890/manifest.json", headers=HOST_CERTO)

    assert resposta.status_code == 404
    assert resposta.headers["Access-Control-Allow-Origin"] == "*"
    assert resposta.is_json
    assert resposta.get_json() == {"error": "não encontrado"}
    assert "<html" not in resposta.get_data(as_text=True).lower()


def test_token_errado_na_rota_de_subtitles_tambem_retorna_404(client):
    resposta = client.get("/outro-token-qualquer-123456/subtitles/movie/tt1.json", headers=HOST_CERTO)

    assert resposta.status_code == 404
    assert resposta.get_json() == {"error": "não encontrado"}


@pytest.mark.parametrize("host", ["exemplo.com", "127.0.0.1", "127.0.0.1:7001", ""])
def test_host_errado_retorna_403_em_json(client, host):
    resposta = client.get(f"/{TOKEN}/manifest.json", headers={"Host": host})

    assert resposta.status_code == 403
    assert resposta.headers["Access-Control-Allow-Origin"] == "*"
    assert resposta.get_json() == {"error": "host não permitido"}


def test_host_localhost_com_porta_maiusculo_e_aceito(client):
    resposta = client.get(f"/{TOKEN}/manifest.json", headers={"Host": "LOCALHOST:7000"})

    assert resposta.status_code == 200


def test_metodo_nao_permitido_retorna_json(client):
    resposta = client.post(f"/{TOKEN}/manifest.json", headers=HOST_CERTO)

    assert resposta.status_code == 405
    assert resposta.is_json
    assert resposta.get_json() == {"error": "método não permitido"}


def test_rota_inexistente_retorna_json(client):
    resposta = client.get(f"/{TOKEN}/pagina-que-nao-existe", headers=HOST_CERTO)

    assert resposta.status_code == 404
    assert resposta.get_json() == {"error": "não encontrado"}


def test_limite_de_60_requisicoes_por_minuto(client):
    for _ in range(60):
        resposta = client.get(f"/{TOKEN}/manifest.json", headers=HOST_CERTO)
        assert resposta.status_code == 200

    resposta = client.get(f"/{TOKEN}/manifest.json", headers=HOST_CERTO)
    assert resposta.status_code == 429
    assert resposta.headers["Access-Control-Allow-Origin"] == "*"
    assert resposta.headers["Retry-After"] == "60"
    assert "error" in resposta.get_json()


def test_manifest_nao_expoe_detalhes_internos(client):
    resposta = client.get(f"/{TOKEN}/manifest.json", headers=HOST_CERTO)
    corpo = resposta.get_data(as_text=True)

    assert TOKEN not in corpo
    assert "traceback" not in corpo.lower()


@pytest.mark.parametrize(
    "token_invalido",
    [
        "",
        "curto",
        "a" * 15,
        "a" * 129,
        "token com espaco 123456",
        "token/com/barra/123456",
        "token?interrogacao=123",
    ],
)
def test_token_invalido_e_rejeitado_na_criacao_do_app(token_invalido):
    with pytest.raises(ValueError):
        addon.create_app(token_invalido)


def test_main_recusa_iniciar_sem_addon_token(monkeypatch):
    monkeypatch.delenv("ADDON_TOKEN", raising=False)
    with pytest.raises(SystemExit) as erro:
        addon.main()
    assert "ADDON_TOKEN" in str(erro.value)
