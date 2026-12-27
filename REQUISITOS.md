# Addon pessoal de legendas sincronizadas para Stremio

## Objetivo

Entregar legendas em português/inglês **sincronizadas** com o vídeo que está sendo assistido. Buscar legendas é apenas o meio. Uso pessoal, local, leve e seguro.

## Regras de trabalho para o agente

1. Implemente **uma fase por vez**. Ao final, explique como testar e **pare até eu confirmar**.
2. Não invente endpoints, campos ou códigos de idioma. Consulte a documentação oficial (Stremio Addon SDK, OpenSubtitles, SubDL, SubSource, alass). Se não conseguir consultar, avise.
3. Eu sou estudante: explique em português simples o que cada parte faz.
4. Nunca peça chaves no chat nem leia o arquivo `.env`. Crie um `.env.example` sem valores.
5. Dependências: `flask` e `requests` (`pytest` só para testes). Peça aprovação antes de adicionar outra.

## Fase 0: prova de conceito (obrigatória)

- Addon mínimo em Python/Flask, escutando só em `127.0.0.1:7000`.
- Manifest com `id`, `version`, `name`, `description`, `resources: ["subtitles"]`, `types: ["movie","series"]`, `idPrefixes: ["tt"]`, `catalogs: []`.
- Rotas: `/<token>/manifest.json`, `/<token>/subtitles/<type>/<id>.json` e `/<token>/subtitles/<type>/<id>/<extra>.json`.
- Cabeçalho CORS `Access-Control-Allow-Origin: *`.
- Registrar no terminal `type`, `id`, `videoHash`, `videoSize` e `filename` (sem registrar o token).
- Responder `{"subtitles": []}`.

**Aceite:** o addon instala no Stremio e eu testo de 5 a 10 vídeos problemáticos, anotando se o `videoHash` chega.

## Fase 1: OpenSubtitles e correspondência por hash

- Buscar por IMDb ID (e temporada/episódio em séries) e por `moviehash` quando houver `videoHash`.
- Aceitar apenas português (Brasil e Portugal) e inglês.
- Resultados com `moviehash_match` verdadeiro aparecem primeiro.
- Na lista, **não** chamar o endpoint de download (gasta cota). Só chamar quando eu clicar na legenda.
- Cada item tem `id`, `url`, `lang` e `label`.

**Aceite:** registrar quantos dos vídeos da Fase 0 têm correspondência por hash. Uma legenda escolhida aparece no player.

## Fase 2: sincronização (parte principal)

- Ferramenta: `alass`, com caminho definido em `ALASS_PATH`.
- Referência: legenda com `moviehash_match`, de preferência em inglês.
- Se já existir legenda em português com hash correspondente, oferecê-la direto, sem sincronizar.
- Caso contrário, sincronizar a legenda em português usando a referência.
- Sincronizar **somente quando eu clicar**, e guardar o resultado em cache (chave: `videoHash` + fonte + ID).
- Sempre oferecer também a versão original.
- Sem referência: não sincronizar e indicar isso no `label`.
- Se o `alass` falhar ou estourar 30 s, entregar a original.

Rótulos:

- `✔ Feita para este arquivo | <fonte> | <release>`
- `↻ Sincronizar por referência | <fonte> | <release>`
- `? Sem verificação | <fonte> | <release>`

**Aceite:** testar em pelo menos 3 vídeos com problema conhecido, conferindo início, meio e fim.

## Fase 3: SubDL e SubSource

- Consultar as fontes em paralelo (`ThreadPoolExecutor`). A falha de uma não derruba as outras.
- As fontes podem entregar ZIP: extrair em memória e escolher o episódio correto.
- Ordenar por semelhança entre o release e o `filename`.
- Máximo de 10 resultados por idioma e fonte.

**Aceite:** legendas das três fontes abrem e podem ser sincronizadas.

## Segurança (vale em todas as fases)

- Nunca `debug=True` nem `0.0.0.0`.
- Token secreto no caminho (`ADDON_TOKEN`) e verificação do cabeçalho `Host` (`127.0.0.1:7000` ou `localhost:7000`).
- Desligar o log de acesso padrão, que registraria o token.
- Rota de download: `/<token>/dl/<chave>.srt`. A chave é gerada pelo addon e **nunca** se aceita uma URL vinda da requisição.
- Requisições externas: só `https`, para uma lista fixa de domínios confirmados na documentação, sem credenciais na URL.
- `allow_redirects=False`; validar cada redirecionamento (máximo 3).
- Timeout `(3, 10)` e leitura em blocos com limite: 5 MB por resposta.
- ZIP: até 100 arquivos, 2 MB por legenda, taxa de compressão até 20×. Aceitar só `.srt` e `.vtt`. Rejeitar binários.
- Nunca usar nomes de arquivo vindos de fora ao gravar no disco.
- `alass` via `subprocess` com lista de argumentos, sem `shell=True`, com timeout e arquivos temporários apagados depois.
- `label`: remover caracteres de controle e limitar a 120 caracteres.
- Chaves só em variáveis de ambiente. `.env` e a pasta de cache no `.gitignore`.
- Não registrar chaves, tokens, cookies, URLs completas nem mensagens brutas de exceção de rede.
- Erros ao cliente em JSON (`{"error": "..."}`), sem stack trace.
- Limite de 60 requisições/min (HTTP 429).

## Leveza e cache

- Cache de buscas: TTL de 24 h, máximo de 200 itens; erros e resultados vazios por 10 min.
- Cache de legendas sincronizadas: em disco, máximo de 100 MB, apagando as mais antigas.
- Respeitar as cotas das APIs; ao receber 429, não repetir em sequência.
- Converter as legendas para UTF-8 (legendas em português costumam vir em Windows-1252).

## Testes mínimos

URL fora da lista, redirecionamento inválido, ZIP grande ou com `../`, arquivo binário, token errado, `Host` errado e falha do `alass`.

## Fora do escopo

Whisper ou IA, sincronização por áudio, tradução, interface web, banco de dados, Docker, catálogo e streams.
