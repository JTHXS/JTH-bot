# Discord Bot Pro

Bot de Discord em Python com comandos slash, moderação e histórico de advertências em SQLite.

## O que ele faz

- `/ping`, `/servidor`, `/usuario`, `/avatar`, `/regras`, `/dado`, `/moeda` e `/escolher`.
- `/testboasvindas` envia uma prévia da mensagem no canal configurado, sem precisar de uma segunda conta.
- `/enviarregras` publica um embed organizado com as regras no canal definido por `RULES_CHANNEL_ID`.
- `/painelticket` publica um painel com botão para abrir tickets privados.
- `/limpar` para apagar de 1 a 100 mensagens.
- `/avisar` e `/avisos` para registrar e consultar advertências.
- `/expulsar` e `/banir` com verificação de hierarquia de cargos.
- `/desbanir`, `/silenciar`, `/dessilenciar`, `/trancar`, `/destrancar` e `/slowmode`.
- `/sorteio` cria um sorteio com prêmio, quantidade de vencedores, botão de participação, lista de participantes e encerramento automático.
- Logs opcionais de moderação em um canal configurado.
- Logs de entrada, saída e mensagens apagadas no mesmo `MOD_LOG_CHANNEL_ID`.
- Mensagem de boas-vindas com embed, avatar, contador de membros e botão opcional para regras.
- Filtro opcional de links e palavras, anti-spam com timeout e alerta de possível raid.
- Sistema de verificação por botão, configurado no próprio Discord com `/configurarverificacao`.
- Sistema AFK configurável para mover membros inativos em chamadas de voz.
- `/sugestao` publica sugestões com votação persistente por botões.
- `/configurarautorole` configura um cargo automático separado da verificação.
- `/prioridadeticket` define prioridade baixa, normal, alta ou urgente em tickets abertos.
- `/statusbot` mostra latência, servidores, banco e tarefas automáticas.
- Backup local periódico do SQLite em `data/backups/`, mantendo os sete arquivos mais recentes.
- Atualização automática da lista de comandos no canal definido por `COMMANDS_CHANNEL_ID`.
- Respostas de erro amigáveis e dados persistentes em `data/bot.db`.

## 1. Criar o bot no Discord

1. Abra o [Discord Developer Portal](https://discord.com/developers/applications) e clique em **New Application**.
2. Dê um nome ao aplicativo e entre na área **Bot**.
3. Clique em **Reset Token**, copie o token e guarde-o. Nunca publique esse token nem o envie para outra pessoa.
4. Em **Bot > Privileged Gateway Intents**, ative **Server Members Intent** e **Message Content Intent**.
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
MEMBER_ROLE_ID=id_do_cargo_de_membro
BOT_STATUS=Use /regras
```

Para copiar IDs no Discord, ative **Configurações de usuário > Avançado > Modo desenvolvedor**, depois clique com o botão direito no servidor ou canal e use **Copiar ID**.

`DISCORD_GUILD_ID` é opcional, mas recomendado durante o desenvolvimento: os comandos aparecem quase imediatamente no servidor indicado. Sem ele, o bot registra comandos globais, que podem levar algum tempo para aparecer.

`MEMBER_ROLE_ID` é o ID do cargo que poderá usar os comandos públicos de membro. Moderadores e administradores continuam liberados. Se a variável ficar vazia, os comandos públicos ficam disponíveis para todos os membros.

O cargo `MEMBER_COMMAND_ROLE_ID` (`1547924150230847524`) também libera os comandos públicos. O bot aceita esse cargo junto com o cargo de verificação e com o `MEMBER_ROLE_ID`, sem substituir as permissões de moderadores e administradores.

### Verificação por cargo e canal

Depois que o bot estiver online, um administrador ou membro com **Gerenciar servidor** deve usar:

```text
/configurarverificacao canal:#verificacao cargo:@Membro
```

O bot publicará um painel com o botão **Verificar-se**, salvará a configuração no SQLite e bloqueará a visualização dos demais canais para `@everyone`, liberando-os para o cargo escolhido após o clique. O canal de verificação continua visível para quem ainda não tem o cargo. O cargo do bot precisa estar acima do cargo escolhido e o bot precisa de **Gerenciar cargos** e **Gerenciar canais**.

O cargo `UNVERIFIED_ROLE_ID` (`1578026104201937026`) é aplicado a novos membros e removido automaticamente quando eles concluem a verificação. O cargo do bot precisa ficar acima tanto do cargo de verificação quanto desse cargo.

Se `TICKET_CATEGORY_ID` estiver configurado, a categoria de tickets e seus canais serão preservados para não expor tickets privados. Ao usar a verificação, a configuração salva no Discord passa a definir o cargo dos comandos públicos; `MEMBER_ROLE_ID` continua como alternativa caso a verificação ainda não tenha sido configurada.

### Sistema AFK para chamadas de voz

Para configurar o canal AFK e o tempo de inatividade:

```text
/configurarafk canal:#AFK minutos:5
```

O bot move membros inativos das chamadas de voz para o canal AFK e não move administradores. Ele precisa de **Ver canais**, **Mover membros** e **Gerenciar canais**.

### Novos comandos

Membros autorizados podem usar `/sugestao texto:...` somente no canal definido por `SUGGESTIONS_CHANNEL_ID` (atualmente `1547924152164417651`). A sugestão é publicada com botões de apoio e rejeição, e os votos continuam disponíveis depois de reiniciar o bot.

Administradores podem usar `/configurarautorole cargo:@Novato` para entregar um cargo a novos membros. Esse cargo é independente do cargo entregue pelo painel de verificação.

A equipe pode usar `/prioridadeticket nivel:Alta` dentro de um ticket aberto. O nível aparece no início do nome do canal e é registrado nos logs.

`/statusbot` é um diagnóstico rápido. Para validar o banco e os comandos localmente, execute:

```bash
python test_bot.py
```

As alterações de `/configurarverificacao`, `/configurarafk` e `/configurarautorole` são salvas em uma auditoria SQLite e também enviadas ao canal de moderação quando `MOD_LOG_CHANNEL_ID` estiver configurado.

O canal de comandos padrão é `1547924152164417650`. Quando o bot fica online, ele cria ou atualiza uma única mensagem nesse canal com a lista de comandos para membros e equipe.

### Proteções automáticas

Ative **Message Content Intent** na área **Bot > Privileged Gateway Intents**. Ele é necessário para detectar links, palavras bloqueadas, spam e conteúdo de mensagens apagadas. O `MOD_LOG_CHANNEL_ID` já existente será usado pelos logs de moderação, entrada, saída, filtros e anti-raid.

No Railway, você pode configurar:

```env
BLOCKED_WORDS=palavra1,palavra2
SPAM_MESSAGE_LIMIT=6
SPAM_WINDOW_SECONDS=8
SPAM_TIMEOUT_MINUTES=10
RAID_JOIN_LIMIT=5
RAID_WINDOW_SECONDS=30
```

Para ativar as boas-vindas, configure também:

```env
WELCOME_CHANNEL_ID=id_do_canal_de_boas_vindas
RULES_CHANNEL_ID=id_do_canal_de_regras
WELCOME_IMAGE_URL=https://site.com/sua-imagem.gif
WELCOME_IMAGE_FILE=assets/welcome.gif
```

`RULES_CHANNEL_ID` é opcional. Se estiver preenchido, o embed terá um botão **Ler as regras**.
`WELCOME_IMAGE_URL` também é opcional e aceita um link público direto para `.png`, `.jpg`, `.webp` ou `.gif`. A imagem aparece na parte inferior do embed.
Você também pode criar a pasta `assets` no projeto e colocar nela `welcome.gif` ou outra imagem. Com `WELCOME_IMAGE_FILE=assets/welcome.gif`, o bot anexará o arquivo diretamente na mensagem. A imagem local tem prioridade sobre `WELCOME_IMAGE_URL`.

O anti-raid apenas alerta no canal de logs; ele não expulsa membros automaticamente. Isso evita punições acidentais durante uma entrada legítima de pessoas no servidor.

### Permissões dos comandos de moderação

- `/limpar`, `/avisar` e `/avisos`: **Manage Messages**.
- `/silenciar` e `/dessilenciar`: **Moderate Members**.
- `/expulsar`: **Kick Members**.
- `/banir` e `/desbanir`: **Ban Members**.
- `/trancar`, `/destrancar` e `/slowmode`: **Manage Channels**.

### Sorteios

Moderadores podem usar `/sorteio` preenchendo `premio`, `vencedores` e `duracao` em minutos. O bot publica o painel, registra cada participação uma única vez, mostra a lista por botão e encerra automaticamente mesmo depois de reiniciar, desde que o banco persistente esteja disponível.

### Sistema de tickets

Configure `TICKET_CATEGORY_ID` com o ID da categoria onde os tickets serão criados e `TICKET_SUPPORT_ROLE_ID` com o ID do cargo de suporte. Use `/painelticket` em um canal de atendimento; o bot publicará um painel com botão, criará um canal privado por usuário, impedirá tickets duplicados e permitirá fechar o ticket por botão. `TICKET_IMAGE_FILE=assets/ticket.png` ou `TICKET_IMAGE_URL` adiciona uma imagem ao painel.

O cargo do bot deve ficar acima dos membros que ele irá moderar. O silêncio usa o recurso nativo de timeout do Discord e aceita de 1 a 40320 minutos.

## 3. Executar

```bash
python bot.py
```

Se aparecer `Online como ...`, abra o Discord e teste `/ping` ou `/regras`. O arquivo `data/bot.db` será criado automaticamente.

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

## 5. Publicar no Railway

1. Crie um repositório privado no [GitHub](https://github.com/new) e envie `bot.py`, `requirements.txt`, `Procfile` e `.gitignore`. Não envie `.env`, `.venv` nem a pasta `data`.
2. Entre em [railway.com](https://railway.com/) com o GitHub e escolha **New Project > Deploy from GitHub Repo**.
3. Selecione o repositório do bot. O arquivo `Procfile` informa ao Railway que o processo deve executar `python bot.py`.
4. Em **Variables**, crie `DISCORD_TOKEN`, `DISCORD_GUILD_ID`, `MOD_LOG_CHANNEL_ID`, `MEMBER_ROLE_ID` e `BOT_STATUS`. Cole o token somente nessa área secreta.
5. Faça o deploy e confira os logs. Quando aparecer `Online como ...`, o bot está conectado.

O SQLite funciona para começar, mas o armazenamento local do serviço pode ser perdido em um novo deploy. Para manter os sorteios e advertências em produção, use um volume persistente ou migre o banco para PostgreSQL.

## Segurança e melhorias futuras

- Nunca compartilhe o token. Se ele vazou, use **Reset Token** no Developer Portal imediatamente.
- Crie um cargo específico para o bot e mantenha-o abaixo dos cargos que ele não deve moderar.
- Dê ao bot somente as permissões necessárias.
- O SQLite atende bem a um servidor pequeno ou médio. Para muitos servidores, migre a persistência para PostgreSQL.
- Próximas extensões possíveis: sistema de tickets, níveis/XP, autorole, anti-spam, painel web, backups e configuração por servidor.
