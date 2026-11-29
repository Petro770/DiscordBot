"""Discord integration for indexing and looking up channel attachments."""

import asyncio
from collections import Counter
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryFile
from time import monotonic

import aiohttp
import discord
from discord import app_commands

import config
from bot.ollama import OllamaHosts, interpret_attachment_image, supports_attachment_interpretation
from bot.ollama_trace import monitor_attachments, trace
from core.attachment_index import AttachmentIndex, Fingerprint, Match, RepostStats, fingerprint
from core.logging import log
from user.settings import DEFAULTS, WARNING_MODE_LABELS, get_user_entry, set_setting
from user.tracker import register_message

HISTORY_BATCH_SIZE = 1000
HISTORY_BATCH_SECONDS = 120
HISTORY_POLL_SECONDS = 60
HISTORY_CHANNEL_TYPES = (discord.TextChannel, discord.Thread, discord.VoiceChannel, discord.StageChannel)


WARNING_TYPES = {
    "repost_warning": "Repostaus",
    "image_duplicate_warning": "Kuvakopio",
}


class WarningPreferenceButton(discord.ui.Button):
    def __init__(self, user_id: int, key: str, mode: str, row: int):
        label = {"channel": "Kanava", "dm": "DM", "off": "Pois"}[mode]
        super().__init__(label=f"{WARNING_TYPES[key]} · {label}", row=row)
        self.user_id = user_id
        self.key = key
        self.mode = mode

    async def callback(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "Vain varoituksen saanut käyttäjä voi valita asetuksen.", ephemeral=True
            )
            return

        settings = get_user_entry(self.user_id).get("settings", {})
        if self.key in settings:
            await interaction.response.send_message(
                "Olet jo valinnut asetuksen. Muutosohje löytyy komennolla `OHJE ASETUKSET`.",
                ephemeral=True,
            )
            return

        set_setting(self.user_id, self.key, self.mode)
        if get_user_entry(self.user_id).get("settings", {}).get(self.key) != self.mode:
            await interaction.response.send_message(
                "Asetuksen tallennus epäonnistui. Kokeile uudelleen.", ephemeral=True
            )
            return

        await interaction.response.send_message(
            f"✅ {WARNING_TYPES[self.key]} · **{WARNING_MODE_LABELS[self.mode]}**",
            ephemeral=True,
        )


class WarningPreferences(discord.ui.View):
    def __init__(self, user_id: int, keys: list[str]):
        super().__init__(timeout=600)
        self.message: discord.Message | None = None
        for row, key in enumerate(keys):
            for mode in WARNING_MODE_LABELS:
                self.add_item(WarningPreferenceButton(user_id, key, mode, row))

    async def on_timeout(self) -> None:
        if self.message is not None:
            try:
                await self.message.edit(view=None)
            except discord.HTTPException:
                log.debug("Varoituksen %s asetusvalintaa ei voitu poistaa", self.message.id)


class ChannelAttachments:
    def __init__(self, bot: discord.Client, channels: frozenset[int]):
        self.bot = bot
        self.channels = channels
        root = Path(__file__).resolve().parent.parent
        self.index = AttachmentIndex(root / "Channels" / "attachments.sqlite3")
        self._downloads = asyncio.Semaphore(1)
        self._history_wakeup = asyncio.Event()
        self._scanning_channel: int | None = None
        self._initialized = False
        self._synced = False
        self.tree = app_commands.CommandTree(bot)
        self.tree.command(name="repostaajat", description="Näytä tämän kanavan eniten liitteitä uudelleen lähettäneet.")(self.reposters)
        self.tree.command(name="indeksoi", description="Pyydä kanavan liitehistorian tarkistusta.")(self.scan)
        self.tree.command(name="duplikaatit", description="Etsi tiedoston kopioita tältä kanavalta.")(self.search)

    async def setup(self) -> None:
        if self._initialized:
            return
        log.info("Liiteindeksi: alustetaan SQLite, kanavat=%s, kuvavaroituksen raja=%g %%",
                 sorted(self.channels), config.REPOST_WARNING_THRESHOLD)
        await asyncio.to_thread(self.index.initialize)
        self._initialized = True
        log.info("Liiteindeksi: SQLite valmis")

    async def sync_commands(self) -> None:
        if self._synced:
            return
        await self.tree.sync()
        self._synced = True
        log.info("Liiteindeksi: Discord-komennot synkronoitu")

    async def _fingerprint(self, attachment: discord.Attachment) -> Fingerprint:
        started = monotonic()
        log.info("Liite %s: lataus alkaa, ilmoitettu koko=%s B", attachment.id, attachment.size)
        digest = sha256()
        with TemporaryFile() as file:
            timeout = aiohttp.ClientTimeout(total=90)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(attachment.url) as response:
                    response.raise_for_status()
                    async for chunk in response.content.iter_chunked(128 * 1024):
                        digest.update(chunk)
                        file.write(chunk)
            if file.tell() != attachment.size:
                log.info("Liite %s: Discord ilmoitti %s B, lataus palautti %s B",
                         attachment.id, attachment.size, file.tell())
            log.info("Liite %s: ladattu %s B (%.2f s), lasketaan tunnisteet",
                     attachment.id, file.tell(), monotonic() - started)
            file.seek(0)
            # Keep the temporary file open until the worker has finished
            # decoding, even if Discord cancels the caller.
            task = asyncio.create_task(asyncio.to_thread(fingerprint, file, digest.digest()))
            try:
                image = await asyncio.shield(task)
            except asyncio.CancelledError:
                await task
                raise
            log.info("Liite %s: SHA-256 valmis, pHash ja värikartta=%s (%.2f s yhteensä)",
                     attachment.id, "valmiit" if image.phash is not None else "ei laskettu",
                     monotonic() - started)
            return image

    async def index_message(
        self, message: discord.Message, *, warn_duplicates: bool = False, retry_transient: bool = False
    ) -> tuple[int, int]:
        added = unavailable = 0
        if message.attachments:
            log.info("Liiteindeksi: kanava=%s viesti=%s, liitteitä=%s, automaattinen haku=%s",
                     message.channel.id, message.id, len(message.attachments), warn_duplicates)
            await asyncio.to_thread(
                self.index.save_message_author, message.channel.id, message.id,
                message.author.id, message.author.bot,
            )
        exact: dict[bytes, RepostStats] = {}
        matches: dict[int, Match] = {}
        for attachment in message.attachments:
            log.debug("Liite %s: odottaa käsittelyvuoroa, viesti=%s", attachment.id, message.id)
            async with self._downloads:
                channel_id = message.channel.id
                log.info("Liite %s: tarkistetaan tietokannasta, viesti=%s", attachment.id, message.id)
                if await asyncio.to_thread(self.index.contains, channel_id, attachment.id):
                    log.info("Liite %s: löytyi indeksistä, ohitetaan", attachment.id)
                    continue
                try:
                    image = await self._fingerprint(attachment)
                except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as exc:
                    status = getattr(exc, "status", None)
                    log.warning(
                        "Liiteindeksi: liite=%s viesti=%s lataus epäonnistui (%s, HTTP %s)",
                        attachment.id, message.id, type(exc).__name__, status,
                    )
                    if retry_transient and status not in (404, 410):
                        raise  # Historiakohtaa ei siirretä tämän viestin ohi.
                    unavailable += 1
                    continue
                log.info("Liite %s: tallennetaan tietokantaan", attachment.id)
                saved = await asyncio.to_thread(
                    self.index.save, channel_id, message.id, attachment.id, attachment.filename, image
                )
                added += saved
                log.info("Liite %s: %s", attachment.id, "tallennettu" if saved else "oli jo indeksissä")
                if saved and warn_duplicates:
                    log.info("Liite %s: etsitään aiempaa osumaa kanavalta %s", attachment.id, channel_id)
                    stats = await asyncio.to_thread(
                        self.index.exact_repost_stats, channel_id, message.id, message.author.id, image.sha256
                    )
                    if stats is not None:
                        exact[image.sha256] = stats
                        log.info("Liite %s: täsmäosuma, ensimmäinen viesti=%s, omia lähetyksiä=%s, "
                                 "kanavalla=%s, tuntemattomia lähettäjiä=%s",
                                 attachment.id, stats.first_message_id, stats.author_count,
                                 stats.channel_count, stats.unknown_authors)
                        continue
                    previous = await asyncio.to_thread(
                        self.index.find, channel_id, image, before_message_id=message.id, limit=1,
                        visual_threshold=config.REPOST_WARNING_THRESHOLD,
                    )
                    if previous:
                        match = previous[0]
                        log.info("Liite %s: aiempi viesti=%s, täsmäosuma=%s, pisteet=%.2f%%, "
                                 "pHash-etäisyys=%s, väriero=%.2f",
                                 attachment.id, match.message_id, match.exact, match.similarity,
                                 match.bit_distance, match.color_distance)
                        matches[match.message_id] = match
                    else:
                        log.info("Liite %s: ei aiempia osumia", attachment.id)
        if exact or matches:
            settings = get_user_entry(message.author.id).get("settings", {})
            warning_keys = []
            if exact:
                warning_keys.append("repost_warning")
            if matches:
                warning_keys.append("image_duplicate_warning")
            modes = {key: settings.get(key, DEFAULTS[key]) for key in warning_keys}
            repost_mode = modes.get("repost_warning")
            image_mode = modes.get("image_duplicate_warning")
            for mode in ("channel", "dm"):
                if mode == repost_mode or mode == image_mode:
                    await self._warn_duplicates(
                        message,
                        exact if mode == repost_mode else {},
                        list(matches.values()) if mode == image_mode else [],
                        private=mode == "dm",
                        unset_keys=[key for key in warning_keys if key not in settings] if mode == "channel" else [],
                    )
        if message.attachments:
            log.info("Liiteindeksi: viesti=%s valmis, lisätty=%s, puuttui=%s, osumaviestejä=%s",
                     message.id, added, unavailable, len(exact) + len(matches))
        return added, unavailable

    async def _warn_duplicates(
        self, message: discord.Message, exact: dict[bytes, RepostStats], similar: list[Match],
        *, private: bool, unset_keys: list[str],
    ) -> None:
        base_url = f"https://discord.com/channels/{message.guild.id}/{message.channel.id}"
        heading = "⚠️ **Repostausosuma**"
        global_rank = None
        content_ranks = {}
        if exact:
            try:
                global_rank, content_ranks = await asyncio.to_thread(
                    self.index.repost_ranks, message.author.id, list(exact)
                )
                log.info("Liiteindeksi: repostisijoitukset laskettu, viesti=%s, "
                         "globaali=%s, sisältösijoituksia=%d",
                         message.id, global_rank, len(content_ranks))
            except Exception:
                log.exception("Liiteindeksi: repostisijoitusten haku epäonnistui, viesti=%s", message.id)
        if global_rank is not None:
            heading += f" · Globaali sija **#{global_rank}**"

        lines = []
        for digest, stats in exact.items():
            rank = content_ranks.get(digest)
            own_count = f"ainakin {stats.author_count}" if stats.unknown_authors else str(stats.author_count)
            lines.append(
                f"• **100 % SHA-256** · Omat **{own_count}** / kanava **{stats.channel_count}** · "
                f"[Ensimmäinen osuma]({base_url}/{stats.first_message_id})"
                + (f" · Sisältösija **#{rank}**" if rank is not None else "")
            )
        for match in similar:
            score = f"{match.similarity:.1f}".replace(".", ",")
            color_difference = f"{match.color_distance:.1f}".replace(".", ",")
            lines.append(
                f"• **Mahdollinen kuvakopio · {score} %** · "
                f"pHash-ero {match.bit_distance}/64 · Väriero {color_difference}/255 · "
                f"[Aiempi osuma]({base_url}/{match.message_id})"
            )
        destination = "yksityisviestinä" if private else "kanavalle"
        target = message.author if private else message.channel
        send_options = {}
        if private:
            heading += f" · [Viestisi]({message.jump_url})"
        else:
            send_options["reference"] = message.to_reference(fail_if_not_exists=False)

        log.info("Liiteindeksi: lähetetään varoitus %s, viesti=%s", destination, message.id)
        try:
            for offset in range(0, len(lines), 5):
                content = "\n".join([heading, *lines[offset:offset + 5]])
                view = None
                if offset == 0 and unset_keys:
                    settings = get_user_entry(message.author.id).get("settings", {})
                    keys = [key for key in unset_keys if key not in settings]
                    if keys:
                        content += "\n\nValitse, miten haluat saada seuraavat varoitukset."
                        view = WarningPreferences(message.author.id, keys)
                warning = await target.send(
                    content,
                    view=view,
                    allowed_mentions=discord.AllowedMentions.none(),
                    suppress_embeds=True,
                    **send_options,
                )
                if view is not None:
                    view.message = warning
                if private:
                    register_message(warning)
        except discord.HTTPException:
            log.exception("Viestin %s duplikaattivaroituksen lähetys %s epäonnistui", message.id, destination)
        else:
            log.info("Liiteindeksi: duplikaattivaroitus lähetetty %s, viesti=%s", destination, message.id)

    async def _check(self, interaction: discord.Interaction, *, scan: bool = False) -> bool:
        if interaction.guild_id is None or interaction.channel_id not in self.channels:
            error = "Liiteindeksi on käytössä vain määritetyillä palvelinkanavilla."
        elif scan and not interaction.permissions.manage_messages:
            error = "Historian indeksointi vaatii Viestien hallinta -oikeuden."
        elif not interaction.permissions.read_message_history:
            error = "Komento vaatii viestihistorian lukuoikeuden."
        else:
            return True
        log.info("Liiteindeksi: komento hylätty kanavalla %s. %s", interaction.channel_id, error)
        await interaction.response.send_message(error, ephemeral=True)
        return False

    @app_commands.guild_only()
    async def scan(self, interaction: discord.Interaction) -> None:
        if not await self._check(interaction, scan=True):
            return
        channel = interaction.channel
        if not isinstance(channel, HISTORY_CHANNEL_TYPES):
            await interaction.response.send_message("Tällä kanavalla ei ole luettavaa viestihistoriaa.", ephemeral=True)
            return
        if not interaction.app_permissions.read_message_history or not interaction.app_permissions.view_channel:
            await interaction.response.send_message("Botti tarvitsee oikeuden nähdä kanavan ja lukea sen historian.",
                                                    ephemeral=True)
            return
        if self._scanning_channel == channel.id:
            content = "Kanavan liitehistorian indeksointi on käynnissä."
        else:
            self._history_wakeup.set()
            content = "Kanavan liitehistoria tarkistetaan seuraavalla taustakierroksella."
        await interaction.response.send_message(content, ephemeral=True)

    async def run_history_index(self) -> None:
        retry_after: dict[int, float] = {}
        while True:
            await self.bot.wait_until_ready()
            self._history_wakeup.clear()
            has_more = False
            for channel_id in sorted(self.channels):
                if monotonic() < retry_after.get(channel_id, 0):
                    continue
                self._scanning_channel = channel_id
                try:
                    channel = self.bot.get_channel(channel_id)
                    if channel is None:
                        channel = await self.bot.fetch_channel(channel_id)
                    if not isinstance(channel, HISTORY_CHANNEL_TYPES):
                        raise ValueError("Kanavalla ei ole luettavaa viestihistoriaa.")
                    permissions = channel.permissions_for(channel.guild.me)
                    if not permissions.view_channel or not permissions.read_message_history:
                        raise PermissionError("Botilta puuttuu kanavan tai viestihistorian lukuoikeus.")
                    has_more |= await self._index_history_batch(channel)
                    retry_after.pop(channel_id, None)
                except Exception:
                    log.exception("Kanavan %s liitehistorian indeksointia yritetään uudelleen", channel_id)
                    retry_after[channel_id] = monotonic() + HISTORY_POLL_SECONDS
                finally:
                    self._scanning_channel = None

            if has_more:
                await asyncio.sleep(0)
                continue
            try:
                await asyncio.wait_for(self._history_wakeup.wait(), timeout=HISTORY_POLL_SECONDS)
            except asyncio.TimeoutError:
                pass

    async def run_image_interpretation(self, hosts: OllamaHosts) -> None:
        after_row = 0
        while True:
            await self.bot.wait_until_ready()
            delay = 1
            request_id = None
            try:
                candidate = await asyncio.to_thread(self.index.next_image_to_interpret, self.channels, after_row)
                if candidate is None:
                    after_row = 0
                    delay = HISTORY_POLL_SECONDS
                else:
                    after_row, channel_id, message_id, attachment_id, digest = candidate
                    request_id = attachment_id
                    trace("image_index_input", request_id, channel_id=channel_id,
                          source_message_id=message_id, private=False)
                    channel = self.bot.get_channel(channel_id)
                    if channel is None:
                        channel = await self.bot.fetch_channel(channel_id)
                    if isinstance(channel, HISTORY_CHANNEL_TYPES):
                        message = await channel.fetch_message(message_id)
                        attachment = next((a for a in message.attachments if a.id == attachment_id), None)
                        if attachment is not None and supports_attachment_interpretation(attachment):
                            monitor_attachments(request_id, (attachment,))
                            result = await interpret_attachment_image(attachment, hosts)
                            if result is None:
                                trace("failed", request_id, reason="Kuvausta ei saatu")
                                delay = HISTORY_POLL_SECONDS
                            else:
                                description, model = result
                                await asyncio.to_thread(self.index.save_image_interpretation, digest, description, model)
                                trace("image_index_saved", request_id, model=model)
                                log.info("Kuvatulkinta tallennettu | liite=%s | malli=%s", attachment_id, model)
                        else:
                            trace("image_index_skipped", request_id, reason="Liite puuttuu tai muotoa ei tueta")
                    else:
                        trace("image_index_skipped", request_id, reason="Kanavaa ei voi lukea")
            except asyncio.CancelledError:
                if request_id is not None:
                    trace("cancelled", request_id)
                raise
            except discord.NotFound:
                if request_id is not None:
                    trace("image_index_skipped", request_id, reason="Lähde poistettu")
                log.debug("Kuvatulkinnan lähdeviesti tai liite ei ole saatavilla")
            except (discord.HTTPException, aiohttp.ClientError, asyncio.TimeoutError) as exc:
                if request_id is not None:
                    trace("failed", request_id, error=type(exc).__name__, status=getattr(exc, "status", None))
                log.warning("Kuvatulkinnan lähteen haku tai mallipyyntö epäonnistui", exc_info=True)
                delay = HISTORY_POLL_SECONDS
            except Exception as exc:
                if request_id is not None:
                    trace("failed", request_id, error=type(exc).__name__)
                log.exception("Kuvatulkinnan taustatyö epäonnistui")
                delay = HISTORY_POLL_SECONDS
            await asyncio.sleep(delay)

    async def _index_history_batch(self, channel: discord.abc.Messageable) -> bool:
        position = await asyncio.to_thread(self.index.history_position, channel.id)
        after = discord.Object(id=position) if position is not None else None
        messages = added = unavailable = 0
        deadline = monotonic() + HISTORY_BATCH_SECONDS
        has_more = False
        # Give live messages time to enter the index with duplicate warnings enabled.
        before = discord.utils.utcnow() - timedelta(seconds=HISTORY_POLL_SECONDS)
        if position is not None and position >= discord.utils.time_snowflake(before, high=False):
            return False
        async for message in channel.history(
            limit=HISTORY_BATCH_SIZE + 1, after=after, before=before, oldest_first=True
        ):
            if messages == HISTORY_BATCH_SIZE or (messages and monotonic() >= deadline):
                has_more = True
                break
            new, missing = await self.index_message(message, retry_transient=True)
            await asyncio.to_thread(self.index.advance_history, channel.id, message.id)
            messages += 1
            added += new
            unavailable += missing
        if messages:
            log.info("Liitehistoria: kanava=%s, tarkistettu=%s, lisätty=%s, puuttui=%s, historiaa jäljellä=%s",
                     channel.id, messages, added, unavailable, has_more)
        return has_more

    @app_commands.guild_only()
    @app_commands.describe(tiedosto="Tiedosto, jonka kopioita etsitään")
    async def search(self, interaction: discord.Interaction, tiedosto: discord.Attachment) -> None:
        if not await self._check(interaction):
            return
        log.info("/duplikaatit: käynnistyy, kanava=%s liite=%s", interaction.channel_id, tiedosto.id)
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            async with self._downloads:
                image = await self._fingerprint(tiedosto)
            log.info("/duplikaatit: haetaan indeksistä, kanava=%s liite=%s", interaction.channel_id, tiedosto.id)
            matches = await asyncio.to_thread(self.index.find, interaction.channel_id, image)
        except Exception:
            log.exception("Kanavan %s duplikaattihaku epäonnistui", interaction.channel_id)
            await interaction.followup.send("Haku epäonnistui. Yritä uudelleen.", ephemeral=True)
            return

        log.info("/duplikaatit: kanava=%s liite=%s, täsmäosumia=%s, mahdollisia=%s",
                 interaction.channel_id, tiedosto.id, sum(match.exact for match in matches),
                 sum(not match.exact for match in matches))
        lines = []
        for match in matches:
            status = "Sama tiedosto" if match.exact else f"Mahdollinen kuvakopio ({match.similarity:.1f} %)"
            url = f"https://discord.com/channels/{interaction.guild_id}/{interaction.channel_id}/{match.message_id}"
            lines.append(f"• [{status}]({url})")
        await interaction.followup.send(
            "\n".join(lines) or "Kanavan indeksistä ei löytynyt osumia.",
            ephemeral=True, suppress_embeds=True,
        )

    @app_commands.guild_only()
    async def reposters(self, interaction: discord.Interaction) -> None:
        if not await self._check(interaction):
            return
        channel = interaction.channel
        if not isinstance(channel, discord.abc.Messageable):
            await interaction.response.send_message(
                "Tältä kanavalta ei voi hakea viestejä.", ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        started = monotonic()
        log.info("/repostaajat: ryhmitellään SQLite-tulokset, kanava=%s", channel.id)
        missing = resolved = 0
        partial = False
        try:
            known, unknown = await asyncio.to_thread(self.index.repost_summary, channel.id)
            counts = Counter(known)
            log.info(
                "/repostaajat: SQLite valmis (%.2f s), kanava=%s, "
                "ryhmiteltyjä viestejä=%d, Discordista haettavia lähettäjiä=%d",
                monotonic() - started, channel.id, sum(counts.values()), len(unknown),
            )

            async def fetch_author(message_id: int):
                try:
                    message = await channel.fetch_message(message_id)
                except discord.NotFound:
                    return None
                await asyncio.to_thread(
                    self.index.save_message_author, channel.id, message_id,
                    message.author.id, message.author.bot,
                )
                return message.author

            deadline = monotonic() + 600
            batch_size = 5
            for offset in range(0, len(unknown), batch_size):
                remaining = deadline - monotonic()
                if remaining <= 0:
                    partial = True
                    break
                batch = unknown[offset:offset + batch_size]
                log.info("/repostaajat: kanava=%s, haetaan Discordista lähettäjiä %d–%d/%d",
                         channel.id, offset + 1, offset + len(batch), len(unknown))
                results = await asyncio.gather(
                    *(asyncio.wait_for(fetch_author(message_id), timeout=remaining) for message_id in batch),
                    return_exceptions=True,
                )
                for author in results:
                    if isinstance(author, asyncio.TimeoutError):
                        partial = True
                    elif isinstance(author, BaseException):
                        raise author
                    elif author is None:
                        missing += 1
                    else:
                        resolved += 1
                        if not author.bot:
                            counts[author.id] += 1
                if partial:
                    break
        except Exception:
            log.exception("/repostaajat: haku epäonnistui, kanava=%s", channel.id)
            await interaction.edit_original_response(content="Repostaajalistan haku epäonnistui.")
            return

        log.info("/repostaajat: valmis (%.2f s), kanava=%s, käyttäjiä=%s, "
                 "selvitettyjä tekijöitä=%s, puuttuvia viestejä=%s, osittainen=%s",
                 monotonic() - started, channel.id, len(counts), resolved, missing, partial)
        top = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:5]
        lines = ["**Kanavan repostaajat · Top 5**"]
        if top:
            try:
                examples = await asyncio.to_thread(
                    self.index.repost_examples, channel.id, [author_id for author_id, _ in top]
                )
                log.info("/repostaajat: ensimmäisiä osumia=%d, kanava=%s",
                         sum(len(pairs) for pairs in examples.values()), channel.id)
            except Exception:
                log.exception("/repostaajat: esimerkkien haku epäonnistui, kanava=%s", channel.id)
                examples = {}
                lines.append("Ensimmäisten osumien haku epäonnistui.")

            base_url = f"https://discord.com/channels/{interaction.guild_id}/{channel.id}"
            for rank, (author_id, count) in enumerate(top, start=1):
                lines.append(f"\n**{rank}.**, **{count} kpl**, <@{author_id}>")
                lines.extend(
                    f"  • **{repost_count} kpl** · [Ensimmäinen osuma]({base_url}/{original_id})"
                    for original_id, repost_count in examples.get(author_id, ())
                )
        else:
            lines.append("Indeksistä ei löytynyt listattavia uudelleenlähetyksiä.")
        if missing:
            lines.append(f"Tekijää ei saatu selville {missing} poistetusta viestistä.")
        if partial:
            lines.append("Lista on osittainen. Aja /repostaajat uudelleen jatkaaksesi tekijöiden hakua.")
        await interaction.edit_original_response(
            content="\n".join(lines), allowed_mentions=discord.AllowedMentions.none()
        )
