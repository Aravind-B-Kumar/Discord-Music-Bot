import discord
from discord.ext import commands
import datetime

class events(commands.Cog):
    def __init__(self,bot:commands.Bot) -> None:
        self.bot = bot

    @commands.Cog.listener()
    async def on_guild_join(self,guild):
        mem_m = {}
        mem_b = {}
        if len(guild.members) < 10:
            try:
                await guild.system_channel.send(embed = discord.Embed(description="Sorry, Leaving the server because of the member count being less than 10",color = discord.Color.from_rgb(48,49,54), timestamp=datetime.datetime.utcnow()))
            except:
                pass
            import time
            time.sleep(.5)
            await guild.leave()
            return
        mem_m[guild.id] = []
        mem_b[guild.id] = []
        for i in guild.members:
            if i.bot:
                mem_b[guild.id].append(i)
            if not i.bot:
                mem_m[guild.id].append(i)
        if len(mem_m[guild.id])>15:
            return 
        elif len(mem_b[guild.id]) > len(mem_m[guild.id]):
            try:                        
                await guild.system_channel.send(embed = discord.Embed(description="Sorry, Leaving the server because requirements not being met",color = discord.Color.from_rgb(48,49,54), timestamp=datetime.datetime.utcnow()))
            except:
                pass
            import time
            time.sleep(.5)
            await guild.leave()
            return
        chanel= self.bot.get_channel(961552117359849492)
        id = guild.id
        owner=guild.owner
        members = guild.member_count
        name= guild.name
        icon = guild.icon.url
        default_role=guild.default_role
        
        channels = len(guild.voice_channels) + len(guild.text_channels)
        list = []
        list1 = []        
        for i in guild.members:
            if i.bot:
                list.append(i)
            if not i.bot:
                list1.append(i)
        jh = discord.Embed(description=f'__**NAME**__\n`{name}`\n`{id}`',color=discord.Color.from_rgb(000,000,205),timestamp=datetime.datetime.utcnow())
        jh.add_field(name='__OWNER__',value=f'`{owner}`\n`{guild.owner_id}`')
        jh.add_field(name='__MEMBERS__',value=f'`{members}`')
 
        jh.add_field(name="Division", value=f"Members: {len(list1)}\nBots: {len(list)}")        
        jh.add_field(name='__CHANNELS__',value=f'`{channels}`')
        jh.add_field(name='__DEFAULT ROLE__',value=f'`{default_role}`')
        
        jh.set_thumbnail(url=icon)
        jh.set_author(name='NEW GUILD JOIN',icon_url=self.bot.user.avatar.url)
        jh.set_footer(text=f"{len(self.bot.guilds)} guilds currently")
        await chanel.send(embed=jh)        


    @commands.Cog.listener()
    async def on_guild_remove(self,guild):
        chanel= self.bot.get_channel(961552077950181396)
        id = guild.id
        owner=guild.owner
        members = guild.member_count
        name= guild.name

        try:icon = guild.icon.url
        except:pass

        default_role=guild.default_role
        
        channels = len(guild.voice_channels) + len(guild.text_channels)
        jh = discord.Embed(description=f'__**NAME**__\n`{name}`\n`{id}`',color=discord.Color.from_rgb(000,000,205),timestamp=datetime.datetime.utcnow())
        jh.add_field(name='__OWNER__',value=f'`{owner}`\n`{guild.owner_id}`')
        jh.add_field(name='__MEMBERS__',value=f'`{members}`')
        jh.add_field(name='__CHANNELS__',value=f'`{channels}`')
        jh.add_field(name='__DEFAULT ROLE__',value=f'`{default_role}`')
        
        try:jh.set_thumbnail(url=icon)
        except:pass
        
        jh.set_author(name='GUILD REMOVE',icon_url=self.bot.user.avatar.url)
        jh.set_footer(text=f"{len(self.bot.guilds)} guilds currently")
        await chanel.send(embed=jh)

async def setup(bot):
    await bot.add_cog(events(bot))
