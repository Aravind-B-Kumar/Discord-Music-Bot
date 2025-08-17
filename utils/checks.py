import discord
from discord import Interaction,app_commands
from .util import postman 
from config import lava,emoji,color
from .log import logger
from .player import Player
from config import emoji
from db import Database
import aiohttp
from datetime import datetime,timedelta

def check_home():
    async def predicate(interaction: Interaction) -> bool:
        player:Player = interaction.guild.voice_client
        if not player:
            return True
        if player.chat is None:
            return True
        if player.chat == interaction.channel:
            return True
        await postman(interaction)(embed=discord.Embed(description=f'{emoji.red_check} | You must be in {player.chat.mention} to use this command',color=discord.Color.red())) 
        return False
    return app_commands.check(predicate)


def try_connect():
    async def predicate(interaction: Interaction) -> bool:
        sender = postman(interaction)
        if interaction.user.voice is None:
            await sender(embed=discord.Embed(description=f"{emoji.red_check} | Please join a voice channel",color=discord.Color.red()),ephemeral=True)
            return False

        if interaction.guild.voice_client and interaction.guild.voice_client.channel == interaction.user.voice.channel:
            return True

        if interaction.guild.voice_client and interaction.guild.voice_client.channel != interaction.user.voice.channel:
            if all([x.bot for x in interaction.guild.voice_client.channel.members]):
                try:
                    player:Player = await interaction.guild.change_voice_state(channel=interaction.user.voice.channel, self_deaf=True)
                    #player.chat = interaction.channel
                    return True
                except discord.ClientException as e:
                    await sender(embed=discord.Embed(description=f"{emoji.red_check} | Failed to connect to channel!",color=discord.Color.red()),ephemeral=True)
                    return False
            else:  
                await sender(embed=discord.Embed(description=f'{emoji.red_check} | You must be in the same voice channel as {interaction.client.user.mention}!',color=discord.Color.red()),ephemeral=True)
                return False

        if interaction.user.voice:
            try:
                player:Player = await interaction.user.voice.channel.connect(cls=Player, self_deaf=True)
                # set attribute values
                player.chat = interaction.channel
                player.dj = interaction.user

            except discord.ClientException as e:
                await sender(embed=discord.Embed(description=f"{emoji.red_check} | Failed to connect to channel!",color=discord.Color.red()),ephemeral=True)
                logger.error(e)
                return False
        return True
    return app_commands.check(predicate)


def check_basics(isCheck:bool=False):
    async def predicate(interaction: Interaction) -> bool:
        sender = postman(interaction)
        if interaction.user.voice is None:
            if not isCheck:
                await sender(embed=discord.Embed(description=f"{emoji.red_check} | Please join a voice channel",color=discord.Color.red()),ephemeral=True)   
            return False
        
        if not interaction.guild.voice_client:
            if not isCheck:
               await sender(embed=discord.Embed(description=f'{emoji.red_check} | Not connected to any voice channel',color=discord.Color.red()),ephemeral=True)
            return False

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            if not isCheck:
               await sender(embed=discord.Embed(description=f'{emoji.red_check} | You are connected to a different voice channel!',color=discord.Color.red()),ephemeral=True)
            return False

        # if not await is_privilaged(interaction):
        #     rid = await interaction.client.db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
        #     await sender(embed=discord.Embed(description=f'{emoji.red_check} | You need to have Admin permissions or <@&{rid}> to perform this action.',color=discord.Color.red()),ephemeral=True)
        #     return False
        
        return True

    return app_commands.check(predicate)

def check_privilages(isCheck:bool=False):
    async def predicate(interaction:Interaction)->bool:
        sender = postman(interaction)
        if interaction.user.guild_permissions.administrator:
            return True 
        
        db:Database = interaction.client.db
        player:Player = interaction.guild.voice_client

        if player.dj == interaction.user:
            return True

        check = (await db.fetchall("SELECT roleid,mode FROM djdb WHERE gid=?",interaction.guild_id))[0]  #(1013481738216943737, 0)
        if not check:
            return True
        if len(player.channel.members)<=2 or [x.bot for x in player.channel.members].count(False)==1: # if other than 1 user, all others are bots 
            return True
        
        djrole,mode = check
        if mode==0:
            return True
        if djrole not in [r.id for r in interaction.guild.roles]: # if djrole is not found in list of guild roles
            return True
        if not djrole in [r.id for r in interaction.user.roles]:  # if djrole is not in list of roles of current user
            if not isCheck:
               await sender(embed=discord.Embed(description=f'{emoji.red_check} | DJ mode is `Enabled`. You need to have Admin permissions or <@&{djrole}> to perform this action.',color=discord.Color.red()),ephemeral=True)
            return False
        return True
    
    return app_commands.check(predicate)

def is_voted():
    async def predicate(interaction:Interaction):

        if interaction.user.id in interaction.client.owner_ids:
            return True
        
        db:Database = interaction.client.db

        topgg= discord.ui.Button(label='topgg', url='https://top.gg/bot/938634468653170738/vote',emoji = '<:topgg:963802430452158504>')
        view = discord.ui.View(timeout=None)
        view.add_item(topgg)
        embed = discord.Embed(title='Support Us by Voting',description=f'{emoji.red_check} | Please upvote our bot to use this command',color=color.red)

        timestamp = await db.fetchone("SELECT timestamp FROM votes WHERE uid=?",interaction.user.id)
        if timestamp:
            last_vote_time = datetime.fromisoformat(timestamp)
            if datetime.now() - last_vote_time < timedelta(hours=12):
                return True
            else:
                await db.execute("DELETE FROM votes WHERE uid=?",interaction.user.id)
                #await interaction.response.send_message(embed=embed,view=view)
                #return False

        async with aiohttp.ClientSession() as session:
            async with session.get(f"https://top.gg/api/bots/938634468653170738/check",params={'userId':interaction.user.id},headers={'Authorization': lava.TOPGG}) as res:
                try:
                    data = await res.json()

                    if not data['voted']:  # {'voted': 1}
                        await interaction.response.send_message(embed=embed,view=view)
                        return False
                    
                    await db.execute('INSERT INTO votes VALUES(?,?)',interaction.user.id,datetime.now())
                    return True

                except:
                    return True

    return app_commands.check(predicate)

