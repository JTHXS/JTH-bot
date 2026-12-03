# Discord Bot Pro

Bot de Discord em Python com comandos slash, moderação e histórico de advertências em SQLite.

## O que ele faz

- `/ajuda`, `/ping`, `/servidor`, `/usuario` e `/avatar`.
- `/limpar` para apagar de 1 a 100 mensagens.
- `/avisar` e `/avisos` para registrar e consultar advertências.
- `/expulsar` e `/banir` com verificação de hierarquia de cargos.
- Logs opcionais de moderação em um canal configurado.
- Respostas de erro amigáveis e dados persistentes em `data/bot.db`.

## 1. Criar o bot no Discord

1. Abra o [Discord Developer Portal](https://discord.com/developers/applications) e clique em **New Application**.
2. Dê um nome ao aplicativo e entre na área **Bot**.
3. Clique em **Reset Token**, copie o token e guarde-o. Nunca publique esse token nem o envie para outra pessoa.
4. Em **Bot > Privileged Gateway Intents**, ative **Server Members Intent**. O código precisa dessa intenção para trabalhar corretamente com membros.
5. Vá em **OAuth2 > URL Generator**.
6. Em scopes, marque `bot` e `applications.commands`.
7. Em permissões do bot, escolha pelo menos: **View Channels**, **Send Messages**, **Embed Links**, **Read Message History**, **Manage Messages**, **Kick Members** e **Ban Members**. Para segurança, prefira convidá-lo com apenas as permissões que você realmente usará.
8. Abra o link gerado, escolha o servidor e autorize.

## 2. Instalar e configurar

No Linux, macOS ou Windows com Python 3.11+:

```bash
cd discord-bot-pro
python -m venv .venv

# Linux/macOS
source .venv/bin/activate

# Windows PowerShell
# .venv\Scripts\Activate.ps1

pip install -r requirements.txt
cp .env.example .env
```

Abra `.env` e preencha:

```env
DISCORD_TOKEN=seu_token_real
DISCORD_GUILD_ID=id_do_servidor_de_testes
MOD_LOG_CHANNEL_ID=id_do_canal_de_logs
BOT_STATUS=Use /ajuda
```

Para copiar IDs no Discord, ative **Configurações de usuário > Avançado > Modo desenvolvedor**, depois clique com o botão direito no servidor ou canal e use **Copiar ID**.

`DISCORD_GUILD_ID` é opcional, mas recomendado durante o desenvolvimento: os comandos aparecem quase imediatamente no servidor indicado. Sem ele, o bot registra comandos globais, que podem levar algum tempo para aparecer.

## 3. Executar

```bash
python bot.py
```

Se aparecer `Online como ...`, abra o Discord e teste `/ping` ou `/ajuda`. O arquivo `data/bot.db` será criado automaticamente.

## 4. Manter online

Para testes, deixar o terminal aberto funciona. Para produção, use um serviço que mantenha um processo Python ativo, como um VPS, Render, Railway, Fly.io ou outra hospedagem de workers. Configure `DISCORD_TOKEN`, `DISCORD_GUILD_ID`, `MOD_LOG_CHANNEL_ID` e `BOT_STATUS` como variáveis secretas da hospedagem; não suba o arquivo `.env` para o GitHub.

Um serviço Linux com systemd pode usar:

```ini
[Unit]
Description=Discord Bot Pro
After=network.target

[Service]
WorkingDirectory=/caminho/discord-bot-pro
ExecStart=/caminho/discord-bot-pro/.venv/bin/python bot.py
Restart=always
RestartSec=5
EnvironmentFile=/caminho/discord-bot-pro/.env

[Install]
WantedBy=multi-user.target
```

Salve como `/etc/systemd/system/discord-bot.service`, e depois execute:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now discord-bot
sudo journalctl -u discord-bot -f
```

## Segurança e melhorias futuras

- Nunca compartilhe o token. Se ele vazou, use **Reset Token** no Developer Portal imediatamente.
- Crie um cargo específico para o bot e mantenha-o abaixo dos cargos que ele não deve moderar.
- Dê ao bot somente as permissões necessárias.
- O SQLite atende bem a um servidor pequeno ou médio. Para muitos servidores, migre a persistência para PostgreSQL.
- Próximas extensões possíveis: sistema de tickets, níveis/XP, autorole, anti-spam, painel web, backups e configuração por servidor.
