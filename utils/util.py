from .buttons import Paginator
import discord
from wavelink import Playable
from config import emoji
from lrcup import LRCLib
from db import Database


class paginator(Paginator):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

def clean_code(content):
    if content.startswith("```") and content.endswith("```"):
        return "\n".join(content.split("\n")[1:])[:-3]
    else:
        return content

def get_duration(duration: int)->str:
    if duration > 0:
        minutes, seconds = divmod(duration, 60)
        hours, minutes = divmod(minutes, 60)
        days, hours = divmod(hours, 24)
        duration = []
        if days > 0:
            duration.append('{}d'.format(days))
        if hours > 0:
            duration.append('{}h'.format(hours))
        if minutes > 0:
            duration.append('{}m'.format(minutes))
        if seconds > 0:
            duration.append('{}s'.format(seconds))
        value= ' '.join(duration)
        return value
    return '0s'

def postman(interaction:discord.Interaction):
    return interaction.followup.send if interaction.response.is_done() else interaction.response.send_message

def progress(start,end):
    red_line = emoji.redline
    redcircle = emoji.redcircle
    grey_line = emoji.gryline
    percent = round((start/end)*10)
    bar = '〡'
    for i in range(11):
        if i < percent:
            bar += str(red_line)
        elif i == percent:
            bar +=  str(redcircle)
        else:
            bar += str(grey_line)
    return bar+'〡'

def create_embed(play_type:str,track:Playable):  
    embed=discord.Embed(
            title=play_type,
            description =track.title, # f'[{track.title}]({track.uri})',
            color=discord.Color.random()
        ).add_field(name=f'Author',value=f'{track.author}')
    if track.is_stream:
        embed.add_field(name='Duration',value=f'Live')
    else:
        embed.add_field(name='Duration',value=f'{get_duration(int(track.length/1000))}')
    try:
        embed.set_thumbnail(url=track.artwork)
    except:
        pass
    return embed


def get_lyrics(api:LRCLib, name:str,artist:str|None):
    return api.search(
    track = name,
    artist = artist
    )

async def createDB(db:Database):
    # 247
    await db.execute("CREATE TABLE IF NOT EXISTS tfs (gid BIGINT PRIMARY KEY,vcid BIGINT)")

    #DJ
    await db.execute("CREATE TABLE IF NOT EXISTS djdb (gid BIGINT PRIMARY KEY,roleid BIGINT,mode INT NOT NULL DEFAULT 0)")

    #LOFI
    await db.execute("CREATE TABLE IF NOT EXISTS lofi (gid BIGINT PRIMARY KEY,vcid BIGINT,mode INT NOT NULL DEFAULT 0)")

    #ANNOUNCE
    await db.execute("CREATE TABLE IF NOT EXISTS announce (gid BIGINT PRIMARY KEY)")

    #BUTTONS
    await db.execute("CREATE TABLE IF NOT EXISTS buttons (gid BIGINT PRIMARY KEY)")

    # VOTING
    await db.execute("CREATE TABLE IF NOT EXISTS votes (uid BIGINT PRIMARY KEY,timestamp DATETIME)")