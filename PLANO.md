# Plano — consulta de marcas no INPI

Ferramenta para pesquisar um nome na base pública de marcas do INPI e montar um parecer em PDF no formato dos relatórios da pasta `docs`. O código está em `app`. Login e senha não entram: a pesquisa anônima do próprio pePI abre a base.

## 1. O que a consulta ao site confirmou

Em 30/11/2026 a busca exata de `mila`, sem classe, devolveu **62 processos**, página 1 de 4. Os 16 primeiros processos coincidem com a imagem em `images`: do `002541653` (HORA LTDA, extinto) ao `822124289` (MILA DERIVADOS DE LEITE LTDA ME, arquivado).

O acesso anônimo é o link “Continuar....”, que chama `LoginController?action=login`. O reCAPTCHA aparece só no download de documentos. A lista e a ficha do processo vêm sem login. A ficha traz a especificação (“para assinalar …”) que o parecer cita.

Os relatórios em `docs` não são a tabela do site. Eles têm saudação, classes com a atividade do cliente, indicador Baixo / Médio / Alto, parecer por marca e classe, ressalva de que a decisão é do examinador, data em Ribeirão Preto e assinatura. O indicador e o texto jurídico continuam sendo revisão humana. A ferramenta preenche o fato e aplica uma régua explícita.

## 2. Protocolo HTTP

Base `https://busca.inpi.gov.br/pePI`. HTML em ISO-8859-1. Cookies `JSESSIONID` e `BUSCAID` seguem na sessão inteira.

1. `GET /jsp/marcas/Pesquisa_classe_basica.jsp` cria a sessão e mostra o login.
2. `GET /servlet/LoginController?action=login` entra sem usuário.
3. `GET` de novo do formulário, já com a sessão anônima.
4. `POST /servlet/MarcasServletController` com `Action=searchMarca`, `tipoPesquisa=BY_MARCA_CLASSIF_BASICA`, `marca`, `buscaExata` (`sim` ou `nao`), `classeInter` e `registerPerPage` (40; o formulário aceita 20, 40, 60, 80 ou 100).
5. Páginas seguintes: `Action=nextPageMarca&page=N`, na mesma sessão, antes de começar outra busca. Se uma página estourar o tempo três vezes, a busca segue incompleta e o parecer registra isso.
6. Ficha: `Action=detail&CodPedido={id}`.

Se a resposta voltar a ser a tela de login, a sessão é aberta de novo e o pedido se repete uma vez.

## 2.1 Ritmo, para não bloquear o IP

A varredura da Mila em classe 35 chegou a 20 páginas com pausa de 0,3 s. Esse ritmo fica de fora. O padrão agora é:

- **2,5 s** entre pedidos, com uma variação de até 0,8 s. Pausa menor que **1,5 s** é recusada e sobe para o mínimo.
- **100** processos por página, para fazer menos pedidos do que com 40.
- **3 páginas** por busca (até 300 processos). O que passar disso fica como leitura incompleta. Se a radical ficar incompleta e o indicador seria alto, ele cai para médio.
- **40 pedidos** no total da consulta. Ao chegar no teto, a ferramenta para e monta o parecer com o que já leu.
- **6 fichas** por classe, só as que entram na citação.
- Resposta **403, 429, 503** ou página de acesso negado: para na hora, sem nova tentativa, e pede para esperar alguns minutos.
- Falha de rede: uma nova tentativa, depois de 15 s. Não fica repetindo em sequência.

`--pausa`, `--max-paginas` e `--max-pedidos` existem, mas o piso da pausa não cede.

## 3. Etapas implementadas

### Etapa 1 — cliente

`app/inpi_marcas/client.py` abre a sessão anônima, pagina a busca e lê a ficha. O ritmo está na seção abaixo, para a consulta não disparar bloqueio de IP. Acento no nome vai em ISO-8859-1 (`Miliá` sai como `%E1`).

### Etapa 2 — leitura do HTML

`app/inpi_marcas/parse.py` tira da lista o número, a data, a apresentação (nominativa, mista, figurativa), o nome, a situação, o titular, a classe e o `CodPedido`. Da ficha tira a especificação, seja a de Nice (texto completo no bloco da especificação) ou a subclasse nacional antiga. Os testes usam o HTML real da consulta da Mila, em `app/tests/fixtures`.

### Etapa 3 — núcleo do nome e semelhança

`app/inpi_marcas/similarity.py`.

A busca exata usa o nome inteiro. A radical não usa o nome inteiro quando ele mistura o sinal com a atividade: em “Promov Empilhadeiras” o núcleo é `PROMOV`; em “Capitão Dalí”, `DALI`; em “ANJO behavior Institute”, `ANJO`. Assim a pesquisa não vira a lista de todo o segmento.

Um processo conta como **idêntico** quando, tirando acento e símbolo, o nome é o mesmo (`MILÀ` e `mila+` contam como Mila; `MILA KIDS` não).

Conta como **semelhante** quando algum token do nome encontrado está a no máximo uma edição do núcleo, depois de colapsar letra repetida, e a diferença fica na última letra. `MILLIA` entra (`MILIA`, uma letra no fim). `MILAN` entra (uma letra no fim). `MILANO`, `CAMILA` e `DORAMILA` ficam de fora. `MIRA`, que sairia de `MIRRA` só por trocar uma letra no meio, também fica de fora. `PROMÓVEL` fica de fora: são duas letras a mais.

A ferramenta não inventa radical fonético. `ANJO` não busca sozinho `ANA`. Para isso existe `--radical ANA`.

### Etapa 4 — régua de viabilidade

`app/inpi_marcas/analyze.py`, por marca e por classe.

Situação **ativa**: texto com “em vigor”. **Inativa**: extinto, arquivado, indeferido, nulo, cancelado, caduco. O resto fica **pendente**.

- **Baixo** — há idêntica ativa ou pendente na classe, ou há três ou mais semelhantes ativas ou pendentes.
- **Médio** — não há idêntica viva, e há uma ou duas semelhantes vivas.
- **Alto** — não há idêntica nem semelhante viva. Extinto e indeferido aparecem no texto e não derrubam o indicador.

Se a radical passar de `--max-paginas` e o indicador seria alto, ele cai para médio e o parecer diz que a leitura ficou incompleta.

A lista do pePI às vezes devolve processo de outra classe no meio da busca filtrada. Entra na régua só a linha cujo rótulo de classe Nice é a classe pedida. Registro antigo, só com classe nacional (`29 : 40`, por exemplo), não é tratado como se fosse a classe Nice pesquisada.

Marca idêntica em vigor **fora** das classes pedidas não muda o indicador. Entra num parágrafo à parte, no mesmo espírito do relatório da AQA Web.

### Etapa 5 — ficha e parecer

Depois das listas, a ferramenta lê a ficha só dos processos citados (até seis por classe, ativos e pendentes primeiro) e coloca a especificação no texto, no formato “para assinalar …”.

### Etapa 6 — PDF e JSON

`app/inpi_marcas/pdf_report.py` gera o parecer: saudação, classes, tabela com o marcador Baixo / Médio / Alto, resultado por classe, parágrafo de encerramento, ressalva do examinador, cidade, data e assinatura. O anexo lista os processos que entraram na régua. Uma linha no fim avisa que o indicador é da régua automática e deve ser conferido antes do envio.

O JSON ao lado do PDF guarda totais, núcleos, processos e o parecer, para ajuste sem reler o HTML.

### Etapa 7 — testes

Sem rede: lista da Mila (62 processos, primeiro `002541653`), ficha nacional, ficha Nice, semelhança, régua e geração do PDF. Com rede: o comando da seção 5.

## 4. Como executar

Python 3.9 ou superior. O ReportLab 5 pede 3.10; neste ambiente o requisito fica na série 4.

```bash
cd app
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python consultar.py \
  --destinatario "Prezada, Sra. Greice" \
  --marca Mila \
  --classe "25:Roupas, calçados e chapelaria." \
  --classe "35:Serviços de comércio (lojas físicas e online), marketing, publicidade, administração de empresas."
```

O PDF e o JSON saem em `saida/`, na raiz do repositório. `--saida` troca o caminho. `--marca` e `--classe` repetem. `--radical` acrescenta um radical. `--consultor`, `--cargo` e `--cidade` têm o padrão dos relatórios de `docs` (Gustavo Silva, Consultor Comercial, Ribeirão Preto).

```bash
python -m unittest discover -s tests -v
```

## 5. Verificação ao vivo

Em 30/11/2026, o comando da seção 4, com pausa de 0,3 s:

- busca exata de `Mila` sem classe: **62 processos**, os mesmos da imagem em `images`
- classe 25, exata: 5 processos, todos na classe 25; radical `MILA`: 463, lidos por completo
- classe 35, exata: o pePI devolveu 25 linhas; 9 estão de fato na classe 35; radical `MILA`: 1585, leitura parada em 20 de 40 páginas
- indicador: **Baixo** nas duas classes
- na 25, o obstáculo citado é `mila+`, processo `913384950`, em vigor, para vestuário
- na 35, o obstáculo citado é `MILA`, processo `903268965`, em vigor, da CAFÉ MILA
- o PDF e o JSON ficaram em `saida/mila-busca-marcas.pdf` e `saida/mila-busca-marcas.json`

Os testes locais passaram, sem rede: lista, fichas, semelhança, régua, PDF e o piso de pausa. A pausa de 0,3 s dessa verificação foi aposentada; o padrão passou a ser o da seção 2.1.

## 6. Limites

- A base publica o que está na RPI. A ficha antiga da MILA, por exemplo, dizia dados até 24/11/2026.
- O HTML do pePI é antigo e pode mudar sem aviso. O teste da lista da Mila segura o parser.
- Variante com duas letras a mais (`MILANO`, `PROMÓVEL`) não entra sozinha. Se o caso pedir, o radical vai em `--radical`.
- Fonética do tipo `ANJO` / `ANA` ou `CAVALO` / `KAVAL` não é gerada. O radical extra é manual.
- A régua não lê oposição, conjunto gráfico nem afinidade fina de especificação. O indicador é ponto de partida, não a palavra do examinador.
- Documento e inteiro teor continuam atrás do captcha e do login. Esta versão não baixa PDF de processo.

## 8. WhatsApp Flow

A pasta `whatsapp/` é o canal. O JSON do formulário está em `whatsapp/flow/busca-marcas.json` (Flow versão 7.2). O id publicado na Meta entra em `WHATSAPP_FLOW_ID`.

O formulário tem duas telas e não tem endpoint próprio. A Meta não chama este app enquanto a pessoa preenche. Ao concluir, a resposta volta como mensagem `nfm_reply` para o webhook oficial, que continua no outro servidor de WhatsApp.

A ligação entre os dois é um encaminhamento. O servidor de WhatsApp, ao reconhecer essa resposta, faz `POST https://inpi.solucoesdigitais.io/consulta` com o telefone de quem pediu e o JSON do Flow. O header `X-Inpi-Token` leva o `INPI_FORWARD_TOKEN`. Este app responde na hora e segue a consulta em segundo plano. Quando o PDF fica pronto, sobe o arquivo na Graph API e envia a mensagem de documento para esse telefone.

## 9. Docker e o domínio

O serviço sobe com Docker Compose, atrás do Nginx Proxy Manager. O hostname público é `inpi.solucoesdigitais.io`. O container escuta a porta 8000 só na rede Docker do proxy, com o nome `inpi`. Essa porta não é publicada no host, porque a 8000 do servidor já pertence ao Portainer. Na VPS a rede existente é `nginx-proxy_default`.

```bash
cp .env.example .env
# preencher o token, o id do número e o INPI_FORWARD_TOKEN
# PROXY_NETWORK=nginx-proxy_default
docker compose up -d --build
```

O Nginx Proxy Manager precisa estar nessa mesma rede. No Proxy Host:

- Domain: `inpi.solucoesdigitais.io`
- Scheme: `http`
- Forward Hostname: `inpi`
- Forward Port: `8000`
- SSL com Let's Encrypt e Force SSL

Se a rede do proxy tiver outro nome, `PROXY_NETWORK` no `.env` aponta para ela.

O webhook oficial da Meta permanece no servidor de WhatsApp. Este domínio só recebe o encaminhamento em `POST /consulta`.

O `.env` guarda o que a Graph API usa para encaminhar o relatório:

- `WHATSAPP_TOKEN`: token do sistema, com permissão de enviar mensagens
- `WHATSAPP_PHONE_NUMBER_ID`: id do número que envia o PDF
- `WHATSAPP_APP_SECRET`: valida `X-Hub-Signature-256`. Sem ele, o endereço público aceitaria um POST qualquer e a consulta no INPI dispararia
- `GRAPH_VERSION`: padrão `v21.0`
- `WHATSAPP_FLOW_ID`: o formulário publicado

Os PDFs ficam em `saida/whatsapp` no host, montado no container. A checagem de vida do container é `GET /health`.

## 10. Fora desta versão

Tela web, login do escritório, desenho da marca, busca por titular e sugestão automática de radicais fonéticos.
