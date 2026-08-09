# Orquestrador Central

Esqueleto inicial do sistema que vai receber backups (e depois updates de
plugin) dos sites WordPress da My Marketing, sem que os sites nunca
falem diretamente com o Google Drive.

## Estrutura

```
orquestrador/
├── main.py           # ponto de entrada - inicia o FastAPI
├── database.py        # SQLite: tabelas clients e backups
├── security.py         # validação da API key de cada cliente
├── schemas.py           # modelos Pydantic (validação de dados)
├── telegram_bot.py       # bot de controle remoto
├── routers/
│   ├── backup.py         # POST /backup/upload - recebe os arquivos
│   └── admin.py            # cadastro de clientes, status, revogação
├── requirements.txt
└── .env.example
```

## Como rodar local (fase de teste, antes da VPS)

```bash
pip install -r requirements.txt
cp .env.example .env
# edite o .env com sua MASTER_KEY

uvicorn main:app --reload
```

Abre `http://localhost:8000/docs` - o FastAPI gera uma interface
interativa automática onde dá pra testar todos os endpoints sem
precisar escrever nenhum código de teste.

## Fluxo pra testar o cadastro de um cliente

1. No `/docs`, abre `POST /admin/clients`, manda o header
   `x-master-key` com o valor do seu `.env`, e no corpo `{"name": "Limpeza com Zelo"}`.
2. A resposta te dá a `api_key` gerada pra esse cliente - é ela que
   vai no site WordPress dele (na próxima etapa, no mu-plugin).
3. Testa `POST /backup/upload` mandando um arquivo qualquer com o
   header `x-api-key` = a key que você recebeu.
4. Confere em `GET /admin/status` (com a master key) se o backup
   apareceu registrado.

## O que falta (próximas etapas, nesta ordem)

1. **Integração com Google Drive** - função que pega o arquivo da pasta
   `staging/` e sobe pro Drive via Service Account, depois apaga a
   cópia local.
2. **Retenção GFS** - rotina que aplica a política (7 diários + 4
   semanais) e apaga os backups antigos no Drive.
3. **mu-plugin no WordPress** - script que roda via WP-Cron, gera o
   dump do banco + zip dos arquivos, e manda pro `/backup/upload` com
   a API key do site.
4. **Deploy na VPS Oracle** - subir esse mesmo código lá, trocar
   `localhost` pelo domínio/IP real no bot e no mu-plugin.
5. **Bot do Telegram real** - criar o bot via @BotFather, preencher
   `TELEGRAM_BOT_TOKEN` no `.env`, testar os comandos.

## Notas de segurança

- `.env` nunca vai pro Git - já devia ter um `.gitignore` com essa
  linha antes do primeiro commit.
- A `MASTER_KEY` é o que protege o `/admin/*` - se vazar, quem tiver
  ela pode revogar todos os clientes. Trata como senha de root.
- Cada cliente só tem acesso ao próprio `/backup/upload` - a API key
  dele não abre nenhum endpoint administrativo.
