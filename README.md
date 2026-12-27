# Legendas Sincronizadas para Stremio (local)

Addon pessoal, local e leve para legendas em português/inglês no Stremio.

**Status:** Fase 0 concluída (prova de conceito). As fases 1 a 3 ainda não foram implementadas.

## O que a Fase 0 faz

- Sobe um servidor Flask **somente** em `127.0.0.1:7000`.
- Serve o manifest em `/<token>/manifest.json`.
- Recebe pedidos de legenda em `/<token>/subtitles/<type>/<id>.json` e
  `/<token>/subtitles/<type>/<id>/<extra>.json`.
- Mostra no terminal os campos `type`, `id`, `videoHash`, `videoSize` e `filename`
  (sem mostrar o token).
- Responde sempre `{"subtitles": []}`.
- Aplica as regras de segurança que valem para todas as fases:
  token secreto no caminho, verificação do cabeçalho `Host`, CORS `*`,
  log de acesso desligado, limite de 60 requisições/min, erros em JSON,
  sem `debug=True`, sem `0.0.0.0`.

## Requisitos

- Python 3.10 ou mais novo (testado com Python 3.13).
- Stremio Desktop (ou Web) para instalar o addon.

## Instalação das dependências

No PowerShell, dentro da pasta do projeto:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Se preferir ativar o ambiente virtual antes:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

> Se o PowerShell bloquear o script `Activate.ps1`, use os comandos com
> `.\.venv\Scripts\python.exe` diretamente, como no primeiro bloco.

## Configurar o token

O token vem **apenas** da variável de ambiente `ADDON_TOKEN`. O app não lê o
arquivo `.env` e não há nenhum valor secreto no código ou no `.env.example`.

1. Gere um token aleatório (copie o resultado, mas não compartilhe):

   ```powershell
   .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

2. Defina a variável no terminal em que o addon vai rodar:

   ```powershell
   $env:ADDON_TOKEN = "cole-aqui-o-token-gerado"
   ```

   O token precisa ter de 16 a 128 caracteres, usando letras, números, `-` ou `_`.
   Essa variável vale só para a janela atual do PowerShell. Se fechar o terminal,
   defina de novo antes de rodar o app.

## Rodar o addon

```powershell
.\.venv\Scripts\python.exe app.py
```

Saída esperada (sem o token):

```text
HH:MM:SS INFO Addon local ouvindo somente em http://127.0.0.1:7000
HH:MM:SS INFO Para instalar no Stremio use http://127.0.0.1:7000/<ADDON_TOKEN>/manifest.json ...
```

Deixe esse terminal aberto. Para parar, pressione `Ctrl+C`.

## Testar com o navegador ou curl

Troque `<TOKEN>` pelo valor de `ADDON_TOKEN`.

```powershell
# Manifest
curl.exe "http://127.0.0.1:7000/<TOKEN>/manifest.json"

# Pedido de legenda com os campos extra
curl.exe "http://127.0.0.1:7000/<TOKEN>/subtitles/movie/tt0133093/videoHash=0123456789abcdef&videoSize=123456789&filename=Matrix.1999.mkv.json"

# Pedido sem extra
curl.exe "http://127.0.0.1:7000/<TOKEN>/subtitles/series/tt0944947:1:1.json"
```

No terminal do addon deve aparecer uma linha parecida com:

```text
legenda | type=movie | id=tt0133093 | videoHash=0123456789abcdef | videoSize=123456789 | filename=Matrix.1999.mkv
```

Testes de segurança pelo terminal:

```powershell
# Token errado -> 404 em JSON
curl.exe -i "http://127.0.0.1:7000/token-errado-qualquer-123456/manifest.json"

# Host errado -> 403 em JSON
curl.exe -i -H "Host: exemplo.com" "http://127.0.0.1:7000/<TOKEN>/manifest.json"
```

## Instalar no Stremio

1. Com o addon rodando, abra o Stremio.
2. Vá em **Addons** (ou **Complementos**) e cole a URL abaixo na barra de busca
   de addons (o Stremio aceita URL de manifest), trocando `<TOKEN>` pelo seu token:

   ```text
   http://127.0.0.1:7000/<TOKEN>/manifest.json
   ```

   O Stremio aceita addons locais em `http://127.0.0.1`.
3. O addon **"Legendas Sincronizadas (local)"** deve aparecer; clique em **Instalar**.
4. Abra um filme ou episódio de série (com ID IMDb `tt...`) e abra o menu de
   legendas do player. O Stremio vai chamar o addon, e cada chamada aparece no
   terminal do addon.

> A lista de legendas ainda aparece vazia nesta fase; o objetivo é só confirmar
> que o Stremio instalou o addon e quais campos (`videoHash`, `videoSize`,
> `filename`) chegam em cada vídeo.

Para a validação da Fase 0: teste de 5 a 10 vídeos problemáticos e anote, para
cada um, a linha registrada no terminal — principalmente se `videoHash` veio
diferente de `-`.

## Rodar os testes automatizados

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Os testes cobrem: manifest, rotas com e sem extra, CORS, registro dos campos sem
vazar o token, limpeza de caracteres de controle, token errado, `Host` errado,
limite de 60 requisições/min, erros em JSON e validação do `ADDON_TOKEN`.

## Arquivos

| Arquivo | Função |
| --- | --- |
| `app.py` | Servidor Flask da Fase 0 |
| `requirements.txt` | Dependências do addon (`flask`, `requests`) |
| `requirements-dev.txt` | Dependências de teste (`pytest`) |
| `.env.example` | Modelo sem valores da variável `ADDON_TOKEN` |
| `.gitignore` | Ignora `.env`, `.venv/` e a pasta `cache/` |
| `tests/test_fase0.py` | Testes automatizados da Fase 0 |
| `REQUISITOS.md` | Requisitos gerais do projeto |

## Referências consultadas

- Stremio Addon SDK — protocolo: `docs/protocol.md`
- Stremio Addon SDK — manifest: `docs/api/responses/manifest.md`
- Stremio Addon SDK — subtitles: `docs/api/responses/subtitles.md`
- Stremio Addon SDK — `defineSubtitlesHandler`: campos `videoHash`, `videoSize`, `filename`
- Stremio Addon SDK — `src/getRouter.js`: leitura do `extra` pela URL bruta
- Stremio Addon SDK — `docs/testing.md`: instalação por `127.0.0.1`
