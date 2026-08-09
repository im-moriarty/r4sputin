"""
Bot de controle via Telegram - seu painel remoto do orquestrador.

Comandos disponiveis:
    /status          - mostra todos os clientes e o ultimo backup de cada
    /revogar <id>    - desativa um cliente especifico
    /revogar_tudo    - desativa TODOS os clientes (botao de emergencia)
    /restaurar <id>  - reativa um cliente revogado

Roda separado da API principal:
    python telegram_bot.py

Precisa da API (main.py) rodando ao mesmo tempo, ja que o bot so
conversa com o orquestrador via HTTP - ele nao acessa o banco direto.
"""
import os

import requests
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

load_dotenv()

API_URL = "http://localhost:8000"
MASTER_KEY = os.getenv("MASTER_KEY")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ADMIN_CHAT_ID = os.getenv("TELEGRAM_ADMIN_CHAT_ID")

HEADERS = {"x-master-key": MASTER_KEY}


def _is_admin(update: Update) -> bool:
    """So responde comandos vindos do seu chat_id - ignora qualquer outro."""
    return str(update.effective_chat.id) == str(ADMIN_CHAT_ID)


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return
    resp = requests.get(f"{API_URL}/admin/status", headers=HEADERS)
    clients = resp.json()

    if not clients:
        await update.message.reply_text("Nenhum cliente cadastrado ainda.")
        return

    lines = []
    for c in clients:
        estado = "ativo" if c["active"] else "REVOGADO"
        ultimo = c["last_backup"]["created_at"] if c["last_backup"] else "nunca"
        lines.append(f"{c['id']} - {c['name']} ({estado}) - ultimo backup: {ultimo}")

    await update.message.reply_text("\n".join(lines))


async def revogar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return
    if not context.args:
        await update.message.reply_text("Uso: /revogar <id_do_cliente>")
        return
    client_id = context.args[0]
    requests.post(f"{API_URL}/admin/revoke/{client_id}", headers=HEADERS)
    await update.message.reply_text(f"Cliente {client_id} revogado.")


async def revogar_tudo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return
    requests.post(f"{API_URL}/admin/revoke-all", headers=HEADERS)
    await update.message.reply_text("Todos os clientes foram revogados.")


async def restaurar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return
    if not context.args:
        await update.message.reply_text("Uso: /restaurar <id_do_cliente>")
        return
    client_id = context.args[0]
    requests.post(f"{API_URL}/admin/restore/{client_id}", headers=HEADERS)
    await update.message.reply_text(f"Cliente {client_id} restaurado.")


def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("revogar", revogar))
    app.add_handler(CommandHandler("revogar_tudo", revogar_tudo))
    app.add_handler(CommandHandler("restaurar", restaurar))
    print("Bot rodando. Ctrl+C para parar.")
    app.run_polling()


if __name__ == "__main__":
    main()
