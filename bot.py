from __future__ import annotations

import asyncio
import logging
import os
import random
import re
import shutil
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Optional

import aiosqlite
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = os.getenv("DISCORD_GUILD_ID")
MOD_LOG_CHANNEL_ID = os.getenv("MOD_LOG_CHANNEL_ID")
WELCOME_CHANNEL_ID = os.getenv("WELCOME_CHANNEL_ID")
RULES_CHANNEL_ID = os.getenv("RULES_CHANNEL_ID")
SUGGESTIONS_CHANNEL_ID = os.getenv("SUGGESTIONS_CHANNEL_ID", "1547924152164417651")
COMMANDS_CHANNEL_ID = os.getenv("COMMANDS_CHANNEL_ID", "1547924152164417650")
WELCOME_IMAGE_URL = os.getenv("WELCOME_IMAGE_URL")
WELCOME_IMAGE_FILE = os.getenv("WELCOME_IMAGE_FILE", "assets/welcome.gif")
TICKET_CATEGORY_ID = os.getenv("TICKET_CATEGORY_ID")
TICKET_SUPPORT_ROLE_ID = os.getenv("TICKET_SUPPORT_ROLE_ID")
TICKET_IMAGE_URL = os.getenv("TICKET_IMAGE_URL")
TICKET_IMAGE_FILE = os.getenv("TICKET_IMAGE_FILE", "assets/ticket.png")
MEMBER_ROLE_ID = os.getenv("MEMBER_ROLE_ID")
MEMBER_COMMAND_ROLE_ID = os.getenv("MEMBER_COMMAND_ROLE_ID", "1547924150230847524")
UNVERIFIED_ROLE_ID = os.getenv("UNVERIFIED_ROLE_ID", "1578026104201937026")
BLOCKED_WORDS = {word.strip().lower() for word in os.getenv("BLOCKED_WORDS", "").split(",") if word.strip()}
SPAM_MESSAGE_LIMIT = max(3, int(os.getenv("SPAM_MESSAGE_LIMIT", "6")))
SPAM_WINDOW_SECONDS = max(3, int(os.getenv("SPAM_WINDOW_SECONDS", "8")))
SPAM_TIMEOUT_MINUTES = max(1, int(os.getenv("SPAM_TIMEOUT_MINUTES", "10")))
RAID_JOIN_LIMIT = max(3, int(os.getenv("RAID_JOIN_LIMIT", "5")))
RAID_WINDOW_SECONDS = max(10, int(os.getenv("RAID_WINDOW_SECONDS", "30")))
DB_PATH = "data/bot.db"

RULES_TEXT = """**1. Respeito em primeiro lugar**
Trate todos com educação. Não serão tolerados ataques pessoais, bullying, preconceito, racismo, xenofobia, homofobia, transfobia, misoginia ou discriminação.

**2. Proibido causar brigas**
Evite provocações e conflitos públicos. Procure a equipe de moderação quando houver um problema.

**3. Nada de spam ou flood**
Não envie mensagens repetidas, menções aleatórias, emojis em excesso ou conteúdo que atrapalhe o chat.

**4. Divulgação somente com autorização**
Não divulgue servidores, canais, sites, produtos ou serviços sem autorização da equipe.

**5. Links suspeitos são proibidos**
Não envie phishing, golpes, encurtadores suspeitos, arquivos desconhecidos ou links maliciosos.

**6. Conteúdo impróprio**
É proibido enviar conteúdo pornográfico, extremamente violento, ilegal ou inadequado para o ambiente do servidor.

**7. Proteja seus dados**
Nunca compartilhe senhas, tokens, códigos de autenticação, documentos ou dados bancários.

**8. Não se passe por outra pessoa**
Não tente se passar por membros, moderadores, administradores, empresas ou pelo próprio servidor.

**9. Use os canais corretamente**
Publique cada assunto no canal adequado e respeite a finalidade de cada espaço.

**10. Não abuse de bugs**
Informe falhas do bot ou do servidor à equipe. É proibido explorá-las para obter vantagens.

**11. Respeite a equipe**
Caso discorde de uma punição, converse com a administração de maneira respeitosa.

**12. Proibido burlar punições**
Não use contas alternativas para escapar de advertências, silenciamentos, expulsões ou banimentos.

**13. Nomes e imagens adequados**
Nomes, avatares, status e bios não podem conter conteúdo ofensivo, ilegal ou impróprio.

**14. Comércio somente nos canais autorizados**
Compras, vendas e negociações devem acontecer apenas nos canais oficiais da equipe.

**15. Responsabilidade pelo conteúdo**
Cada membro é responsável pelo que publica e deve respeitar os Termos do Discord e as leis aplicáveis.

**16. Punições**
O descumprimento pode resultar em advertência, remoção de mensagens, silêncio, expulsão ou banimento.

**17. Mudanças nas regras**
As regras podem ser atualizadas. É responsabilidade dos membros acompanhar este canal.

Ao permanecer no servidor, você declara que leu e concorda em respeitar estas regras."""

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("discord-bot")

intents = discord.Intents.default()
intents.members = True
intents.message_content = True


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


class Database:
    def __init__(self, path: str):
        self.path = path

    async def setup(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        async with aiosqlite.connect(self.path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS warnings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    moderator_id INTEGER NOT NULL,
                    reason TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS giveaways (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    winner_id INTEGER NOT NULL,
                    moderator_id INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS tickets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    channel_id INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at TEXT NOT NULL,
                    closed_at TEXT
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS giveaway_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    channel_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL DEFAULT 0,
                    prize TEXT NOT NULL,
                    winner_count INTEGER NOT NULL,
                    ends_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    host_id INTEGER NOT NULL,
                    winner_ids TEXT NOT NULL DEFAULT ''
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS giveaway_entries (
                    giveaway_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    joined_at TEXT NOT NULL,
                    PRIMARY KEY (giveaway_id, user_id)
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS verification_configs (
                    guild_id INTEGER PRIMARY KEY,
                    channel_id INTEGER NOT NULL,
                    role_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS afk_configs (
                    guild_id INTEGER PRIMARY KEY,
                    channel_id INTEGER NOT NULL,
                    timeout_minutes INTEGER NOT NULL DEFAULT 5,
                    created_at TEXT NOT NULL
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS auto_role_configs (
                    guild_id INTEGER PRIMARY KEY,
                    role_id INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS suggestions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    channel_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL,
                    author_id INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at TEXT NOT NULL
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS suggestion_votes (
                    suggestion_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    vote INTEGER NOT NULL,
                    PRIMARY KEY (suggestion_id, user_id)
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS config_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    actor_id INTEGER NOT NULL,
                    action TEXT NOT NULL,
                    details TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            await db.commit()

    async def add_warning(self, guild_id: int, user_id: int, moderator_id: int, reason: str) -> int:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "INSERT INTO warnings (guild_id, user_id, moderator_id, reason, created_at) VALUES (?, ?, ?, ?, ?)",
                (guild_id, user_id, moderator_id, reason, utc_now()),
            )
            await db.commit()
            return cursor.lastrowid or 0

    async def get_warnings(self, guild_id: int, user_id: int) -> list[tuple]:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "SELECT id, moderator_id, reason, created_at FROM warnings WHERE guild_id = ? AND user_id = ? ORDER BY id DESC",
                (guild_id, user_id),
            )
            return await cursor.fetchall()

    async def add_giveaway(self, guild_id: int, winner_id: int, moderator_id: int) -> int:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "INSERT INTO giveaways (guild_id, winner_id, moderator_id, created_at) VALUES (?, ?, ?, ?)",
                (guild_id, winner_id, moderator_id, utc_now()),
            )
            await db.commit()
            return cursor.lastrowid or 0

    async def create_giveaway(self, guild_id: int, channel_id: int, prize: str, winner_count: int, ends_at: str, host_id: int) -> int:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "INSERT INTO giveaway_sessions (guild_id, channel_id, prize, winner_count, ends_at, host_id) VALUES (?, ?, ?, ?, ?, ?)",
                (guild_id, channel_id, prize, winner_count, ends_at, host_id),
            )
            await db.commit()
            return cursor.lastrowid or 0

    async def set_giveaway_message(self, giveaway_id: int, message_id: int) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute("UPDATE giveaway_sessions SET message_id = ? WHERE id = ?", (message_id, giveaway_id))
            await db.commit()

    async def get_giveaway(self, giveaway_id: int) -> Optional[tuple]:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "SELECT id, guild_id, channel_id, message_id, prize, winner_count, ends_at, status, host_id, winner_ids FROM giveaway_sessions WHERE id = ?",
                (giveaway_id,),
            )
            return await cursor.fetchone()

    async def get_active_giveaways(self) -> list[tuple]:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "SELECT id, guild_id, channel_id, message_id, prize, winner_count, ends_at, status, host_id, winner_ids FROM giveaway_sessions WHERE status = 'active'"
            )
            return await cursor.fetchall()

    async def add_giveaway_entry(self, giveaway_id: int, user_id: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "INSERT OR IGNORE INTO giveaway_entries (giveaway_id, user_id, joined_at) VALUES (?, ?, ?)",
                (giveaway_id, user_id, utc_now()),
            )
            await db.commit()
            return cursor.rowcount == 1

    async def get_giveaway_entries(self, giveaway_id: int) -> list[int]:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute("SELECT user_id FROM giveaway_entries WHERE giveaway_id = ? ORDER BY joined_at", (giveaway_id,))
            return [row[0] for row in await cursor.fetchall()]

    async def end_giveaway(self, giveaway_id: int, winner_ids: list[int]) -> Optional[tuple]:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "SELECT id, guild_id, channel_id, message_id, prize, winner_count, ends_at, status, host_id, winner_ids FROM giveaway_sessions WHERE id = ?",
                (giveaway_id,),
            )
            row = await cursor.fetchone()
            if not row or row[7] != "active":
                return None
            await db.execute(
                "UPDATE giveaway_sessions SET status = 'ended', winner_ids = ? WHERE id = ? AND status = 'active'",
                (",".join(str(user_id) for user_id in winner_ids), giveaway_id),
            )
            await db.commit()
            return row

    async def get_open_ticket(self, guild_id: int, user_id: int) -> Optional[tuple]:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "SELECT id, channel_id FROM tickets WHERE guild_id = ? AND user_id = ? AND status = 'open' ORDER BY id DESC LIMIT 1",
                (guild_id, user_id),
            )
            return await cursor.fetchone()

    async def create_ticket(self, guild_id: int, user_id: int, channel_id: int) -> int:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "INSERT INTO tickets (guild_id, user_id, channel_id, created_at) VALUES (?, ?, ?, ?)",
                (guild_id, user_id, channel_id, utc_now()),
            )
            await db.commit()
            return cursor.lastrowid or 0

    async def close_ticket(self, channel_id: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "UPDATE tickets SET status = 'closed', closed_at = ? WHERE channel_id = ? AND status = 'open'",
                (utc_now(), channel_id),
            )
            await db.commit()
            return cursor.rowcount == 1

    async def get_ticket_by_channel(self, channel_id: int) -> Optional[tuple]:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "SELECT id, user_id, status FROM tickets WHERE channel_id = ? ORDER BY id DESC LIMIT 1",
                (channel_id,),
            )
            return await cursor.fetchone()

    async def set_verification_config(self, guild_id: int, channel_id: int, role_id: int, message_id: int) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT INTO verification_configs (guild_id, channel_id, role_id, message_id, created_at) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(guild_id) DO UPDATE SET channel_id = excluded.channel_id, role_id = excluded.role_id, message_id = excluded.message_id",
                (guild_id, channel_id, role_id, message_id, utc_now()),
            )
            await db.commit()

    async def get_verification_config(self, guild_id: int) -> Optional[tuple]:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "SELECT guild_id, channel_id, role_id, message_id FROM verification_configs WHERE guild_id = ?",
                (guild_id,),
            )
            return await cursor.fetchone()

    async def set_afk_config(self, guild_id: int, channel_id: int, timeout_minutes: int) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT INTO afk_configs (guild_id, channel_id, timeout_minutes, created_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(guild_id) DO UPDATE SET channel_id = excluded.channel_id, timeout_minutes = excluded.timeout_minutes",
                (guild_id, channel_id, timeout_minutes, utc_now()),
            )
            await db.commit()

    async def get_afk_config(self, guild_id: int) -> Optional[tuple]:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute("SELECT guild_id, channel_id, timeout_minutes FROM afk_configs WHERE guild_id = ?", (guild_id,))
            return await cursor.fetchone()

    async def set_auto_role_config(self, guild_id: int, role_id: int) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT INTO auto_role_configs (guild_id, role_id, created_at) VALUES (?, ?, ?) "
                "ON CONFLICT(guild_id) DO UPDATE SET role_id = excluded.role_id",
                (guild_id, role_id, utc_now()),
            )
            await db.commit()

    async def get_auto_role_config(self, guild_id: int) -> Optional[tuple]:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute("SELECT guild_id, role_id FROM auto_role_configs WHERE guild_id = ?", (guild_id,))
            return await cursor.fetchone()

    async def create_suggestion(self, guild_id: int, channel_id: int, author_id: int, content: str) -> int:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "INSERT INTO suggestions (guild_id, channel_id, message_id, author_id, content, created_at) VALUES (?, ?, 0, ?, ?, ?)",
                (guild_id, channel_id, author_id, content, utc_now()),
            )
            await db.commit()
            return cursor.lastrowid or 0

    async def set_suggestion_message(self, suggestion_id: int, message_id: int) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute("UPDATE suggestions SET message_id = ? WHERE id = ?", (message_id, suggestion_id))
            await db.commit()

    async def get_suggestion(self, suggestion_id: int) -> Optional[tuple]:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "SELECT id, guild_id, channel_id, message_id, author_id, content, status FROM suggestions WHERE id = ?",
                (suggestion_id,),
            )
            return await cursor.fetchone()

    async def get_open_suggestions(self) -> list[tuple]:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute("SELECT id, guild_id, channel_id, message_id, author_id, content, status FROM suggestions WHERE status = 'open' AND message_id != 0")
            return await cursor.fetchall()

    async def vote_suggestion(self, suggestion_id: int, user_id: int, vote: int) -> tuple[bool, int, int]:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute("SELECT vote FROM suggestion_votes WHERE suggestion_id = ? AND user_id = ?", (suggestion_id, user_id))
            previous = await cursor.fetchone()
            if previous and previous[0] == vote:
                return False, 0, 0
            if previous:
                await db.execute("UPDATE suggestion_votes SET vote = ? WHERE suggestion_id = ? AND user_id = ?", (vote, suggestion_id, user_id))
            else:
                await db.execute("INSERT INTO suggestion_votes (suggestion_id, user_id, vote) VALUES (?, ?, ?)", (suggestion_id, user_id, vote))
            cursor = await db.execute("SELECT COUNT(*) FROM suggestion_votes WHERE suggestion_id = ? AND vote = 1", (suggestion_id,))
            up = (await cursor.fetchone())[0]
            cursor = await db.execute("SELECT COUNT(*) FROM suggestion_votes WHERE suggestion_id = ? AND vote = -1", (suggestion_id,))
            down = (await cursor.fetchone())[0]
            await db.commit()
            return True, up, down

    async def audit_config(self, guild_id: int, actor_id: int, action: str, details: str) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute("INSERT INTO config_audit (guild_id, actor_id, action, details, created_at) VALUES (?, ?, ?, ?, ?)", (guild_id, actor_id, action, details, utc_now()))
            await db.commit()

class ProBot(commands.Bot):
    def __init__(self) -> None:
        super().__init__(command_prefix="!", intents=intents, help_command=None)
        self.db = Database(DB_PATH)
        self.message_cache: dict[int, tuple[int, str, int]] = {}
        self.filtered_message_ids: set[int] = set()
        self.spam_tracker: defaultdict[tuple[int, int], deque[float]] = defaultdict(deque)
        self.join_tracker: defaultdict[int, deque[float]] = defaultdict(deque)
        self.raid_alerted: dict[int, float] = {}
        self.giveaway_tasks: dict[int, asyncio.Task] = {}
        self.voice_activity: dict[tuple[int, int], float] = {}
        self.afk_task: Optional[asyncio.Task] = None
        self.backup_task: Optional[asyncio.Task] = None

    async def setup_hook(self) -> None:
        await self.db.setup()
        self.add_view(TicketPanelView())
        self.add_view(TicketCloseView())
        self.add_view(VerificationView())
        for giveaway in await self.db.get_active_giveaways():
            if giveaway[3]:
                self.add_view(GiveawayView(giveaway[0]), message_id=giveaway[3])
            self.schedule_giveaway(giveaway[0], giveaway[6])
        for suggestion in await self.db.get_open_suggestions():
            self.add_view(SuggestionView(suggestion[0]), message_id=suggestion[3])
        self.afk_task = asyncio.create_task(self.afk_watcher())
        self.backup_task = asyncio.create_task(self.database_backup_loop())
        global_synced = await self.tree.sync()
        log.info("%d comandos globais sincronizados", len(global_synced))
        if GUILD_ID and GUILD_ID.isdigit():
            guild = discord.Object(id=int(GUILD_ID))
            self.tree.clear_commands(guild=guild)
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            log.info("%d comandos sincronizados no servidor de testes %s", len(synced), GUILD_ID)

    def schedule_giveaway(self, giveaway_id: int, ends_at: str) -> None:
        old_task = self.giveaway_tasks.get(giveaway_id)
        if old_task and not old_task.done():
            old_task.cancel()
        self.giveaway_tasks[giveaway_id] = asyncio.create_task(finish_giveaway_when_due(giveaway_id, ends_at))

    async def afk_watcher(self) -> None:
        await self.wait_until_ready()
        while not self.is_closed():
            now = time.monotonic()
            for guild in self.guilds:
                afk_config = await self.db.get_afk_config(guild.id)
                if not afk_config:
                    continue
                afk_channel = guild.get_channel(afk_config[1])
                if not isinstance(afk_channel, discord.VoiceChannel):
                    continue
                for voice_channel in guild.voice_channels:
                    if voice_channel.id == afk_channel.id:
                        continue
                    for member in list(voice_channel.members):
                        if member.bot or member.guild_permissions.administrator:
                            continue
                        key = (guild.id, member.id)
                        last_activity = self.voice_activity.setdefault(key, now)
                        if now - last_activity < afk_config[2] * 60:
                            continue
                        try:
                            await member.move_to(afk_channel, reason=f"AFK automático após {afk_config[2]} minutos")
                            self.voice_activity[key] = now
                        except (discord.Forbidden, discord.HTTPException):
                            log.warning("Não foi possível mover %s para o canal AFK", member.id)
            await asyncio.sleep(30)

    async def database_backup_loop(self) -> None:
        await self.wait_until_ready()
        while not self.is_closed():
            try:
                if os.path.isfile(DB_PATH):
                    backup_dir = os.path.join(os.path.dirname(DB_PATH), "backups")
                    os.makedirs(backup_dir, exist_ok=True)
                    destination = os.path.join(backup_dir, f"bot-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.db")
                    shutil.copy2(DB_PATH, destination)
                    backups = sorted((os.path.join(backup_dir, name) for name in os.listdir(backup_dir)), key=os.path.getmtime, reverse=True)
                    for old_backup in backups[7:]:
                        os.remove(old_backup)
            except OSError:
                log.exception("Não foi possível criar backup do banco SQLite")
            await asyncio.sleep(6 * 60 * 60)

    async def on_ready(self) -> None:
        activity = discord.Game(name=os.getenv("BOT_STATUS", "Use /regras"))
        await self.change_presence(status=discord.Status.online, activity=activity)
        await self.update_commands_channel()
        log.info("Online como %s (ID %s)", self.user, self.user.id if self.user else "?")

    async def update_commands_channel(self) -> None:
        if not COMMANDS_CHANNEL_ID.isdigit():
            return
        channel = self.get_channel(int(COMMANDS_CHANNEL_ID))
        if not isinstance(channel, discord.TextChannel):
            return
        embed = discord.Embed(
            title="📚 Comandos do servidor",
            description="Lista atualizada automaticamente pelo bot.",
            color=discord.Color.blurple(),
        )
        embed.add_field(
            name="👥 Comandos para membros",
            value=(
                "`/ping` — latência do bot\n"
                "`/servidor` — informações do servidor\n"
                "`/usuario` — informações de um usuário\n"
                "`/avatar` — avatar de um usuário\n"
                "`/regras` — botão para abrir as regras\n"
                "`/dado` — rolar um dado\n"
                "`/moeda` — cara ou coroa\n"
                "`/escolher` — escolher uma opção\n"
                "`/sugestao` — enviar sugestão no canal próprio\n"
                "`/statusbot` — status básico do bot"
            ),
            inline=False,
        )
        embed.add_field(
            name="🛡️ Comandos da equipe",
            value=(
                "`/enquete` · `/anuncio` · `/sorteio` · `/limpar`\n"
                "`/avisar` · `/avisos` · `/expulsar` · `/banir`\n"
                "`/desbanir` · `/silenciar` · `/dessilenciar`\n"
                "`/trancar` · `/destrancar` · `/slowmode`\n"
                "`/configurarverificacao` · `/configurarautorole`\n"
                "`/configurarafk` · `/painelticket` · `/enviarregras`\n"
                "`/testboasvindas` · `/prioridadeticket`"
            ),
            inline=False,
        )
        embed.set_footer(text="Membros precisam do cargo autorizado para usar os comandos públicos.")
        marker = "<!-- saskai-command-list -->"
        try:
            async for message in channel.history(limit=50):
                if message.author == self.user and marker in message.content:
                    await message.edit(content=marker, embed=embed, allowed_mentions=discord.AllowedMentions.none())
                    return
            await channel.send(content=marker, embed=embed, allowed_mentions=discord.AllowedMentions.none())
        except (discord.Forbidden, discord.HTTPException):
            log.warning("Não foi possível atualizar o canal de comandos %s", channel.id)

    async def on_member_join(self, member: discord.Member) -> None:
        if UNVERIFIED_ROLE_ID.isdigit() and member.guild.me:
            unverified_role = member.guild.get_role(int(UNVERIFIED_ROLE_ID))
            if unverified_role and unverified_role < member.guild.me.top_role:
                try:
                    await member.add_roles(unverified_role, reason="Cargo de não verificado na entrada")
                except discord.Forbidden:
                    log.warning("Não foi possível aplicar o cargo de não verificado %s", unverified_role.id)
        auto_role = await self.db.get_auto_role_config(member.guild.id)
        if auto_role:
            role = member.guild.get_role(auto_role[1])
            if role and member.guild.me and role < member.guild.me.top_role:
                try:
                    await member.add_roles(role, reason="Cargo automático de entrada")
                except discord.Forbidden:
                    log.warning("Não foi possível aplicar o cargo automático %s", role.id)
        if WELCOME_CHANNEL_ID and WELCOME_CHANNEL_ID.isdigit():
            welcome_channel = member.guild.get_channel(int(WELCOME_CHANNEL_ID))
            if isinstance(welcome_channel, discord.TextChannel):
                embed = discord.Embed(
                    title="✨ Seja muito bem-vindo(a)!",
                    description=(
                        f"Olá, {member.mention}! É um prazer ter você com a gente.\n\n"
                        "Explore os canais, leia as regras e aproveite o servidor."
                    ),
                    color=discord.Color.from_rgb(88, 101, 242),
                )
                embed.set_thumbnail(url=member.display_avatar.url)
                embed.add_field(name="👤 Membro", value=member.mention)
                embed.add_field(name="👥 Membros", value=str(member.guild.member_count or "—"))
                embed.add_field(name="📅 Conta criada", value=discord.utils.format_dt(member.created_at, style="D"))
                welcome_file = None
                if WELCOME_IMAGE_FILE and os.path.isfile(WELCOME_IMAGE_FILE):
                    filename = os.path.basename(WELCOME_IMAGE_FILE)
                    welcome_file = discord.File(WELCOME_IMAGE_FILE, filename=filename)
                    embed.set_image(url=f"attachment://{filename}")
                elif WELCOME_IMAGE_URL and WELCOME_IMAGE_URL.startswith(("http://", "https://")):
                    embed.set_image(url=WELCOME_IMAGE_URL)
                embed.set_footer(text=f"Bem-vindo(a) à comunidade {member.guild.name}!")
                view = discord.ui.View(timeout=None)
                if RULES_CHANNEL_ID and RULES_CHANNEL_ID.isdigit():
                    view.add_item(discord.ui.Button(label="📜 Ler as regras", style=discord.ButtonStyle.link, url=f"https://discord.com/channels/{member.guild.id}/{RULES_CHANNEL_ID}"))
                try:
                    await welcome_channel.send(content=f"Bem-vindo(a), {member.mention}!", embed=embed, view=view, file=welcome_file, allowed_mentions=discord.AllowedMentions(users=[member]))
                except discord.Forbidden:
                    log.warning("Sem permissão para enviar boas-vindas no canal %s", welcome_channel.id)
        await send_mod_log(
            member.guild,
            "Membro entrou",
            f"Membro: {member.mention} ({member})\nID: `{member.id}`\nConta criada: {discord.utils.format_dt(member.created_at, style='R')}",
            discord.Color.green(),
        )
        now = time.monotonic()
        joins = self.join_tracker[member.guild.id]
        joins.append(now)
        while joins and now - joins[0] > RAID_WINDOW_SECONDS:
            joins.popleft()
        if len(joins) >= RAID_JOIN_LIMIT and now - self.raid_alerted.get(member.guild.id, 0) > RAID_WINDOW_SECONDS:
            self.raid_alerted[member.guild.id] = now
            await send_mod_log(
                member.guild,
                "Possível raid detectado",
                f"{len(joins)} entradas em {RAID_WINDOW_SECONDS}s. Nenhum membro foi expulso automaticamente; revise os novos membros.",
                discord.Color.red(),
            )

    async def on_member_remove(self, member: discord.Member) -> None:
        await send_mod_log(
            member.guild,
            "Membro saiu",
            f"Membro: {member} (<@{member.id}>)\nID: `{member.id}`",
            discord.Color.dark_orange(),
        )

    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState) -> None:
        if member.bot:
            return
        key = (member.guild.id, member.id)
        if after.channel is not None:
            self.voice_activity[key] = time.monotonic()
        else:
            self.voice_activity.pop(key, None)

    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or not message.guild:
            return
        self.message_cache[message.id] = (message.author.id, message.content[:1500], message.channel.id)
        if len(self.message_cache) > 5000:
            self.message_cache.pop(next(iter(self.message_cache)))
        bypass = message.author.guild_permissions.manage_messages or message.author.guild_permissions.administrator
        lowered = message.content.lower()
        palavras_detectadas = sorted({word for word in BLOCKED_WORDS if word in lowered})
        if not bypass and palavras_detectadas:
            texto_copiavel = message.content.replace("```", "` ` `")[:3000]
            palavras_formatadas = ", ".join(f"`{word}`" for word in palavras_detectadas)[:1000]
            aviso = discord.Embed(
                title="⚠️ Palavras inapropriadas detectadas",
                description=(
                    f"{message.author.mention}, sua mensagem contém palavras que não são permitidas neste servidor. "
                    "Ela foi removida do canal para que os outros membros não a vejam. Copie o texto abaixo, "
                    "substitua as palavras indicadas e envie uma nova versão."
                ),
                color=discord.Color.orange(),
            )
            aviso.add_field(name="Palavras detectadas", value=palavras_formatadas or "Não identificado", inline=False)
            aviso.add_field(name="Copie sua mensagem e corrija", value=f"```\n{texto_copiavel}\n```", inline=False)
            aviso.set_footer(text="Consulte as regras do servidor se tiver dúvidas.")
            try:
                await message.delete()
                try:
                    await message.author.send(embed=aviso, allowed_mentions=discord.AllowedMentions.none())
                    aviso_publico = f"⚠️ {message.author.mention}, sua mensagem foi removida por conter palavras proibidas. Verifique suas mensagens diretas para saber o que corrigir."
                except discord.Forbidden:
                    aviso_publico = f"⚠️ {message.author.mention}, sua mensagem foi removida por conter palavras proibidas. Ative as mensagens diretas para receber o texto e os detalhes da correção."
                await message.channel.send(
                    aviso_publico,
                    allowed_mentions=discord.AllowedMentions(users=[message.author]),
                    delete_after=12,
                )
                await send_mod_log(
                    message.guild,
                    "Palavra proibida detectada",
                    f"Autor: {message.author.mention}\nCanal: {message.channel.mention}\n"
                    f"Palavras detectadas: {', '.join(palavras_detectadas)}\n"
                    f"Conteúdo: `{message.content[:700]}`",
                    discord.Color.orange(),
                )
            except (discord.Forbidden, discord.NotFound):
                log.warning("Não foi possível remover ou avisar sobre palavra proibida em %s", message.channel.id)
            return
        reason = None
        if not bypass and re.search(r"(?:https?://|www\.|discord\.gg/|discord\.com/invite/)", lowered):
            reason = "link bloqueado"
        if reason:
            try:
                self.filtered_message_ids.add(message.id)
                await message.delete()
                await send_mod_log(
                    message.guild,
                    "Mensagem removida pelo filtro",
                    f"Autor: {message.author.mention}\nCanal: {message.channel.mention}\nMotivo: {reason}\nConteúdo: `{message.content[:700]}`",
                    discord.Color.orange(),
                )
            except (discord.Forbidden, discord.NotFound):
                log.warning("Não foi possível remover mensagem filtrada %s", message.id)
            return
        if not bypass:
            key = (message.guild.id, message.author.id)
            now = time.monotonic()
            messages = self.spam_tracker[key]
            messages.append(now)
            while messages and now - messages[0] > SPAM_WINDOW_SECONDS:
                messages.popleft()
            if len(messages) >= SPAM_MESSAGE_LIMIT:
                try:
                    until = discord.utils.utcnow() + timedelta(minutes=SPAM_TIMEOUT_MINUTES)
                    await message.author.timeout(until, reason="Anti-spam automático")
                    await send_mod_log(
                        message.guild,
                        "Anti-spam acionado",
                        f"Membro: {message.author.mention}\nMensagens: {len(messages)} em {SPAM_WINDOW_SECONDS}s\nTimeout: {SPAM_TIMEOUT_MINUTES} min",
                        discord.Color.red(),
                    )
                except (discord.Forbidden, discord.HTTPException):
                    log.warning("Não foi possível aplicar timeout anti-spam em %s", message.author.id)
                messages.clear()

    async def on_message_delete(self, message: discord.Message) -> None:
        cached = self.message_cache.pop(message.id, None)
        if message.id in self.filtered_message_ids:
            self.filtered_message_ids.discard(message.id)
            return
        if not message.guild or message.author.bot:
            return
        author_id, content, channel_id = cached or (message.author.id, message.content, message.channel.id)
        channel = message.guild.get_channel(channel_id)
        channel_text = channel.mention if channel else f"<#{channel_id}>"
        await send_mod_log(
            message.guild,
            "Mensagem apagada",
            f"Autor: <@{author_id}>\nCanal: {channel_text}\nConteúdo: `{(content or 'conteúdo não disponível')[:1000]}`",
            discord.Color.dark_grey(),
        )

bot = ProBot()


class TicketPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Abrir ticket", emoji="🎫", style=discord.ButtonStyle.primary, custom_id="tickets:open")
    async def open_ticket(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message("Este botão só funciona dentro de um servidor.", ephemeral=True)
            return
        existing = await bot.db.get_open_ticket(interaction.guild.id, interaction.user.id)
        if existing:
            channel = interaction.guild.get_channel(existing[1])
            if channel:
                await interaction.response.send_message(f"Você já tem um ticket aberto: {channel.mention}", ephemeral=True)
                return
        category = None
        if TICKET_CATEGORY_ID and TICKET_CATEGORY_ID.isdigit():
            candidate = interaction.guild.get_channel(int(TICKET_CATEGORY_ID))
            if isinstance(candidate, discord.CategoryChannel):
                category = candidate
        overwrites = {
            interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
        }
        if interaction.guild.me:
            overwrites[interaction.guild.me] = discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True, read_message_history=True)
        if TICKET_SUPPORT_ROLE_ID and TICKET_SUPPORT_ROLE_ID.isdigit():
            role = interaction.guild.get_role(int(TICKET_SUPPORT_ROLE_ID))
            if role:
                overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        channel = await interaction.guild.create_text_channel(
            name=f"ticket-{interaction.user.name}"[:90],
            category=category,
            overwrites=overwrites,
            reason=f"Ticket aberto por {interaction.user}",
        )
        ticket_id = await bot.db.create_ticket(interaction.guild.id, interaction.user.id, channel.id)
        await interaction.response.send_message(f"Ticket criado: {channel.mention}", ephemeral=True)
        embed = discord.Embed(
            title=f"🎫 Ticket #{ticket_id}",
            description=(
                f"Olá, {interaction.user.mention}! Explique seu pedido com detalhes.\n\n"
                "A equipe responderá assim que possível. Use o botão abaixo para fechar este ticket."
            ),
            color=discord.Color.blurple(),
        )
        embed.set_footer(text="Não envie senhas, tokens ou dados pessoais neste canal.")
        await channel.send(content=interaction.user.mention, embed=embed, view=TicketCloseView(), allowed_mentions=discord.AllowedMentions(users=[interaction.user]))
        await send_mod_log(interaction.guild, "Ticket aberto", f"Ticket: {channel.mention}\nMembro: {interaction.user.mention}\nRegistro: #{ticket_id}", discord.Color.blurple())


class TicketCloseView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Fechar ticket", emoji="🔒", style=discord.ButtonStyle.danger, custom_id="tickets:close")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
            await interaction.response.send_message("Este botão só funciona em um ticket.", ephemeral=True)
            return
        record = await bot.db.get_ticket_by_channel(interaction.channel.id)
        if not record or record[2] != "open":
            await interaction.response.send_message("Este ticket já está fechado ou não foi registrado.", ephemeral=True)
            return
        is_staff = interaction.user.guild_permissions.manage_channels or interaction.user.guild_permissions.administrator
        if TICKET_SUPPORT_ROLE_ID and TICKET_SUPPORT_ROLE_ID.isdigit():
            role = interaction.guild.get_role(int(TICKET_SUPPORT_ROLE_ID))
            is_staff = is_staff or (role is not None and role in interaction.user.roles)
        if interaction.user.id != record[1] and not is_staff:
            await interaction.response.send_message("Somente o autor ou a equipe de suporte pode fechar este ticket.", ephemeral=True)
            return
        await bot.db.close_ticket(interaction.channel.id)
        await interaction.channel.edit(name=f"fechado-{interaction.channel.name}"[:90], reason=f"Ticket fechado por {interaction.user}")
        await interaction.channel.set_permissions(interaction.guild.default_role, view_channel=False)
        await interaction.channel.set_permissions(interaction.user, send_messages=False, view_channel=True)
        await interaction.response.send_message(f"Ticket fechado por {interaction.user.mention}.")
        await send_mod_log(interaction.guild, "Ticket fechado", f"Canal: {interaction.channel.mention}\nResponsável: {interaction.user.mention}", discord.Color.dark_grey())


class VerificationView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Verificar-se", emoji="✅", style=discord.ButtonStyle.success, custom_id="verification:verify")
    async def verify(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message("Este botão só funciona dentro de um servidor.", ephemeral=True)
            return
        config = await bot.db.get_verification_config(interaction.guild.id)
        if not config:
            await interaction.response.send_message("A verificação ainda não foi configurada neste servidor.", ephemeral=True)
            return
        role = interaction.guild.get_role(config[2])
        if role is None:
            await interaction.response.send_message("O cargo de verificação configurado não existe mais. Peça ajuda à equipe.", ephemeral=True)
            return
        if role in interaction.user.roles:
            await interaction.response.send_message("Você já está verificado e já possui acesso aos canais liberados.", ephemeral=True)
            return
        if interaction.guild.me and role >= interaction.guild.me.top_role:
            await interaction.response.send_message("A equipe precisa colocar o cargo do bot acima do cargo de verificação.", ephemeral=True)
            return
        try:
            await interaction.user.add_roles(role, reason="Verificação pelo painel do servidor")
            if UNVERIFIED_ROLE_ID.isdigit():
                unverified_role = interaction.guild.get_role(int(UNVERIFIED_ROLE_ID))
                if unverified_role and unverified_role != role:
                    await interaction.user.remove_roles(unverified_role, reason="Cargo removido após verificação")
        except discord.Forbidden:
            await interaction.response.send_message("Não consegui alterar os cargos. Verifique a hierarquia e a permissão Gerenciar Cargos do bot, deixando o bot acima dos dois cargos.", ephemeral=True)
            return
        await interaction.response.send_message(f"✅ Verificação concluída! Você recebeu {role.mention} e os canais liberados devem aparecer agora.", ephemeral=True)
        await send_mod_log(interaction.guild, "Membro verificado", f"Membro: {interaction.user.mention}\nCargo: {role.mention}", discord.Color.green())


class SuggestionView(discord.ui.View):
    def __init__(self, suggestion_id: int):
        super().__init__(timeout=None)
        self.suggestion_id = suggestion_id
        approve = discord.ui.Button(label="Apoiar", emoji="👍", style=discord.ButtonStyle.success, custom_id=f"suggestion:up:{suggestion_id}")
        reject = discord.ui.Button(label="Não apoiar", emoji="👎", style=discord.ButtonStyle.danger, custom_id=f"suggestion:down:{suggestion_id}")
        approve.callback = self.vote_up
        reject.callback = self.vote_down
        self.add_item(approve)
        self.add_item(reject)

    async def _vote(self, interaction: discord.Interaction, vote: int) -> None:
        suggestion = await bot.db.get_suggestion(self.suggestion_id)
        if not suggestion or suggestion[6] != "open":
            await interaction.response.send_message("Esta sugestão não está mais aberta para votação.", ephemeral=True)
            return
        changed, up, down = await bot.db.vote_suggestion(self.suggestion_id, interaction.user.id, vote)
        if not changed:
            await interaction.response.send_message("Seu voto já está registrado dessa forma.", ephemeral=True)
            return
        await interaction.response.send_message(f"Voto registrado. Resultado atual: 👍 {up} | 👎 {down}.", ephemeral=True)
        if interaction.message:
            embed = interaction.message.embeds[0] if interaction.message.embeds else discord.Embed(title="Sugestão")
            embed.set_field_at(1, name="Votação", value=f"👍 {up}  |  👎 {down}", inline=False) if len(embed.fields) > 1 else embed.add_field(name="Votação", value=f"👍 {up}  |  👎 {down}", inline=False)
            await interaction.message.edit(embed=embed)

    async def vote_up(self, interaction: discord.Interaction) -> None:
        await self._vote(interaction, 1)

    async def vote_down(self, interaction: discord.Interaction) -> None:
        await self._vote(interaction, -1)


def giveaway_embed(prize: str, winner_count: int, ends_at: str, giveaway_id: int, ended: bool = False, winners: Optional[list[int]] = None) -> discord.Embed:
    if ended:
        winner_text = ", ".join(f"<@{user_id}>" for user_id in (winners or [])) or "Nenhum participante"
        embed = discord.Embed(title="🎉 Sorteio encerrado", color=discord.Color.dark_gold())
        embed.add_field(name="Prêmio", value=prize, inline=False)
        embed.add_field(name="Vencedor(es)", value=winner_text, inline=False)
        embed.set_footer(text=f"Sorteio #{giveaway_id} finalizado")
        return embed
    embed = discord.Embed(title="🎉 Sorteio", description="Clique em **Participar** para entrar. Você pode consultar a lista de participantes a qualquer momento.", color=discord.Color.gold())
    embed.add_field(name="Prêmio", value=prize, inline=False)
    embed.add_field(name="Vencedores", value=str(winner_count), inline=True)
    embed.add_field(name="Encerramento", value=f"<t:{int(datetime.fromisoformat(ends_at).timestamp())}:R>", inline=True)
    embed.set_footer(text=f"Sorteio #{giveaway_id}")
    return embed


async def finish_giveaway_when_due(giveaway_id: int, ends_at: str) -> None:
    try:
        end_time = datetime.fromisoformat(ends_at)
        delay = (end_time - datetime.now(timezone.utc)).total_seconds()
        if delay > 0:
            await asyncio.sleep(delay)
        row = await bot.db.get_giveaway(giveaway_id)
        if not row or row[7] != "active":
            return
        entries = await bot.db.get_giveaway_entries(giveaway_id)
        winners = random.sample(entries, min(row[5], len(entries))) if entries else []
        closed = await bot.db.end_giveaway(giveaway_id, winners)
        if not closed:
            return
        winner_text = ", ".join(f"<@{user_id}>" for user_id in winners) or "ninguém (sem participantes)"
        channel = bot.get_channel(row[2])
        if channel is None:
            try:
                channel = await bot.fetch_channel(row[2])
            except (discord.NotFound, discord.Forbidden):
                channel = None
        if channel and row[3]:
            try:
                message = await channel.fetch_message(row[3])
                await message.edit(embed=giveaway_embed(row[4], row[5], row[6], giveaway_id, True, winners), view=None)
            except (discord.NotFound, discord.Forbidden):
                log.warning("Não foi possível atualizar a mensagem do sorteio #%s", giveaway_id)
        if channel:
            await channel.send(f"🎉 O sorteio do prêmio **{row[4]}** terminou! Vencedor(es): {winner_text}", allowed_mentions=discord.AllowedMentions(users=True))
        guild = bot.get_guild(row[1])
        if guild:
            await send_mod_log(guild, "Sorteio encerrado", f"Sorteio: #{giveaway_id}\nPrêmio: {row[4]}\nVencedor(es): {winner_text}", discord.Color.gold())
    except asyncio.CancelledError:
        raise
    except Exception:
        log.exception("Erro ao encerrar o sorteio #%s", giveaway_id)


class GiveawayView(discord.ui.View):
    def __init__(self, giveaway_id: int):
        super().__init__(timeout=None)
        self.giveaway_id = giveaway_id
        join_button = discord.ui.Button(label="Participar", emoji="🎟️", style=discord.ButtonStyle.success, custom_id=f"giveaway:join:{giveaway_id}")
        list_button = discord.ui.Button(label="Participantes", emoji="👥", style=discord.ButtonStyle.secondary, custom_id=f"giveaway:list:{giveaway_id}")
        join_button.callback = self.join_giveaway
        list_button.callback = self.list_participants
        self.add_item(join_button)
        self.add_item(list_button)

    async def join_giveaway(self, interaction: discord.Interaction) -> None:
        row = await bot.db.get_giveaway(self.giveaway_id)
        if not row or row[7] != "active":
            await interaction.response.send_message("Este sorteio já foi encerrado.", ephemeral=True)
            return
        if datetime.now(timezone.utc) >= datetime.fromisoformat(row[6]):
            await finish_giveaway_when_due(self.giveaway_id, row[6])
            await interaction.response.send_message("Este sorteio acabou de ser encerrado.", ephemeral=True)
            return
        added = await bot.db.add_giveaway_entry(self.giveaway_id, interaction.user.id)
        if added:
            await interaction.response.send_message("Você entrou no sorteio! Boa sorte!", ephemeral=True)
        else:
            await interaction.response.send_message("Você já está participando deste sorteio.", ephemeral=True)

    async def list_participants(self, interaction: discord.Interaction) -> None:
        row = await bot.db.get_giveaway(self.giveaway_id)
        if not row:
            await interaction.response.send_message("Sorteio não encontrado.", ephemeral=True)
            return
        entries = await bot.db.get_giveaway_entries(self.giveaway_id)
        mentions = [f"<@{user_id}>" for user_id in entries]
        if not mentions:
            text = "Ainda não há participantes."
        else:
            text = ", ".join(mentions)
            if len(text) > 1800:
                text = f"{text[:1800]}\n\n... e mais participantes."
        await interaction.response.send_message(f"👥 **Participantes ({len(entries)})**\n{text}", ephemeral=True)


def is_moderator() -> app_commands.Check:
    return app_commands.checks.has_permissions(manage_messages=True)


def is_configured_member() -> app_commands.Check:
    async def predicate(interaction: discord.Interaction) -> bool:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return False
        if interaction.user.guild_permissions.manage_messages or interaction.user.guild_permissions.administrator:
            return True
        config = await bot.db.get_verification_config(interaction.guild.id)
        allowed_role_ids: set[int] = set()
        if config:
            allowed_role_ids.add(config[2])
        if MEMBER_ROLE_ID and MEMBER_ROLE_ID.isdigit():
            allowed_role_ids.add(int(MEMBER_ROLE_ID))
        if MEMBER_COMMAND_ROLE_ID and MEMBER_COMMAND_ROLE_ID.isdigit():
            allowed_role_ids.add(int(MEMBER_COMMAND_ROLE_ID))
        if not allowed_role_ids:
            return True
        return any(role in interaction.user.roles for role_id in allowed_role_ids if (role := interaction.guild.get_role(role_id)) is not None)

    return app_commands.check(predicate)


async def send_mod_log(guild: discord.Guild, title: str, description: str, color: discord.Color = discord.Color.orange()) -> None:
    if not MOD_LOG_CHANNEL_ID or not MOD_LOG_CHANNEL_ID.isdigit():
        return
    channel = guild.get_channel(int(MOD_LOG_CHANNEL_ID))
    if isinstance(channel, discord.TextChannel):
        embed = discord.Embed(title=title, description=description, color=color, timestamp=datetime.now(timezone.utc))
        try:
            await channel.send(embed=embed)
        except discord.Forbidden:
            log.warning("Sem permissão para enviar logs no canal %s", channel.id)


def suggestion_embed(suggestion_id: int, author: discord.Member, content: str) -> discord.Embed:
    embed = discord.Embed(title=f"💡 Sugestão #{suggestion_id}", description=content, color=discord.Color.blurple())
    embed.add_field(name="Autor", value=author.mention, inline=True)
    embed.add_field(name="Votação", value="👍 0  |  👎 0", inline=False)
    embed.set_footer(text="Use os botões para votar. Cada pessoa pode ter um voto ativo.")
    return embed


@bot.tree.command(name="sugestao", description="Envia uma sugestão para a comunidade votar")
@is_configured_member()
async def sugestao(interaction: discord.Interaction, texto: app_commands.Range[str, 5, 1500]) -> None:
    if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel) or not isinstance(interaction.user, discord.Member):
        await interaction.response.send_message("Use este comando em um canal de texto do servidor.", ephemeral=True)
        return
    if not SUGGESTIONS_CHANNEL_ID.isdigit():
        await interaction.response.send_message("O canal de sugestões ainda não foi configurado corretamente.", ephemeral=True)
        return
    suggestions_channel = interaction.guild.get_channel(int(SUGGESTIONS_CHANNEL_ID))
    if not isinstance(suggestions_channel, discord.TextChannel):
        await interaction.response.send_message("Não encontrei o canal de sugestões configurado.", ephemeral=True)
        return
    if interaction.channel.id != suggestions_channel.id:
        await interaction.response.send_message(f"Use o canal de sugestões {suggestions_channel.mention} para enviar uma ideia.", ephemeral=True)
        return
    suggestion_id = await bot.db.create_suggestion(interaction.guild.id, suggestions_channel.id, interaction.user.id, texto)
    embed = suggestion_embed(suggestion_id, interaction.user, texto)
    message = await suggestions_channel.send(embed=embed, view=SuggestionView(suggestion_id))
    await bot.db.set_suggestion_message(suggestion_id, message.id)
    await interaction.response.send_message(f"Sugestão publicada: {message.jump_url}", ephemeral=True)


@bot.tree.command(name="configurarautorole", description="Configura um cargo automático para novos membros")
@app_commands.checks.has_permissions(manage_guild=True)
async def configurarautorole(interaction: discord.Interaction, cargo: discord.Role) -> None:
    if not interaction.guild or not interaction.guild.me:
        await interaction.response.send_message("Este comando só funciona dentro de um servidor.", ephemeral=True)
        return
    if cargo.is_default() or cargo.managed or cargo >= interaction.guild.me.top_role:
        await interaction.response.send_message("Escolha um cargo normal abaixo do cargo do bot.", ephemeral=True)
        return
    await bot.db.set_auto_role_config(interaction.guild.id, cargo.id)
    await bot.db.audit_config(interaction.guild.id, interaction.user.id, "autorole", f"Cargo configurado: {cargo.id}")
    await send_mod_log(interaction.guild, "Configuração alterada", f"Responsável: {interaction.user.mention}\nAutorole: {cargo.mention}", discord.Color.blue())
    await interaction.response.send_message(f"✅ Novos membros receberão automaticamente {cargo.mention}. Isso é separado da verificação.", ephemeral=True)


@bot.tree.command(name="statusbot", description="Mostra o status operacional do bot")
async def statusbot(interaction: discord.Interaction) -> None:
    db_ok = os.path.isfile(DB_PATH)
    embed = discord.Embed(title="📊 Status do bot", color=discord.Color.green() if db_ok else discord.Color.red())
    embed.add_field(name="Latência", value=f"{round(bot.latency * 1000)} ms", inline=True)
    embed.add_field(name="Servidores", value=str(len(bot.guilds)), inline=True)
    embed.add_field(name="Banco SQLite", value="OK" if db_ok else "Não encontrado", inline=True)
    embed.add_field(name="AFK", value="Ativo" if bot.afk_task and not bot.afk_task.done() else "Inativo", inline=True)
    embed.set_footer(text=f"Python {os.sys.version.split()[0]}")
    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="configurarafk", description="Configura o canal e o tempo para mover membros inativos")
@app_commands.checks.has_permissions(manage_guild=True)
async def configurarafk(interaction: discord.Interaction, canal: discord.VoiceChannel, minutos: app_commands.Range[int, 1, 120] = 5) -> None:
    if not interaction.guild:
        await interaction.response.send_message("Este comando só funciona dentro de um servidor.", ephemeral=True)
        return
    await bot.db.set_afk_config(interaction.guild.id, canal.id, minutos)
    await bot.db.audit_config(interaction.guild.id, interaction.user.id, "afk", f"Canal: {canal.id}; minutos: {minutos}")
    await send_mod_log(interaction.guild, "Configuração alterada", f"Responsável: {interaction.user.mention}\nAFK: {canal.mention} após {minutos} minuto(s)", discord.Color.blue())
    await interaction.response.send_message(
        f"💤 AFK configurado em {canal.mention}: membros inativos por {minutos} minuto(s) serão movidos para lá.",
        ephemeral=True,
    )


@bot.tree.command(name="prioridadeticket", description="Define a prioridade do ticket atual")
@app_commands.choices(nivel=[
    app_commands.Choice(name="Baixa", value="baixa"),
    app_commands.Choice(name="Normal", value="normal"),
    app_commands.Choice(name="Alta", value="alta"),
    app_commands.Choice(name="Urgente", value="urgente"),
])
async def prioridadeticket(interaction: discord.Interaction, nivel: app_commands.Choice[str]) -> None:
    if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
        await interaction.response.send_message("Use este comando dentro de um ticket.", ephemeral=True)
        return
    record = await bot.db.get_ticket_by_channel(interaction.channel.id)
    is_staff = interaction.user.guild_permissions.manage_channels or interaction.user.guild_permissions.administrator
    if TICKET_SUPPORT_ROLE_ID and TICKET_SUPPORT_ROLE_ID.isdigit():
        role = interaction.guild.get_role(int(TICKET_SUPPORT_ROLE_ID))
        is_staff = is_staff or (role is not None and role in getattr(interaction.user, "roles", []))
    if not record or record[2] != "open" or not is_staff:
        await interaction.response.send_message("Somente a equipe pode definir a prioridade de um ticket aberto.", ephemeral=True)
        return
    base_name = re.sub(r"^(baixa|normal|alta|urgente)-", "", interaction.channel.name)
    await interaction.channel.edit(name=f"{nivel.value}-{base_name}"[:90], reason=f"Prioridade definida por {interaction.user}")
    await send_mod_log(interaction.guild, "Prioridade de ticket alterada", f"Canal: {interaction.channel.mention}\nNível: {nivel.name}\nResponsável: {interaction.user.mention}", discord.Color.orange())
    await interaction.response.send_message(f"Prioridade definida como **{nivel.name}**.")


@bot.tree.command(name="configurarverificacao", description="Configura o canal e o cargo liberado após a verificação")
@app_commands.checks.has_permissions(manage_guild=True)
async def configurarverificacao(interaction: discord.Interaction, canal: discord.TextChannel, cargo: discord.Role) -> None:
    if not interaction.guild or not interaction.guild.me:
        await interaction.response.send_message("Este comando só funciona dentro de um servidor.", ephemeral=True)
        return
    if cargo.is_default() or cargo.managed:
        await interaction.response.send_message("Escolha um cargo normal do servidor, não um cargo integrado.", ephemeral=True)
        return
    if cargo >= interaction.guild.me.top_role:
        await interaction.response.send_message("Coloque o cargo do bot acima do cargo escolhido para que ele consiga entregá-lo.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)

    old_config = await bot.db.get_verification_config(interaction.guild.id)
    if old_config:
        old_channel = interaction.guild.get_channel(old_config[1])
        if isinstance(old_channel, discord.TextChannel) and old_config[3]:
            try:
                old_message = await old_channel.fetch_message(old_config[3])
                await old_message.delete()
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass

    panel = discord.Embed(
        title="🔐 Verificação do servidor",
        description=(
            "Para liberar o acesso aos canais da comunidade, clique no botão abaixo.\n\n"
            f"Após a verificação, você receberá o cargo {cargo.mention}."
        ),
        color=discord.Color.green(),
    )
    panel.set_footer(text="Se o botão não funcionar, procure a equipe do servidor.")
    try:
        message = await canal.send(embed=panel, view=VerificationView())
    except discord.Forbidden:
        await interaction.followup.send("Não consigo enviar mensagens nesse canal. Dê ao bot Ver Canal e Enviar Mensagens.", ephemeral=True)
        return

    await bot.db.set_verification_config(interaction.guild.id, canal.id, cargo.id, message.id)
    await bot.db.audit_config(interaction.guild.id, interaction.user.id, "verificacao", f"Canal: {canal.id}; cargo: {cargo.id}")
    await send_mod_log(interaction.guild, "Configuração alterada", f"Responsável: {interaction.user.mention}\nVerificação: {canal.mention}\nCargo: {cargo.mention}", discord.Color.blue())
    changed = 0
    skipped = 0
    failed = 0
    ticket_category_id = int(TICKET_CATEGORY_ID) if TICKET_CATEGORY_ID and TICKET_CATEGORY_ID.isdigit() else None
    for target in interaction.guild.channels:
        if target.id == canal.id:
            try:
                await target.set_permissions(interaction.guild.default_role, view_channel=True, send_messages=False, reason="Canal de verificação")
                await target.set_permissions(cargo, view_channel=True, reason="Canal de verificação")
                changed += 1
            except (discord.Forbidden, discord.HTTPException):
                failed += 1
            continue
        parent_id = getattr(target, "category_id", None)
        if target.id == ticket_category_id or parent_id == ticket_category_id:
            skipped += 1
            continue
        try:
            await target.set_permissions(interaction.guild.default_role, view_channel=False, reason="Bloqueio até a verificação")
            await target.set_permissions(cargo, view_channel=True, reason="Liberação após verificação")
            changed += 1
        except (discord.Forbidden, discord.HTTPException):
            failed += 1

    texto = (
        f"✅ Verificação configurada em {canal.mention}. Cargo liberado: {cargo.mention}.\n"
        f"Apliquei o bloqueio/liberação em {changed} canais/categorias."
    )
    if skipped:
        texto += f" Pulei {skipped} canal(is) da categoria de tickets para não expor tickets privados."
    if failed:
        texto += f" Não consegui alterar {failed} canal(is); confira as permissões do bot."
    await interaction.followup.send(texto, ephemeral=True)


@bot.tree.command(name="regras", description="Exibe as regras do servidor")
@is_configured_member()
async def regras(interaction: discord.Interaction) -> None:
    if not interaction.guild or not RULES_CHANNEL_ID or not RULES_CHANNEL_ID.isdigit():
        await interaction.response.send_message("Configure RULES_CHANNEL_ID no Railway antes de usar este comando.", ephemeral=True)
        return
    canal_regras = interaction.guild.get_channel(int(RULES_CHANNEL_ID))
    if not isinstance(canal_regras, discord.TextChannel):
        await interaction.response.send_message("Não encontrei o canal de regras configurado.", ephemeral=True)
        return
    embed = discord.Embed(
        title="📜 Leia as regras do servidor",
        description="Clique no botão abaixo para abrir o canal oficial de regras e leia tudo antes de participar.",
        color=discord.Color.from_rgb(88, 101, 242),
    )
    embed.set_footer(text="Respeite as regras para participar da comunidade.")
    view = discord.ui.View(timeout=None)
    view.add_item(discord.ui.Button(
        label="📜 Abrir canal de regras",
        style=discord.ButtonStyle.link,
        url=f"https://discord.com/channels/{interaction.guild.id}/{canal_regras.id}",
    ))
    await interaction.response.send_message(embed=embed, view=view, allowed_mentions=discord.AllowedMentions.none())


@bot.tree.command(name="enquete", description="Cria uma enquete com duas ou mais opções")
@app_commands.describe(
    pergunta="Pergunta da enquete",
    opcao1="Primeira opção",
    opcao2="Segunda opção",
    opcao3="Terceira opção (opcional)",
    opcao4="Quarta opção (opcional)",
)
@is_moderator()
async def enquete(
    interaction: discord.Interaction,
    pergunta: app_commands.Range[str, 1, 250],
    opcao1: app_commands.Range[str, 1, 100],
    opcao2: app_commands.Range[str, 1, 100],
    opcao3: Optional[app_commands.Range[str, 1, 100]] = None,
    opcao4: Optional[app_commands.Range[str, 1, 100]] = None,
) -> None:
    opcoes = [opcao1, opcao2] + [opcao for opcao in (opcao3, opcao4) if opcao]
    emojis = ["1️⃣", "2️⃣", "3️⃣", "4️⃣"]
    descricao = "\n".join(f"{emojis[index]} {opcao}" for index, opcao in enumerate(opcoes))
    embed = discord.Embed(title="📊 Enquete", description=f"**{pergunta}**\n\n{descricao}", color=discord.Color.blurple())
    embed.set_footer(text=f"Enquete criada por {interaction.user.display_name} • Reaja com uma opção")
    mensagem = await interaction.channel.send(embed=embed) if interaction.channel else None
    if mensagem:
        for emoji in emojis[:len(opcoes)]:
            await mensagem.add_reaction(emoji)
    await interaction.response.send_message("Enquete criada.", ephemeral=True)


@bot.tree.command(name="anuncio", description="Publica uma atualização, novidade ou anúncio")
@app_commands.describe(
    tipo="Categoria que aparecerá no título do anúncio",
    mensagem="Texto do anúncio",
    canal="Canal onde o anúncio será publicado (opcional)",
)
@app_commands.choices(tipo=[
    app_commands.Choice(name="Atualização", value="atualizacao"),
    app_commands.Choice(name="Novidade", value="novidade"),
    app_commands.Choice(name="Anúncio geral", value="anuncio"),
])
@app_commands.checks.has_permissions(manage_guild=True)
async def anuncio(
    interaction: discord.Interaction,
    tipo: app_commands.Choice[str],
    mensagem: app_commands.Range[str, 1, 2000],
    canal: Optional[discord.TextChannel] = None,
) -> None:
    destino = canal or interaction.channel
    if not isinstance(destino, discord.TextChannel):
        await interaction.response.send_message("Escolha um canal de texto válido.", ephemeral=True)
        return
    titulos = {
        "atualizacao": "🔄 Atualização",
        "novidade": "✨ Novidade",
        "anuncio": "📢 Anúncio",
    }
    cores = {
        "atualizacao": discord.Color.blue(),
        "novidade": discord.Color.green(),
        "anuncio": discord.Color.gold(),
    }
    embed = discord.Embed(
        title=titulos[tipo.value],
        description=mensagem,
        color=cores[tipo.value],
        timestamp=datetime.now(timezone.utc),
    )
    bot_user = interaction.client.user
    if bot_user:
        embed.set_author(name=bot_user.display_name, icon_url=bot_user.display_avatar.url)
        embed.set_footer(text="Enviado pelo bot")
    else:
        embed.set_footer(text="Enviado pelo bot")
    await destino.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
    await interaction.response.send_message(f"Anúncio publicado em {destino.mention}.", ephemeral=True)


@bot.tree.command(name="testboasvindas", description="Envia uma prévia da mensagem de boas-vindas")
@app_commands.checks.has_permissions(manage_guild=True)
async def testboasvindas(interaction: discord.Interaction) -> None:
    if not interaction.guild or not WELCOME_CHANNEL_ID or not WELCOME_CHANNEL_ID.isdigit():
        await interaction.response.send_message("Configure WELCOME_CHANNEL_ID no Railway antes de testar.", ephemeral=True)
        return
    channel = interaction.guild.get_channel(int(WELCOME_CHANNEL_ID))
    if not isinstance(channel, discord.TextChannel) or not isinstance(interaction.user, discord.Member):
        await interaction.response.send_message("Não encontrei o canal de boas-vindas configurado.", ephemeral=True)
        return
    member = interaction.user
    embed = discord.Embed(
        title="✨ Seja muito bem-vindo(a)!",
        description=f"Olá, {member.mention}! Esta é uma prévia da mensagem de boas-vindas.\n\nExplore os canais, leia as regras e aproveite o servidor.",
        color=discord.Color.from_rgb(88, 101, 242),
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.add_field(name="👤 Membro", value=member.mention)
    embed.add_field(name="👥 Membros", value=str(interaction.guild.member_count or "—"))
    embed.add_field(name="📅 Conta criada", value=discord.utils.format_dt(member.created_at, style="D"))
    welcome_file = None
    if WELCOME_IMAGE_FILE and os.path.isfile(WELCOME_IMAGE_FILE):
        filename = os.path.basename(WELCOME_IMAGE_FILE)
        welcome_file = discord.File(WELCOME_IMAGE_FILE, filename=filename)
        embed.set_image(url=f"attachment://{filename}")
    elif WELCOME_IMAGE_URL and WELCOME_IMAGE_URL.startswith(("http://", "https://")):
        embed.set_image(url=WELCOME_IMAGE_URL)
    embed.set_footer(text=f"Bem-vindo(a) à comunidade {interaction.guild.name}!")
    view = discord.ui.View(timeout=None)
    if RULES_CHANNEL_ID and RULES_CHANNEL_ID.isdigit():
        view.add_item(discord.ui.Button(label="📜 Ler as regras", style=discord.ButtonStyle.link, url=f"https://discord.com/channels/{interaction.guild.id}/{RULES_CHANNEL_ID}"))
    await channel.send(content=f"Prévia solicitada por {member.mention}", embed=embed, view=view, file=welcome_file, allowed_mentions=discord.AllowedMentions(users=[member]))
    await interaction.response.send_message(f"Prévia enviada em {channel.mention}.", ephemeral=True)


@bot.tree.command(name="enviarregras", description="Publica as regras no canal de regras configurado")
@app_commands.checks.has_permissions(manage_guild=True)
async def enviarregras(interaction: discord.Interaction) -> None:
    if not interaction.guild or not RULES_CHANNEL_ID or not RULES_CHANNEL_ID.isdigit():
        await interaction.response.send_message("Configure RULES_CHANNEL_ID no Railway antes de usar este comando.", ephemeral=True)
        return
    channel = interaction.guild.get_channel(int(RULES_CHANNEL_ID))
    if not isinstance(channel, discord.TextChannel):
        await interaction.response.send_message("Não encontrei o canal de regras configurado.", ephemeral=True)
        return
    embed = discord.Embed(
        title="📜 Regras do servidor",
        description=RULES_TEXT,
        color=discord.Color.from_rgb(88, 101, 242),
    )
    embed.set_footer(text=f"Publicado por {interaction.user.display_name} • Leia antes de participar")
    await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
    await interaction.response.send_message(f"Regras publicadas em {channel.mention}.", ephemeral=True)


@bot.tree.command(name="painelticket", description="Publica o painel para abrir tickets")
@app_commands.checks.has_permissions(manage_guild=True)
async def painelticket(interaction: discord.Interaction) -> None:
    if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
        await interaction.response.send_message("Use este comando em um canal de texto do servidor.", ephemeral=True)
        return
    embed = discord.Embed(
        title="🎫 Atendimento",
        description=(
            "Precisa de ajuda? Clique no botão abaixo para abrir um ticket privado.\n\n"
            "Explique seu problema com detalhes e aguarde a equipe. Não envie senhas, tokens ou dados pessoais."
        ),
        color=discord.Color.blurple(),
    )
    embed.set_footer(text=f"Atendimento de {interaction.guild.name}")
    ticket_file = None
    if TICKET_IMAGE_FILE and os.path.isfile(TICKET_IMAGE_FILE):
        filename = os.path.basename(TICKET_IMAGE_FILE)
        ticket_file = discord.File(TICKET_IMAGE_FILE, filename=filename)
        embed.set_image(url=f"attachment://{filename}")
    elif TICKET_IMAGE_URL and TICKET_IMAGE_URL.startswith(("http://", "https://")):
        embed.set_image(url=TICKET_IMAGE_URL)
    await interaction.channel.send(embed=embed, view=TicketPanelView(), file=ticket_file)
    await interaction.response.send_message(f"Painel de tickets publicado em {interaction.channel.mention}.", ephemeral=True)


@bot.tree.command(name="ping", description="Verifica a latência do bot")
@is_configured_member()
async def ping(interaction: discord.Interaction) -> None:
    await interaction.response.send_message(f"Pong! Latência: **{round(bot.latency * 1000)} ms**", ephemeral=True)


@bot.tree.command(name="servidor", description="Exibe informações do servidor")
@is_configured_member()
async def servidor(interaction: discord.Interaction) -> None:
    if not interaction.guild:
        await interaction.response.send_message("Este comando só funciona dentro de um servidor.", ephemeral=True)
        return
    guild = interaction.guild
    embed = discord.Embed(title=guild.name, color=discord.Color.blurple())
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    embed.add_field(name="Dono", value=f"<@{guild.owner_id}>")
    embed.add_field(name="Membros", value=str(guild.member_count))
    embed.add_field(name="Canais", value=str(len(guild.channels)))
    embed.add_field(name="Criado em", value=discord.utils.format_dt(guild.created_at, style="D"), inline=False)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="usuario", description="Exibe informações de um usuário")
@is_configured_member()
@app_commands.describe(membro="Usuário que você quer consultar")
async def usuario(interaction: discord.Interaction, membro: Optional[discord.Member] = None) -> None:
    membro = membro or interaction.user
    embed = discord.Embed(title=f"Perfil de {membro.display_name}", color=membro.color)
    embed.set_thumbnail(url=membro.display_avatar.url)
    embed.add_field(name="Usuário", value=str(membro), inline=False)
    embed.add_field(name="ID", value=str(membro.id))
    embed.add_field(name="Entrou no servidor", value=discord.utils.format_dt(membro.joined_at, style="D") if membro.joined_at else "Desconhecido")
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="avatar", description="Mostra o avatar de um usuário")
@is_configured_member()
@app_commands.describe(membro="Usuário que você quer consultar")
async def avatar(interaction: discord.Interaction, membro: Optional[discord.Member] = None) -> None:
    membro = membro or interaction.user
    embed = discord.Embed(title=f"Avatar de {membro.display_name}", color=discord.Color.blurple())
    embed.set_image(url=membro.display_avatar.url)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="dado", description="Rola um dado com a quantidade de lados escolhida")
@is_configured_member()
@app_commands.describe(lados="Quantidade de lados do dado, entre 2 e 100")
async def dado(interaction: discord.Interaction, lados: app_commands.Range[int, 2, 100] = 6) -> None:
    resultado = random.randint(1, lados)
    await interaction.response.send_message(f"🎲 {interaction.user.mention} rolou um d{lados} e tirou **{resultado}**!")


@bot.tree.command(name="moeda", description="Joga uma moeda para decidir entre cara e coroa")
@is_configured_member()
async def moeda(interaction: discord.Interaction) -> None:
    resultado = random.choice(("Cara", "Coroa"))
    await interaction.response.send_message(f"🪙 A moeda caiu em **{resultado}**!")


@bot.tree.command(name="escolher", description="Escolhe aleatoriamente uma opção da sua lista")
@is_configured_member()
@app_commands.describe(opcoes="Opções separadas por vírgula, por exemplo: pizza, hambúrguer, sushi")
async def escolher(interaction: discord.Interaction, opcoes: app_commands.Range[str, 3, 1000]) -> None:
    lista = [opcao.strip() for opcao in opcoes.split(",") if opcao.strip()]
    if len(lista) < 2:
        await interaction.response.send_message("Informe pelo menos duas opções separadas por vírgula.", ephemeral=True)
        return
    escolhida = random.choice(lista)
    await interaction.response.send_message(f"🤔 Entre as opções informadas, eu escolho: **{escolhida}**")


@bot.tree.command(name="sorteio", description="Cria um sorteio com participação e encerramento automático")
@is_moderator()
@app_commands.describe(
    premio="Prêmio do sorteio",
    vencedores="Quantidade de vencedores, entre 1 e 10",
    duracao="Duração em minutos, entre 1 e 10080 (7 dias)",
)
async def sorteio(
    interaction: discord.Interaction,
    premio: app_commands.Range[str, 1, 500],
    vencedores: app_commands.Range[int, 1, 10],
    duracao: app_commands.Range[int, 1, 10080],
) -> None:
    if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
        await interaction.response.send_message("Este comando só funciona em um canal de texto do servidor.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    ends_at = (datetime.now(timezone.utc) + timedelta(minutes=duracao)).isoformat()
    sorteio_id = await bot.db.create_giveaway(interaction.guild.id, interaction.channel.id, premio, vencedores, ends_at, interaction.user.id)
    message = await interaction.channel.send(
        embed=giveaway_embed(premio, vencedores, ends_at, sorteio_id),
        view=GiveawayView(sorteio_id),
        allowed_mentions=discord.AllowedMentions.none(),
    )
    await bot.db.set_giveaway_message(sorteio_id, message.id)
    bot.schedule_giveaway(sorteio_id, ends_at)
    await interaction.followup.send(f"Sorteio #{sorteio_id} criado em {interaction.channel.mention}.", ephemeral=True)


@bot.tree.command(name="limpar", description="Apaga mensagens recentes do canal")
@app_commands.describe(quantidade="Quantidade de mensagens, entre 1 e 100")
@is_moderator()
async def limpar(interaction: discord.Interaction, quantidade: app_commands.Range[int, 1, 100]) -> None:
    if not isinstance(interaction.channel, discord.TextChannel):
        await interaction.response.send_message("Este comando só funciona em canais de texto.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    deleted = await interaction.channel.purge(limit=quantidade)
    await interaction.followup.send(f"Apaguei **{len(deleted)}** mensagens.", ephemeral=True)
    await send_mod_log(interaction.guild, "Mensagens apagadas", f"Moderador: {interaction.user.mention}\nCanal: {interaction.channel.mention}\nQuantidade: {len(deleted)}", discord.Color.blue())


@bot.tree.command(name="avisar", description="Registra uma advertência para um membro")
@app_commands.describe(membro="Membro que receberá a advertência", motivo="Motivo da advertência")
@is_moderator()
async def avisar(interaction: discord.Interaction, membro: discord.Member, motivo: app_commands.Range[str, 1, 500]) -> None:
    if membro.id == interaction.user.id:
        await interaction.response.send_message("Você não pode advertir a si mesmo.", ephemeral=True)
        return
    warning_id = await bot.db.add_warning(interaction.guild_id, membro.id, interaction.user.id, motivo)
    embed = discord.Embed(title="Advertência registrada", color=discord.Color.orange())
    embed.add_field(name="Membro", value=membro.mention)
    embed.add_field(name="Motivo", value=motivo, inline=False)
    embed.set_footer(text=f"Advertência #{warning_id}")
    await interaction.response.send_message(embed=embed)
    await send_mod_log(interaction.guild, "Nova advertência", f"Membro: {membro.mention}\nModerador: {interaction.user.mention}\nMotivo: {motivo}")


@bot.tree.command(name="avisos", description="Consulta as advertências de um membro")
@app_commands.describe(membro="Membro que você quer consultar")
@is_moderator()
async def avisos(interaction: discord.Interaction, membro: discord.Member) -> None:
    rows = await bot.db.get_warnings(interaction.guild_id, membro.id)
    if not rows:
        await interaction.response.send_message(f"{membro.mention} não possui advertências.", ephemeral=True)
        return
    lines = [f"**#{row[0]}** — <@{row[1]}> — {row[2]} _({row[3]})_" for row in rows[:15]]
    await interaction.response.send_message(f"Advertências de {membro.mention} ({len(rows)}):\n" + "\n".join(lines), ephemeral=True)


@bot.tree.command(name="expulsar", description="Expulsa um membro do servidor")
@app_commands.describe(membro="Membro a expulsar", motivo="Motivo da expulsão")
@app_commands.checks.has_permissions(kick_members=True)
async def expulsar(interaction: discord.Interaction, membro: discord.Member, motivo: str = "Não informado") -> None:
    if membro.top_role >= interaction.user.top_role and interaction.user != interaction.guild.owner:
        await interaction.response.send_message("Seu cargo precisa estar acima do cargo do membro.", ephemeral=True)
        return
    await membro.kick(reason=f"{interaction.user}: {motivo}")
    await interaction.response.send_message(f"{membro} foi expulso. Motivo: {motivo}")
    await send_mod_log(interaction.guild, "Membro expulso", f"Membro: {membro}\nModerador: {interaction.user.mention}\nMotivo: {motivo}", discord.Color.red())


@bot.tree.command(name="banir", description="Bane um membro do servidor")
@app_commands.describe(membro="Membro a banir", motivo="Motivo do banimento")
@app_commands.checks.has_permissions(ban_members=True)
async def banir(interaction: discord.Interaction, membro: discord.Member, motivo: str = "Não informado") -> None:
    if membro.top_role >= interaction.user.top_role and interaction.user != interaction.guild.owner:
        await interaction.response.send_message("Seu cargo precisa estar acima do cargo do membro.", ephemeral=True)
        return
    await membro.ban(reason=f"{interaction.user}: {motivo}", delete_message_seconds=0)
    await interaction.response.send_message(f"{membro} foi banido. Motivo: {motivo}")
    await send_mod_log(interaction.guild, "Membro banido", f"Membro: {membro}\nModerador: {interaction.user.mention}\nMotivo: {motivo}", discord.Color.dark_red())


@bot.tree.command(name="desbanir", description="Remove o banimento de um usuário pelo ID")
@app_commands.describe(usuario_id="ID numérico do usuário banido")
@app_commands.checks.has_permissions(ban_members=True)
async def desbanir(interaction: discord.Interaction, usuario_id: str) -> None:
    if not interaction.guild or not usuario_id.isdigit():
        await interaction.response.send_message("Informe um ID numérico válido.", ephemeral=True)
        return
    user = discord.Object(id=int(usuario_id))
    try:
        ban_entry = await interaction.guild.fetch_ban(user)
    except discord.NotFound:
        await interaction.response.send_message("Esse usuário não está banido ou o ID está incorreto.", ephemeral=True)
        return
    await interaction.guild.unban(ban_entry.user, reason=f"Desbanido por {interaction.user}")
    await interaction.response.send_message(f"O usuário **{ban_entry.user}** foi desbanido.")
    await send_mod_log(interaction.guild, "Membro desbanido", f"Usuário: {ban_entry.user}\nModerador: {interaction.user.mention}", discord.Color.green())


@bot.tree.command(name="silenciar", description="Impede um membro de falar temporariamente")
@app_commands.describe(membro="Membro que será silenciado", duracao="Duração em minutos, de 1 a 40320", motivo="Motivo do silêncio")
@app_commands.checks.has_permissions(moderate_members=True)
async def silenciar(interaction: discord.Interaction, membro: discord.Member, duracao: app_commands.Range[int, 1, 40320], motivo: str = "Não informado") -> None:
    if membro.top_role >= interaction.user.top_role and interaction.user != interaction.guild.owner:
        await interaction.response.send_message("Seu cargo precisa estar acima do cargo do membro.", ephemeral=True)
        return
    if membro.top_role >= interaction.guild.me.top_role:
        await interaction.response.send_message("Meu cargo precisa estar acima do cargo desse membro.", ephemeral=True)
        return
    until = discord.utils.utcnow() + timedelta(minutes=duracao)
    await membro.timeout(until, reason=f"{interaction.user}: {motivo}")
    await interaction.response.send_message(f"{membro.mention} foi silenciado por **{duracao} minutos**. Motivo: {motivo}")
    await send_mod_log(interaction.guild, "Membro silenciado", f"Membro: {membro.mention}\nModerador: {interaction.user.mention}\nDuração: {duracao} min\nMotivo: {motivo}", discord.Color.orange())


@bot.tree.command(name="dessilenciar", description="Remove o silêncio temporário de um membro")
@app_commands.describe(membro="Membro que será dessilenciado")
@app_commands.checks.has_permissions(moderate_members=True)
async def dessilenciar(interaction: discord.Interaction, membro: discord.Member) -> None:
    await membro.timeout(None, reason=f"Dessilenciado por {interaction.user}")
    await interaction.response.send_message(f"O silêncio de {membro.mention} foi removido.")
    await send_mod_log(interaction.guild, "Membro dessilenciado", f"Membro: {membro.mention}\nModerador: {interaction.user.mention}", discord.Color.green())


@bot.tree.command(name="trancar", description="Impede membros comuns de enviar mensagens neste canal")
@app_commands.checks.has_permissions(manage_channels=True)
async def trancar(interaction: discord.Interaction) -> None:
    if not isinstance(interaction.channel, discord.TextChannel):
        await interaction.response.send_message("Este comando só funciona em canal de texto.", ephemeral=True)
        return
    await interaction.channel.set_permissions(interaction.guild.default_role, send_messages=False, reason=f"Trancado por {interaction.user}")
    await interaction.response.send_message("Canal trancado. Apenas cargos com permissão específica poderão falar.")
    await send_mod_log(interaction.guild, "Canal trancado", f"Canal: {interaction.channel.mention}\nModerador: {interaction.user.mention}", discord.Color.red())


@bot.tree.command(name="destrancar", description="Permite novamente mensagens de membros comuns")
@app_commands.checks.has_permissions(manage_channels=True)
async def destrancar(interaction: discord.Interaction) -> None:
    if not isinstance(interaction.channel, discord.TextChannel):
        await interaction.response.send_message("Este comando só funciona em canal de texto.", ephemeral=True)
        return
    await interaction.channel.set_permissions(interaction.guild.default_role, send_messages=None, reason=f"Destrancado por {interaction.user}")
    await interaction.response.send_message("Canal destrancado.")
    await send_mod_log(interaction.guild, "Canal destrancado", f"Canal: {interaction.channel.mention}\nModerador: {interaction.user.mention}", discord.Color.green())


@bot.tree.command(name="slowmode", description="Define o modo lento de um canal")
@app_commands.describe(segundos="Segundos entre mensagens, de 0 a 21600")
@app_commands.checks.has_permissions(manage_channels=True)
async def slowmode(interaction: discord.Interaction, segundos: app_commands.Range[int, 0, 21600]) -> None:
    if not isinstance(interaction.channel, discord.TextChannel):
        await interaction.response.send_message("Este comando só funciona em canal de texto.", ephemeral=True)
        return
    await interaction.channel.edit(slowmode_delay=segundos, reason=f"Modo lento alterado por {interaction.user}")
    await interaction.response.send_message(f"Modo lento definido para **{segundos} segundos**.")
    await send_mod_log(interaction.guild, "Modo lento alterado", f"Canal: {interaction.channel.mention}\nModerador: {interaction.user.mention}\nSegundos: {segundos}", discord.Color.blue())


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
    if isinstance(error, app_commands.MissingPermissions):
        message = "Você não tem a permissão necessária para usar este comando."
    elif isinstance(error, app_commands.BotMissingPermissions):
        message = "Eu não tenho as permissões necessárias para executar esta ação."
    elif isinstance(error, app_commands.CommandOnCooldown):
        message = f"Aguarde {error.retry_after:.1f}s antes de tentar novamente."
    elif isinstance(error, app_commands.CheckFailure):
        message = "Você precisa do cargo de membro configurado para usar este comando."
    else:
        log.exception("Erro em comando slash", exc_info=error)
        message = "Ocorreu um erro inesperado. Verifique os logs do bot."
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


if __name__ == "__main__":
    if not TOKEN or TOKEN == "cole_o_token_aqui":
        raise SystemExit("Defina DISCORD_TOKEN no arquivo .env antes de iniciar o bot.")
    bot.run(TOKEN)
