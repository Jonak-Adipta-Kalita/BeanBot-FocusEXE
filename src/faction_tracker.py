from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands, tasks

import credentials

if TYPE_CHECKING:
    from main import DiscordBot

FLUSH_INTERVAL = 60


def fmt_duration(seconds: int) -> str:
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    return f"{h}h {m}m {s}s"


def is_counted(channel: discord.abc.GuildChannel | None) -> bool:
    if channel is None:
        return False
    if channel.id in credentials.IGNORED_VC_IDS:
        return False
    return channel != channel.guild.afk_channel


class FactionTracker(commands.Cog):
    def __init__(self, bot: DiscordBot):
        self.bot = bot
        self.guild_id = credentials.SERVER_ID
        self.sessions: dict[int, float] = {}
        self._seed_task: asyncio.Task | None = None

    async def cog_load(self):
        self._seed_task = asyncio.create_task(self.seed_sessions())
        self.flush_loop.start()

    async def cog_unload(self):
        self.flush_loop.cancel()
        if self._seed_task:
            self._seed_task.cancel()
        self.flush()

    async def seed_sessions(self):
        await self.bot.wait_until_ready()
        guild = self.bot.get_guild(self.guild_id)
        if guild is None:
            print(f"Guild {self.guild_id} not found!")
            return

        now = time.monotonic()
        for channel in guild.voice_channels + guild.stage_channels:
            if not is_counted(channel):
                continue
            for member in channel.members:
                if not member.bot:
                    self.sessions.setdefault(member.id, now)

        print(f"Faction tracker seeded {
              len(self.sessions)} active VC members.")

    def flush(self) -> None:
        now = time.monotonic()
        deltas: dict[int, int] = {}
        for user_id, start in self.sessions.items():
            delta = int(now - start)
            if delta > 0:
                deltas[user_id] = delta
                self.sessions[user_id] = start + delta
        self.bot.db.add_vc_times(deltas)

    @tasks.loop(seconds=FLUSH_INTERVAL)
    async def flush_loop(self):
        self.flush()

    @flush_loop.before_loop
    async def before_flush_loop(self):
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ):
        if member.bot or member.guild.id != self.guild_id:
            return

        was = is_counted(before.channel)
        now = is_counted(after.channel)

        if not was and now:
            self.sessions[member.id] = time.monotonic()
        elif was and not now:
            start = self.sessions.pop(member.id, None)
            if start is not None:
                elapsed = int(time.monotonic() - start)
                self.bot.db.add_vc_times({member.id: elapsed})

    @app_commands.command(name="factions", description="VC time leaderboard by faction")
    async def factions(self, interaction: discord.Interaction):
        self.flush()
        totals = self.bot.db.get_faction_totals()

        embed = discord.Embed(
            title="Faction VC Leaderboard", color=discord.Color.blurple()
        )
        if not totals:
            embed.description = "No data yet."
        else:
            lines = []
            for i, (role_id, seconds, members) in enumerate(totals, start=1):
                role = interaction.guild.get_role(role_id)
                name = role.name if role else f"Unknown ({role_id})"
                lines.append(f"**{i}. {name}**: {fmt_duration(seconds)
                                        } ({members} members)")
            embed.description = "\n".join(lines)

        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="vctime", description="Show VC time for a member")
    @app_commands.describe(member="Member to check (defaults to you)")
    async def vctime(
        self, interaction: discord.Interaction, member: discord.Member | None = None
    ):
        member = member or interaction.user
        self.flush()

        seconds = self.bot.db.get_vc_time(member.id)
        role_id = self.bot.db.get_user_faction(member.id)
        role = interaction.guild.get_role(role_id) if role_id else None
        faction = role.name if role else "None"

        await interaction.response.send_message(
            f"{member.mention}: **{fmt_duration(seconds)
                                   }** in VC (Faction: {faction})",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @app_commands.command(name="vctop", description="Top members by VC time")
    async def vctop(self, interaction: discord.Interaction):
        self.flush()
        rows = self.bot.db.get_top_users(10)
        lines = [
            f"**{i}.** <@{uid}>: {fmt_duration(sec)}"
            for i, (uid, sec) in enumerate(rows, start=1)
        ]
        await interaction.response.send_message(
            "\n".join(lines) or "No data yet.",
            allowed_mentions=discord.AllowedMentions.none(),
        )


async def setup(bot: DiscordBot):
    await bot.add_cog(FactionTracker(bot))
