import discord
import traceback
import sys
from discord.ext import commands


class errors(commands.Cog):

    def __init__(self, bot:commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_command_error(self, ctx, error):

        if hasattr(ctx.command, 'on_error'):
            return

        cog = ctx.cog
        if cog:
            if cog._get_overridden_method(cog.cog_command_error) is not None:
                return

        ignored = (commands.CommandNotFound, )

        error = getattr(error, 'original', error)

        if isinstance(error, ignored):
            return

        if isinstance(error, commands.DisabledCommand):
            return

        elif isinstance(error, commands.NoPrivateMessage):
            try:
                return
            except discord.HTTPException:
                pass

        channel:discord.TextChannel = self.bot.get_channel(id=865497334347333642)            
        await channel.send(title=f'Ignoring exception in command :{ctx.command}',embed=discord.Embed(description=f'{type(error)} \n {error} \n {error.__traceback__} \n {sys.stderr}',color=discord.Color.random()))

async def setup(bot):
    await bot.add_cog(errors(bot))

