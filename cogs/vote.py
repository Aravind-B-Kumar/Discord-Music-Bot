from discord.ext import tasks,commands
import topgg
from config import lava

class Vote(commands.Cog):
    def __init__(self, bot:commands.Bot):
        self.bot = bot
        self.topggpy = topgg.DBLClient(bot, lava.TOPGG)
        self.topgg_webhook = topgg.WebhookManager(bot).dbl_webhook("/dblwebhook", "12345")

        self.update_stats.start()
        self.topgg_webhook.run(5000)

    

    # @tasks.loop(hours=1)
    # async def update_stats(self):
    #     try:
    #         await self.topggpy.post_guild_count()
    #         print(f'Posted server count ({self.topggpy.guild_count})')
    #     except Exception as e:
    #         print('Failed to post server count\n{}: {}'.format(type(e).__name__, e))

    @commands.Cog.listener()
    async def on_dbl_vote(self,data):
        """An event that is called whenever someone votes for the bot on Top.gg."""
        print(data)
        if data["type"] == "test":
            return self.bot.dispatch('dbl_test', data)

        print(f"Received a vote:\n{data}")



async def setup(bot):
    await bot.add_cog(Vote(bot))