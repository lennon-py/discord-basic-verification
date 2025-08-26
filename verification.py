import discord
from discord.ext import commands
import json
import os

VERIFY_FILE = r #path where to store the embed
BRAND_GREEN = 0x7CFC00  # brand green color | can be changed


def load_verify_data():
    if os.path.exists(VERIFY_FILE):
        with open(VERIFY_FILE, "r") as f:
            return json.load(f)
    return {}


def save_verify_data(data):
    with open(VERIFY_FILE, "w") as f:
        json.dump(data, f, indent=4)


class Verify(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.verify_data = load_verify_data()

    @commands.group(invoke_without_command=True)
    async def verify(self, ctx):
        await ctx.send("available subcommands: setup, setrole, setchannel, setemoji")

    @verify.command()
    @commands.has_permissions(administrator=True)
    async def setup(self, ctx):
        guild = ctx.guild

        # create verified role
        verified_role = await guild.create_role(name="verified", colour=discord.Colour(BRAND_GREEN))

        # create category
        category = await guild.create_category("verification")

        # create verification channel
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=True, send_messages=False),
            verified_role: discord.PermissionOverwrite(view_channel=False)
        }
        channel = await category.create_text_channel("verify-here", overwrites=overwrites)

        emoji = "✅"

        # save verification data
        self.verify_data[str(guild.id)] = {
            "role": verified_role.id,
            "channel": channel.id,
            "emoji": emoji,
            "message": None
        }
        save_verify_data(self.verify_data)

        # lock verified role from all channels by default
        for ch in guild.channels:
            try:
                await ch.set_permissions(verified_role, view_channel=False)
            except Exception:
                pass

        # send verification embed
        embed = discord.Embed(
            title="verify",
            description=f"react with {emoji} to verify yourself and gain access to the server",
            color=BRAND_GREEN
        )
        message = await channel.send(embed=embed)
        await message.add_reaction(emoji)
        self.verify_data[str(guild.id)]["message"] = message.id
        save_verify_data(self.verify_data)

        await ctx.send(f"verification setup complete! role: {verified_role.name}, channel: {channel.name}")

        # DM owner to remind them to set channel permissions
        try:
            await guild.owner.send(
                f"✅ verification has been set up in **{guild.name}**!\n\n"
                f"please go through your channels and **grant the `verified` role access** "
                f"to the ones you want verified users to see."
            )
        except Exception:
            await ctx.send("could not DM the server owner, but verification is set up.")

    @verify.command()
    @commands.has_permissions(administrator=True)
    async def setrole(self, ctx, role: discord.Role):
        guild_id = str(ctx.guild.id)
        self.verify_data.setdefault(guild_id, {})["role"] = role.id
        save_verify_data(self.verify_data)
        await ctx.send(f"verification role set to: {role.name}")

    @verify.command()
    @commands.has_permissions(administrator=True)
    async def setchannel(self, ctx, channel: discord.TextChannel):
        guild_id = str(ctx.guild.id)
        data = self.verify_data.setdefault(guild_id, {})

        # delete old message if exists
        old_channel_id = data.get("channel")
        old_message_id = data.get("message")
        if old_channel_id and old_message_id:
            old_channel = self.bot.get_channel(old_channel_id)
            try:
                msg = await old_channel.fetch_message(old_message_id)
                await msg.delete()
            except Exception:
                pass

        data["channel"] = channel.id
        data["message"] = None

        # set overwrites for verification channel
        role = ctx.guild.get_role(data.get("role"))
        overwrites = {
            ctx.guild.default_role: discord.PermissionOverwrite(view_channel=True, send_messages=False),
            role: discord.PermissionOverwrite(view_channel=False)
        }
        await channel.edit(overwrites=overwrites)

        # send new embed
        emoji = data.get("emoji", "✅")
        embed = discord.Embed(
            title="verify",
            description=f"react with {emoji} to verify yourself and gain access to the server",
            color=BRAND_GREEN
        )
        message = await channel.send(embed=embed)
        await message.add_reaction(emoji)
        data["message"] = message.id

        save_verify_data(self.verify_data)
        await ctx.send(f"verification channel set to: {channel.name}")

    @verify.command()
    @commands.has_permissions(administrator=True)
    async def setemoji(self, ctx, emoji: str):
        guild_id = str(ctx.guild.id)
        data = self.verify_data.setdefault(guild_id, {})
        data["emoji"] = emoji

        # update embed
        channel = self.bot.get_channel(data["channel"])
        if channel and data.get("message"):
            try:
                msg = await channel.fetch_message(data["message"])
                embed = discord.Embed(
                    title="verify",
                    description=f"react with {emoji} to verify yourself and gain access to the server",
                    color=BRAND_GREEN
                )
                await msg.edit(embed=embed)
                await msg.clear_reactions()
                await msg.add_reaction(emoji)
            except Exception:
                pass

        save_verify_data(self.verify_data)
        await ctx.send(f"verification emoji set to: {emoji}")

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload):
        if payload.user_id == self.bot.user.id:
            return

        guild_id = str(payload.guild_id)
        data = self.verify_data.get(guild_id)
        if not data:
            return

        if payload.channel_id != data.get("channel"):
            return

        if str(payload.emoji) != data.get("emoji"):
            return

        guild = self.bot.get_guild(payload.guild_id)
        member = guild.get_member(payload.user_id)
        role = guild.get_role(data["role"])
        channel = self.bot.get_channel(payload.channel_id)

        if member and role:
            await member.add_roles(role)
            # remove their reaction
            try:
                message = await channel.fetch_message(payload.message_id)
                await message.remove_reaction(payload.emoji, member)
            except Exception:
                pass

            # hide verify channel from verified users
            try:
                await channel.set_permissions(member, view_channel=False)
            except Exception:
                pass


async def setup(bot):
    await bot.add_cog(Verify(bot))
