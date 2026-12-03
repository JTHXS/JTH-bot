from __future__ import annotations

import logging
import os
import random
import re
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
WELCOME_IMAGE_URL = os.getenv("WELCOME_IMAGE_URL")
WELCOME_IMAGE_FILE = os.getenv("WELCOME_IMAGE_FILE", "assets/welcome.gif")
TICKET_CATEGORY_ID = os.getenv("TICKET_CATEGORY_ID")
TICKET_SUPPORT_ROLE_ID = os.getenv("TICKET_SUPPORT_ROLE_ID")
TICKET_IMAGE_URL = os.getenv("TICKET_IMAGE_URL")
TICKET_IMAGE_FILE = os.getenv("TICKET_IMAGE_FILE", "assets/ticket.png")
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

class ProBot(commands.Bot):
    def __init__(self) -> None:
        super().__init__(command_prefix="!", intents=intents, help_command=None)
        self.db = Database(DB_PATH)
        self.message_cache: dict[int, tuple[int, str, int]] = {}
        self.filtered_message_ids: set[int] = set()
        self.spam_tracker: defaultdict[tuple[int, int], deque[float]] = defaultdict(deque)
        self.join_tracker: defaultdict[int, deque[float]] = defaultdict(deque)
        self.raid_alerted: dict[int, float] = {}

    async def setup_hook(self) -> None:
        await self.db.setup()
        self.add_view(TicketPanelView())
        self.add_view(TicketCloseView())
        global_synced = await self.tree.sync()
        log.info("%d comandos globais sincronizados", len(global_synced))
        if GUILD_ID and GUILD_ID.isdigit():
            guild = discord.Object(id=int(GUILD_ID))
            self.tree.clear_commands(guild=guild)
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            log.info("%d comandos sincronizados no servidor de testes %s", len(synced), GUILD_ID)

    async def on_ready(self) -> None:
        activity = discord.Game(name=os.getenv("BOT_STATUS", "Use /ajuda"))
        await self.change_presence(status=discord.Status.online, activity=activity)
        log.info("Online como %s (ID %s)", self.user, self.user.id if self.user else "?")

    async def on_member_join(self, member: discord.Member) -> None:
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


def is_moderator() -> app_commands.Check:
    return app_commands.checks.has_permissions(manage_messages=True)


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


@bot.tree.command(name="ajuda", description="Mostra os comandos disponíveis")
async def ajuda(interaction: discord.Interaction) -> None:
    embed = discord.Embed(title="Comandos do bot", color=discord.Color.blurple())
    embed.add_field(name="Informação e comunidade", value="`/ping`, `/servidor`, `/usuario`, `/avatar`, `/regras`, `/enquete`, `/testboasvindas`, `/enviarregras`, `/painelticket`", inline=False)
    embed.add_field(name="Diversão", value="`/bola8`, `/dado`, `/moeda`, `/escolher`, `/ship`, `/piada`", inline=False)
    embed.add_field(name="Administração", value="`/anuncio`, `/configurarcomandos`", inline=False)
    embed.add_field(name="Moderação", value="`/limpar`, `/avisar`, `/avisos`, `/expulsar`, `/banir`, `/desbanir`, `/silenciar`, `/dessilenciar`, `/trancar`, `/destrancar`, `/slowmode`, `/sorteio`", inline=False)
    embed.set_footer(text="Comandos de moderação exigem a permissão apropriada.")
    await interaction.response.send_message(embed=embed, ephemeral=True)


def comandos_membros_embed(guild: discord.Guild) -> discord.Embed:
    embed = discord.Embed(
        title="📚 Comandos dos membros",
        description="Use os comandos abaixo diretamente no Discord. Não é necessário executar `/ajuda`.",
        color=discord.Color.blurple(),
    )
    embed.add_field(
        name="Informações",
        value=(
            "`/ping` — verifica a latência do bot\n"
            "`/servidor` — mostra informações do servidor\n"
            "`/usuario` — mostra o perfil de um membro\n"
            "`/avatar` — mostra o avatar de um membro\n"
            "`/regras` — exibe as regras do servidor\n"
            "`/enquete` — cria uma enquete"
        ),
        inline=False,
    )
    embed.add_field(
        name="Diversão",
        value=(
            "`/bola8` — responde uma pergunta\n"
            "`/dado` — rola um dado\n"
            "`/moeda` — joga cara ou coroa\n"
            "`/escolher` — escolhe uma opção aleatória\n"
            "`/ship` — calcula compatibilidade\n"
            "`/piada` — conta uma piada"
        ),
        inline=False,
    )
    embed.set_footer(text=f"Comandos disponíveis em {guild.name}")
    return embed


@bot.tree.command(name="configurarcomandos", description="Cria ou atualiza o canal com os comandos dos membros")
@app_commands.describe(canal="Canal de texto onde a lista será publicada (opcional)")
@app_commands.checks.has_permissions(manage_guild=True)
async def configurarcomandos(interaction: discord.Interaction, canal: Optional[discord.TextChannel] = None) -> None:
    if not interaction.guild:
        await interaction.response.send_message("Este comando só funciona dentro de um servidor.", ephemeral=True)
        return

    guild = interaction.guild
    destino = canal or discord.utils.get(guild.text_channels, name="📚・comandos")
    criado = False
    if destino is None:
        destino = await guild.create_text_channel("📚・comandos", reason=f"Canal de comandos solicitado por {interaction.user}")
        criado = True
        await destino.set_permissions(guild.default_role, send_messages=False, view_channel=True)

    mensagens_antigas = [mensagem async for mensagem in destino.history(limit=50) if mensagem.author.id == bot.user.id]
    for mensagem_antiga in mensagens_antigas:
        try:
            await mensagem_antiga.delete()
        except discord.NotFound:
            pass

    await destino.send(embed=comandos_membros_embed(guild), allowed_mentions=discord.AllowedMentions.none())
    acao = "criado e publicado" if criado else "atualizado"
    await interaction.response.send_message(f"Canal de comandos {acao}: {destino.mention}.", ephemeral=True)


@bot.tree.command(name="regras", description="Exibe as regras do servidor")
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
async def ping(interaction: discord.Interaction) -> None:
    await interaction.response.send_message(f"Pong! Latência: **{round(bot.latency * 1000)} ms**", ephemeral=True)


@bot.tree.command(name="servidor", description="Exibe informações do servidor")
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
@app_commands.describe(membro="Usuário que você quer consultar")
async def avatar(interaction: discord.Interaction, membro: Optional[discord.Member] = None) -> None:
    membro = membro or interaction.user
    embed = discord.Embed(title=f"Avatar de {membro.display_name}", color=discord.Color.blurple())
    embed.set_image(url=membro.display_avatar.url)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="bola8", description="Responde sua pergunta como uma bola mágica")
@app_commands.describe(pergunta="Faça uma pergunta de sim ou não")
async def bola8(interaction: discord.Interaction, pergunta: app_commands.Range[str, 1, 300]) -> None:
    respostas = [
        "Com certeza!",
        "Sim, sem dúvidas.",
        "As chances são boas.",
        "Talvez... tente novamente depois.",
        "Não conte com isso.",
        "A resposta é não.",
        "Não consigo prever isso agora.",
        "Pergunte novamente mais tarde.",
    ]
    embed = discord.Embed(title="🎱 Bola mágica", color=discord.Color.purple())
    embed.add_field(name="Pergunta", value=pergunta, inline=False)
    embed.add_field(name="Resposta", value=f"**{random.choice(respostas)}**", inline=False)
    embed.set_footer(text=f"Perguntado por {interaction.user.display_name}")
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="dado", description="Rola um dado com a quantidade de lados escolhida")
@app_commands.describe(lados="Quantidade de lados do dado, entre 2 e 100")
async def dado(interaction: discord.Interaction, lados: app_commands.Range[int, 2, 100] = 6) -> None:
    resultado = random.randint(1, lados)
    await interaction.response.send_message(f"🎲 {interaction.user.mention} rolou um d{lados} e tirou **{resultado}**!")


@bot.tree.command(name="moeda", description="Joga uma moeda para decidir entre cara e coroa")
async def moeda(interaction: discord.Interaction) -> None:
    resultado = random.choice(("Cara", "Coroa"))
    await interaction.response.send_message(f"🪙 A moeda caiu em **{resultado}**!")


@bot.tree.command(name="escolher", description="Escolhe aleatoriamente uma opção da sua lista")
@app_commands.describe(opcoes="Opções separadas por vírgula, por exemplo: pizza, hambúrguer, sushi")
async def escolher(interaction: discord.Interaction, opcoes: app_commands.Range[str, 3, 1000]) -> None:
    lista = [opcao.strip() for opcao in opcoes.split(",") if opcao.strip()]
    if len(lista) < 2:
        await interaction.response.send_message("Informe pelo menos duas opções separadas por vírgula.", ephemeral=True)
        return
    escolhida = random.choice(lista)
    await interaction.response.send_message(f"🤔 Entre as opções informadas, eu escolho: **{escolhida}**")


@bot.tree.command(name="ship", description="Calcula uma compatibilidade divertida entre duas pessoas")
@app_commands.describe(pessoa1="Primeira pessoa", pessoa2="Segunda pessoa")
async def ship(interaction: discord.Interaction, pessoa1: discord.Member, pessoa2: discord.Member) -> None:
    # O resultado é estável para o mesmo par dentro do servidor, evitando mudar ao repetir o comando.
    seed = f"{interaction.guild_id}:{min(pessoa1.id, pessoa2.id)}:{max(pessoa1.id, pessoa2.id)}"
    porcentagem = random.Random(seed).randint(0, 100)
    if porcentagem >= 80:
        mensagem = "Combinação perfeita! 💖"
    elif porcentagem >= 50:
        mensagem = "Tem potencial! ✨"
    elif porcentagem >= 25:
        mensagem = "Talvez com um pouco de esforço... 🙂"
    else:
        mensagem = "Melhor ficarem só na amizade! 😅"
    await interaction.response.send_message(
        f"💘 Compatibilidade entre {pessoa1.mention} e {pessoa2.mention}: **{porcentagem}%**\n{mensagem}"
    )


@bot.tree.command(name="piada", description="Conta uma piada aleatória")
async def piada(interaction: discord.Interaction) -> None:
    piadas = [
        "Por que o computador foi ao médico? Porque estava com um vírus.",
        "O que o zero disse para o oito? Belo cinto!",
        "Qual é o café mais perigoso? O ex-presso.",
        "Por que o livro de matemática ficou triste? Porque tinha muitos problemas.",
        "O que o tomate foi fazer no banco? Tirar extrato.",
        "Qual é o animal que não vale nada? O javali.",
    ]
    await interaction.response.send_message(f"😂 {random.choice(piadas)}")


@bot.tree.command(name="sorteio", description="Escolhe aleatoriamente um membro do servidor")
@is_moderator()
async def sorteio(interaction: discord.Interaction) -> None:
    if not interaction.guild:
        await interaction.response.send_message("Este comando só funciona dentro de um servidor.", ephemeral=True)
        return

    participantes = [membro for membro in interaction.guild.members if not membro.bot]
    if not participantes:
        await interaction.response.send_message("Não encontrei membros elegíveis para o sorteio.", ephemeral=True)
        return

    vencedor = random.choice(participantes)
    sorteio_id = await bot.db.add_giveaway(interaction.guild.id, vencedor.id, interaction.user.id)
    embed = discord.Embed(title="Sorteio realizado", color=discord.Color.gold())
    embed.description = f"O membro escolhido foi: **{vencedor.mention}**"
    embed.add_field(name="Participantes", value=str(len(participantes)))
    embed.set_footer(text=f"Sorteio #{sorteio_id} • Realizado por {interaction.user.display_name}")
    await interaction.response.send_message(embed=embed)
    await send_mod_log(
        interaction.guild,
        "Sorteio realizado",
        f"Moderador: {interaction.user.mention}\nVencedor: {vencedor.mention}\nParticipantes: {len(participantes)}\nRegistro: #{sorteio_id}",
        discord.Color.gold(),
    )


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
