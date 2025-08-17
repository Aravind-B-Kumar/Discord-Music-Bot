import asyncio
import aiohttp
import contextlib
import discord
import io
import random
import sys
import textwrap
import wavelink
import yt_dlp

from bs4 import BeautifulSoup
from utils.buttons import Player, LoopMode, Now_playing_buttons, disconnect_all , queue_view
from db.database import Database
from discord import Interaction, app_commands
from discord.ext import commands
from discord.ui import Button, View
from discord.utils import MISSING
from duration import to_seconds
from enum import Enum
from loguru import logger
from lyricsgenius import Genius
from sclib.asyncio import Playlist, SoundcloudAPI, Track, fetch_soundcloud_client_id
from song_type import song_type
from traceback import format_exception
from utils.util import clean_code, paginator
from wavelink.ext import spotify

logger.remove()
logger.add(sys.stdout,format="<yellow>[{time:YYYY-MM-DD HH:mm:ss}]</yellow> | <blue>{function}</blue> <cyan>{line}</cyan> --> <level>{message}</level>")

class SlashUseChey(commands.CommandError):pass

options = {
    'format': 'bestaudio/best',
    'quiet': True,
    'extract_flat': True
}
#===============================================================================================
def next_autoplay_vid(vc:Player,vid:str)->str:
    def getId(track:wavelink.Track):
        try:
            return track.identifier
        except:
            ...

    historyId = [getId(track) for track in vc.queue.history]

    url = f'https://www.youtube.com/watch?v={vid}&list=RD{vid}'
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            result = ydl.extract_info(url, download=False)
            data = result.get("entries")
            ids = [data[i].get("id") for i in range(1,len(data)) if data[i].get("id") not in historyId]
            vid = data[random.randint(1,7)].get("id")
            return vid
    except:return

async def get_next_autoplay_track(vc:Player,vid:str):
    new_vid = next_autoplay_vid(vc,vid)
    if new_vid is None:
        new_vid = next_autoplay_vid(vc,vid)
        if new_vid is None:return
    try:
        search = await wavelink.YouTubeTrack.search(query=new_vid, return_first=True)
        return search
    except Exception as e:print(e)

#===============================================================================================
async def get_lyrics(url:str)->str:
    async with aiohttp.ClientSession() as session:
        try:            
            async with session.get(url,headers=headers) as response:
                if response.status == 200:
                    ly=''
                    html = await response.read()
                    soup = BeautifulSoup(html,'html.parser')
                    table = soup.find('div',attrs = {'jsname':'WbKHeb'}) 
                    if table is None:
                        raise Exception(f'No lyrics -> {url}')
                    for i in table:
                        for j in i:
                            for k in j :
                                ly+=k.text+'\n'
                        ly+='\n'                                     
                    return ly
                else:
                    print(response.status)
                    return None
        except Exception as e:
            #logger.error('{error}',error=str(e)) 
            return None
#===============================================================================================
  
def duration(duration: int):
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

def progress(start,end,emoji_guild):
    red_line = discord.utils.get(emoji_guild.emojis,name='redline')
    redcircle = discord.utils.get(emoji_guild.emojis,name='redcircle')
    grey_line = discord.utils.get(emoji_guild.emojis,name='greyline')
    percent = round((start/end)*13)
    bar = '〡'
    for i in range(14):
        if i < percent:
            bar += str(red_line)
        elif i == percent:
            bar +=  str(redcircle)
        else:
            bar += str(grey_line)
    return bar+'〡'
#===============================================================================================
def postman(interaction:discord.Interaction):
    return interaction.followup.send if interaction.response.is_done() else interaction.response.send_message
#===============================================================================================
headers ={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/99.0.4844.84 Safari/537.36 OPR/85.0.4341.65'}
#
def yt_url(vid:str)->str:
    return f'https://www.youtube.com/watch?v={vid}'

#
class Property(Enum):
    nsfw:str = 'isFamilyFriendly'
    genre:str = 'genre' 

    def __str__(self) -> str:
        return self.value

#
async def get_property(url:str,property:str)->str:
    async with aiohttp.ClientSession() as session:
        async with session.get(url,headers=headers) as response:
            if response.status == 200:
                r = await response.text()
                soup = BeautifulSoup(r, "html.parser")
                try:
                    prop =[meta.attrs.get("content") for meta in soup.find_all("meta", {"itemprop": property}) ][0]
                except IndexError:
                    return None
                return str(prop)

#===============================================================================================
def title_cleaner(name:str)->str:
    name = name.split('(')[0].split('|')[0].split('[')[0].split('/')[0].lower()
    changes = ['official',':','-','lyrical','video song','lyrics','full','video','song']
    for ch in changes:
        name = name.replace(ch,'')
    return name.title()    
    
async def view_count(url:str):
    headers ={
        'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/99.0.4844.84 Safari/537.36 OPR/85.0.4341.65'
    }    
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(url,headers=headers) as response:
                if response.status == 200:
                    html = await response.text()
                    soup = BeautifulSoup(html,'html.parser')
                    views=soup.find("meta", itemprop="interactionCount")['content']
                    return views
                else:
                    print(response.status)
                    return None
        except aiohttp.ClientConnectorError as e:
            logger.error('Connection Error {error}',error=str(e))   
            return None

#===============================================================================================  
class Dropdown(discord.ui.Select):
    def __init__(self,bot,vc,ctx,name,link,uploader,dur,track_dict):
        options = []
        for i in range(len(name)):
            options.append(discord.SelectOption( label=f'{i+1}. {name[i][:80]}' , value=link[i] ,description=f'by {uploader[i]} ║  {dur[i]}' ))

        super().__init__(placeholder='Select your song', min_values=1, max_values=3, options=options)
        self.vc=vc
        self.ctx=ctx
        self.bot=bot
        self.track_dict = track_dict


    async def callback(self, interaction: discord.Interaction):
        if self.vc.is_paused():
            await self.vc.resume()  
        await interaction.message.delete()
        await Music(self.bot).play_music_slash(self.vc,self.ctx,self.track_dict[self.values[0]])   
        self.values.pop(0)
        for song in self.values:
            await self.vc.queue.put_wait(self.track_dict[song])

        await interaction.response.defer()
#===============================================================================================

class Music(commands.Cog):

    def __init__(self, bot: commands.Bot):
        self.bot:commands.Bot = bot
        self.page=1
        self.ready = False
        self.soundcloud_id = None
        guild = bot.get_guild(865459468665487381)
        self.green_tick= discord.utils.get(guild.emojis,name='green_tick')
        self.red_check = discord.utils.get(guild.emojis,name='red_check')  
        self.cd_mapping = commands.CooldownMapping.from_cooldown(1, 5, commands.BucketType.member) # on message coldown 
        self.bot_db:Database = bot.db
        self.next_autoplay_track: wavelink.YouTubeTrack =None

        bot.loop.create_task(self.connect_nodes('cartooncartoon'))

    @commands.Cog.listener()  # listener for ping
    async def on_message(self, message):
        if f'<@!{self.bot.user.id}>' in message.content and len(message.content.split(
                )) == 1 or f'<@{self.bot.user.id}>' in message.content and len(
                    message.content.split()) == 1:        
            bucket = self.cd_mapping.get_bucket(message)
            retry_after = bucket.update_rate_limit()
            if retry_after:
                return                    
            return await message.channel.send(f'**Hi {message.author.mention}**',embed=discord.Embed(description=f'➼ I am {self.bot.user.mention} <:peek:945670103037517834> , an easy to use Music bot which your server needs! \n\n➼ I work on ***Slash Commands*** 😄\n\n➼ **`Support:`**  https://discord.gg/FDhd5CXTmJ',color=discord.Color.dark_theme()).set_thumbnail(url=self.bot.user.avatar.url))
            

    async def connect_nodes(self,_key=None):
        """Connect to our Lavalink nodes."""
        await self.bot.wait_until_ready()

        #await asyncio.create_subprocess_shell(r"java -XX:+UseContainerSupport -Xmx500m -Xss256k -XX:CICompilerCount=2 -Dfile.encoding=UTF-8 -jar Lavalink.jar",shell=True)
        #await asyncio.sleep(30)    


        await wavelink.NodePool.create_node(bot=self.bot,
                                            host='127.0.0.1',
                                            port=2333,
                                            password='youshallnotpass', 
                                            resume_key=_key,
                                            spotify_client=spotify.SpotifyClient(client_id='spotify client id', client_secret='spotify secret'))



    @commands.Cog.listener()
    async def on_wavelink_node_ready(self, node: wavelink.Node):
        logger.success('Node {node} is ready',node=node.identifier)        

        if self.ready:
            await self.reconnect_voice()
            return 

        # SOUND CLOUD ID
        self.soundcloud_id = await fetch_soundcloud_client_id()

        #DATABASE
        await self.bot_db.execute("CREATE TABLE IF NOT EXISTS tfs (gid BIGINT PRIMARY KEY,vcid BIGINT)")

        #DJ
        await self.bot_db.execute("CREATE TABLE IF NOT EXISTS djdb (gid BIGINT PRIMARY KEY,roleid BIGINT,mode INT NOT NULL DEFAULT 0)")

        #LOFI
        await self.bot_db.execute("CREATE TABLE IF NOT EXISTS lofi (gid BIGINT PRIMARY KEY,vcid BIGINT,mode INT NOT NULL DEFAULT 0)")

        #ANNOUNCE
        await self.bot_db.execute("CREATE TABLE IF NOT EXISTS announce (gid BIGINT PRIMARY KEY)")

        #BUTTONS
        await self.bot_db.execute("CREATE TABLE IF NOT EXISTS buttons (gid BIGINT PRIMARY KEY)")

        # CONNECTION 247 CHANNELS
        await self.start_up_connections()

        # CHANGING READY TO TRUE
        self.ready = True
        logger.success("Everything seems fine")

                
#===============================================================================================
    async def reconnect_voice(self):
        for voice in self.bot.voice_clients:                
            try:
                await voice.channel.connect(cls=Player,reconnect=True)
            except:
                pass
        

    async def tfs_connections(self) -> None:
        channels = await self.bot_db.fetchall("SELECT vcid FROM tfs")
        if channels !=[]:
            for i in channels:
                if i[0] is not None:
                    try:
                        vc = self.bot.get_channel(i[0])
                        await vc.connect(cls=Player)
                        await vc.guild.change_voice_state(channel=vc,self_deaf=True)    
                    except:pass        

    async def lofi_connections(self) -> None:
        channels = await self.bot_db.fetchall("SELECT vcid FROM lofi")
        if channels !=[]:
            for i in channels:
                if i[0] is not None:
                    try:
                        vc = self.bot.get_channel(i[0])
                        vc_con = await vc.connect(cls=Player)
                        await vc_con.guild.change_voice_state(channel=vc,self_deaf=True)    
                    except:pass  
#
    async def start_up_connections(self):
        tfs_con = asyncio.create_task(self.tfs_connections())
        lofi_con = asyncio.create_task(self.lofi_connections())

        await tfs_con
        #await lofi_con

        #await asyncio.gather(
        #    dj_con,
        #    #lofi_con
        #)

#===============================================================================================
    @commands.Cog.listener()
    async def on_wavelink_track_start(self,player:Player,track:wavelink.Track):
        if player.autoplay and player.queue.is_empty:
            self.next_autoplay_track = await get_next_autoplay_track(player,track.identifier)

    @commands.Cog.listener()
    async def on_wavelink_track_stuck(self,player: Player, track: wavelink.Track, threshold):
        await player.stop() 

    @commands.Cog.listener()
    async def on_wavelink_track_exception(self,player: Player, track: wavelink.Track, error):
        await player.stop() 
        player.autoplay = False
        player.loop = LoopMode.off
        await player.interaction_channel.send(embed=discord.Embed(description=f"{self.red_check} | An unexpected error occured while playing this track!",color=discord.Color.red()))

    @commands.Cog.listener()
    async def on_wavelink_websocket_closed(self,player: Player, reason, code):
        if reason=='Abnormal closure' and code==1006:
           return
        try:
           #self.bot.loop.create_task(self.connect_nodes(player.node.resume_key))
           await asyncio.sleep(1)
           await self.reconnect_voice()
        except Exception as e:
           logger.error(e)

        #channel= self.bot.get_channel(948576855454273537) 
        #await channel.send(f'<@758681854424514561> **node chatth** ',embed=discord.Embed(description=f'{reason} \n {code} \n {player.node.resume_key}'))        
#===============================================================================================  
    @commands.Cog.listener()
    async def on_wavelink_track_end(self,player:Player,track,reason=None):
        
        try:
            await player.delmsg.delete()
        except Exception as e:
            pass
        
        await player.stop()  

        if player.loop.value==1:  
            if reason=='STOPPED':
                _track = await player.queue.get_wait()
            else:
                _track = track
            await self.play_music_slash(player,_track)

        elif player.loop.value==2:    
            await player.queue.put_wait(track)
            track = await player.queue.get_wait()
            await self.play_music_slash(player,track)

        elif not player.queue.is_empty:              
            track = await player.queue.get_wait()
            await self.play_music_slash(player,track)

        elif player.autoplay and player.queue.is_empty:
            song = self.next_autoplay_track 
            if song is None:return
            await self.play_music_slash(player,song)

        elif player.queue.is_empty:   
            guilds = await self.bot_db.fetchall("select gid from tfs")
            gid = tuple([i[0] for i in guilds])

            if player.guild.id in gid:
                return 

            dbl = Button(label='dbl',url='https://discordbotlist.com/bots/lava/upvote',emoji='<:dbl:961667394416295946>')
            topgg= Button(label='topgg', url='https://top.gg/bot/938634468653170738/vote',emoji = '<:topgg:963802430452158504>')
            view= View(timeout=None)            
            view.add_item(topgg)
            view.add_item(dbl)            

            if len(player.channel.members)==1 or all([x.bot for x in player.channel.members]):
                if player.is_playing():
                    return 
                embed=discord.Embed(title='Inactive voice channel',description=f'Left the voice channel {player.channel.mention} due to inactivity.')
                embed.add_field(name='\u200b',value='*Toggle **24/7 mode** in your server to make bot stay in the voice channel 24/7*',inline=True)      
                await disconnect_all(player)
                return await player.interaction_channel.send(embed=embed,view=view)

#===============================================================================================

    async def is_privilaged(self,interaction:discord.Interaction,vc:wavelink.Player):
        if interaction.user.guild_permissions.administrator:
            return True
        check = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
        if check is None:
            return True

        if len(vc.channel.members)<=2 or [x.bot for x in vc.channel.members].count(False)==1:
            return True

        if check not in [r.id for r in interaction.guild.roles]:
            return True

        if not check in [r.id for r in interaction.user.roles]:
            return False

        return True

# ================================== DEEZER ++++++++++++++++++++++++++++++++++++++++++++++++++++
    async def deezer(self,vc:Player,interaction:Interaction,search):
        async with aiohttp.ClientSession() as session:
            async with session.get(search) as response:
                try:
                    if "track" in response._real_url.path:                    
                        await self.searchDeezerTrack(vc,interaction,response)

                    elif "playlist" in response._real_url.path or "album" in response._real_url.path:
                        await self.searchDeezerPlaylist(vc,interaction,response)
                except:
                    sender = postman(interaction)   
                    return await sender(embed=discord.Embed(description='Couldn\'t find tracks',color=discord.Color.random()))


    async def searchDeezerPlaylist(self,vc:Player,interaction:Interaction,response):
        ID = response._real_url.name
        async with aiohttp.ClientSession() as session:
            async with session.get(f"https://api.deezer.com/playlist/{ID}") as response:
                response = await response.json()
                count =0
                for i in response["tracks"]["data"]:                    
                    search = wavelink.PartialTrack(query=f'{i["title_short"]} {i["artist"]["name"]}')
                    if vc.is_playing():   
                        vc.queue.put(search) 
                        count+=1                                         
                    else:
                        await self.play_music_slash(vc,search,interaction=interaction)
                    sender = postman(interaction)
                    await sender(embed=discord.Embed(description = f'Queued {count} Tracks',color=discord.Color.random()))             



    async def searchDeezerTrack(self,vc:Player,interaction:Interaction,response):
        ID = response._real_url.name
        async with aiohttp.ClientSession() as session:
            async with session.get(f"https://api.deezer.com/track/{ID}") as response:
                response = await response.json()                     
                search = await wavelink.YouTubeTrack.search(query=f'{response["title_short"]} {response["artist"]["name"]}', return_first=True)
                await self.play_music_slash(vc,search,interaction=interaction)

# ================================== DEEZER ++++++++++++++++++++++++++++++++++++++++++++++++++++
# ================================== SOUNDCLOUD ++++++++++++++++++++++++++++++++++++++++++++++++++++

    async def sound_cloud(self,vc:Player,interaction:discord.Interaction,result):
        """
        Hello Gays
        ----------
        ellam maryadakk fill chey myre
        """        
        if type(result) is Playlist:
            await self.sound_cloud_playlist(vc,interaction,result)        
        elif type(result) is Track:
            await self.sound_cloud_track(vc,interaction,result)
        else:
            await interaction.followup.send(embed=discord.Embed(description=f'{self.red_check} | Couldn\'t get results',color=discord.Color.red()))
#
    async def sound_cloud_playlist(self,vc:Player,interaction:Interaction,result:Playlist):    
        count =0        
        async for sctrack in result:
            if not vc.is_playing(): 
                try:           
                    track = (await wavelink.NodePool.get_node().get_tracks(cls=wavelink.SearchableTrack, query=sctrack.permalink_url))[0]
                    track.title=sctrack.title
                    track.author=sctrack.artist
                    track.uri = sctrack.permalink_url
                except:   
                    track = await wavelink.YouTubeTrack.search(query=f'{sctrack.title} {sctrack.artist}', return_first=True)  
                await self.play_music_slash(vc,track,interaction=interaction)

            else:
                track = wavelink.PartialTrack(query=f'{sctrack.title} {sctrack.artist}') 
                track.uri = sctrack.permalink_url
                vc.queue.put(track) 
                count+=1                                         

        await interaction.followup.send(embed=discord.Embed(description = f'Queued {count} Tracks',color=discord.Color.random()))                             
#
    async def sound_cloud_track(self,vc:Player,interaction:Interaction,result:Track):
        try:                
            track = (await wavelink.NodePool.get_node().get_tracks(cls=wavelink.SearchableTrack, query=result.permalink_url))[0]
            track.title=result.title
            track.author=result.artist
            track.uri = result.permalink_url
        except:            
            track = await wavelink.YouTubeTrack.search(query=f'{result.title} {result.artist}', return_first=True)
        await self.play_music_slash(vc,track,interaction=interaction)

# ================================== SOUNDCLOUD ++++++++++++++++++++++++++++++++++++++++++++++++++++
#===============================================================================================

    async def play_music_slash(self,vc:Player,search,*, interaction:Interaction=None):
        sender = postman(interaction) if interaction is not None else vc.interaction_channel.send        
        if not vc.is_playing():            
            announce_check = await self.bot_db.fetchone("SELECT EXISTS(SELECT gid FROM announce WHERE gid = ?)",vc.interaction_channel.guild.id)
            buttons_check = await self.bot_db.fetchone("SELECT EXISTS(SELECT gid FROM buttons WHERE gid = ?)",vc.interaction_channel.guild.id)
            ephemeral = True if announce_check else False # if announce_check is 1(true) - dont announce(disabled)
            view= Now_playing_buttons(self.bot,vc) if not ephemeral and buttons_check else MISSING
            
            song =await vc.play(search)
            if interaction:
                senderC = await sender(embed=self.create_embed('Now Playing',song),view=view,ephemeral=ephemeral)
            else:
                senderC = await sender(embed=self.create_embed('Now Playing',song),view=view) if not ephemeral else None
            msg= senderC #if not ephemeral else None
            vc.delmsg = await interaction.original_response() if interaction is not None and msg is None else msg
        else:
            await vc.queue.put_wait(search)
            embed=self.create_embed('Added to Queue',search)
            await sender(embed=embed)

#===============================================================================================
    def create_embed(self,play_type:str,track:wavelink.Track):     
        embed=discord.Embed(
                title=play_type,
                #description =f'[{track.title}]({track.uri})',
                description =track.title,
                color=discord.Color.random()
            ).add_field(name=f'Author',value=f'{track.author}')
            
        if track.is_stream():
            embed.add_field(name='Duration',value=f'Live')
        else:
            embed.add_field(name='Duration',value=f'{duration(int(track.duration))}')
        
        try:
            embed.set_thumbnail(url=track.thumb)
        except:
            pass
        return embed

#===============================================================================================
    @app_commands.command(name="join",description='Joins user voice channel')
    async def join_slash(self, interaction: discord.Interaction) -> None:  
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are not in any voice channel!l',color=discord.Color.red()))        
        if not interaction.guild.voice_client:
            vc: Player = await interaction.user.voice.channel.connect(cls=Player)
            await interaction.guild.change_voice_state(channel=vc.channel,self_deaf=True)    
            vc.set_values(interaction)
            await interaction.response.send_message(embed=discord.Embed(description=f'<a:tick:911542278781276190> | Joined {interaction.guild.voice_client.channel.mention}',color=discord.Color.random()))
        else:
            if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
                if all([x.bot for x in interaction.guild.voice_client.channel.members]):
                    await interaction.guild.voice_client.move_to(interaction.user.voice.channel)            
            else:
                await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Already in {interaction.guild.voice_client.channel.mention}',color=discord.Color.red()),ephemeral=True)
#===============================================================================================
    @app_commands.command(name="play",description='Play a querry')
    @app_commands.describe(search="Enter the querry or link or any link of video,audio files or attachments")
    async def play_slash(self, interaction: discord.Interaction,search:str) -> None:
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Please join a voice channel',color=discord.Color.red()),ephemeral=True)

        if not interaction.guild.voice_client:
            vc: Player = await interaction.user.voice.channel.connect(cls=Player)     
            await interaction.guild.change_voice_state(channel=vc.channel,self_deaf=True)    
        else:
            if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
                if all([x.bot for x in interaction.guild.voice_client.channel.members]):
                    await interaction.guild.voice_client.move_to(interaction.user.voice.channel)
                else:
                    return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

            vc: Player = interaction.guild.voice_client

        if vc.is_paused():
            await vc.resume()

        vc.set_values(interaction)

        if search is None:
            if interaction.message.attachments !=[]:
                try:
                    track = await wavelink.NodePool.get_node().get_tracks(cls=wavelink.LocalTrack, query=interaction.message.attachments[0].url)
                    return await self.play_music_slash(vc,track[0],interaction=interaction)
                except:
                    return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Couldn\'t find any tracks',color=discord.Color.red()))


        if search.startswith('https://cdn.discordapp.com/attachments/'):
            track = await wavelink.NodePool.get_node().get_tracks(cls=wavelink.LocalTrack, query=search)
            try:
                return await self.play_music_slash(vc,track[0],interaction=interaction)
            except Exception as e:
                logger.error(str(e))

        stype = song_type(search)
        if stype=='yt':
            try:
                search = await wavelink.YouTubeTrack.search(query=search, return_first=True)
            except IndexError:
                return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Couldn\'t find any results',color=discord.Color.red()),ephemeral=True)
            await self.play_music_slash(vc,search,interaction=interaction)


        elif stype=='yt_playlist':
            search=search.split('list=')[1]

            await interaction.response.defer(thinking =True)

            playlist = await wavelink.NodePool.get_node().get_playlist(wavelink.YouTubePlaylist, search)
            try:
                for track in playlist.tracks:
                    if not vc.is_playing():
                        await self.play_music_slash(vc,track,interaction=interaction)
                    else:
                        vc.queue.put(track)

                await interaction.channel.send(embed=discord.Embed(description = f'Queued {len(playlist.tracks)} Tracks',color=discord.Color.random()))
            except Exception as e:
                await interaction.followup.send(f'```py\n{e}```')



        elif stype=='spotify':
            await interaction.response.defer(thinking=True)
            try:
                decode = spotify.decode_url(search) ;print(decode['type']== spotify.SpotifySearchType.playlist)

                if decode['type']== spotify.SpotifySearchType.track:
                    search = await spotify.SpotifyTrack.search(query=decode['id'], type=decode['type'],return_first=True)
                    await self.play_music_slash(vc,search,interaction=interaction)
                else:
                    tracks = spotify.SpotifyTrack.iterator(query=decode['id'], type=decode['type'],partial_tracks=True)
                    async for partial in tracks:                
                        if vc.is_playing():
                            vc.queue.put(partial)
                        else:
                            await self.play_music_slash(vc,partial,interaction=interaction)
                await interaction.followup.send(embed=discord.Embed(description = f'Queued {(tracks._count)} Tracks',color=discord.Color.random()))                  
            except Exception as e:
                logger.error(e)
                return await interaction.followup.send(embed=discord.Embed(description=f'{self.red_check} | Couldn\'t find track',color=discord.Color.red()))
 

        elif stype == 'sc':
            if self.soundcloud_id is None:
                return 
            await interaction.response.defer(thinking=True)            
            api = SoundcloudAPI(client_id=self.soundcloud_id)
            try:
                result = await api.resolve(search)
            except Exception as e:
                logger.error(e)
                try:
                    async with aiohttp.ClientSession() as session:
                        async with session.get(search,headers=headers) as response:
                            if response.status==200:
                                search = response._real_url.human_repr()
                                result = await api.resolve(search)
                except Exception as e:                                                                                   
                    logger.error(e)
                    return await interaction.followup.send(embed=discord.Embed(description=f'{self.red_check} | Couldn\'t find track',color=discord.Color.red()))
            await self.sound_cloud(vc,interaction,result)    


        elif stype == 'deezer':
            await interaction.response.defer(thinking=True)
            await self.deezer(vc,interaction,search)

#===============================================================================================
    class DropdownView(View):
        def __init__(self,*args,**kwargs):
            super().__init__(timeout=30)
            self.interaction:Interaction = args[2]
            self.add_item(Dropdown(*args,**kwargs))

        async def on_timeout(self):
            try:
                await self.interaction.delete_original_message()
            except:
                pass

    
    @app_commands.command(name="search",description='Search a specific querry')
    @app_commands.describe(search="Enter the querry")
    async def search_slash(self, interaction: discord.Interaction,search:str) -> None:        
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Please join a voice channel',color=discord.Color.red()),ephemeral=True)

        if not interaction.guild.voice_client:
            vc: Player = await interaction.user.voice.channel.connect(cls=Player)  
            await interaction.guild.change_voice_state(channel=vc.channel,self_deaf=True)       
        else:
            if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
                if all([x.bot for x in interaction.guild.voice_client.channel.members]):
                    await interaction.guild.voice_client.move_to(interaction.user.voice.channel)
                else:
                    return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

            vc: Player = interaction.guild.voice_client
            
        if vc.is_paused():
            await vc.resume()

        vc.set_values(interaction)

        tracks = await wavelink.YouTubeTrack.search(query=search)
        if tracks==[]:
            return await interaction.response.send_message(embed=discord.Embed(description='Couldnt find results',color=discord.Color.random()))  
        tracks = tracks[:10]
        soptions = [discord.SelectOption(label = track.title[:100], value=track.identifier, description= f'by {track.author} ║ {duration(int(track.duration))}')  for track in tracks ]
        desc=''
        for no, track in enumerate(tracks,start=1):
            desc+=f'`{no}.` {track.title}  **-**  `{duration(int(track.duration))}`' + '\n\n' 
        view= View()
        view.add_item(self.relatedDropdown(soptions,self,vc,delMsg=interaction))
        await interaction.response.send_message(embed=discord.Embed(title='Search Results',description=desc),view=view)
#===============================================================================================

    @app_commands.command(name="disconnect",description='Disconnect from voice channel')
    async def disconnect_slash(self, interaction: discord.Interaction) -> None:      
        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not Connected to any voice channel',color=discord.Color.red()),ephemeral=True)

        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are not in any voice channel!',color=discord.Color.red()),ephemeral=True)

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

        vc: Player = interaction.guild.voice_client

        check = await self.is_privilaged(interaction,vc)
        if not check:
            rid = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | DJMode is enabled!. You do not have the required role <@&{rid}> !',color=discord.Color.red()),ephemeral=True)

        await disconnect_all(vc)
        await interaction.response.send_message(embed=discord.Embed(description='<a:tick:911542278781276190> | Disconnected',color=discord.Color.random()) )

#===============================================================================================

    class Remove_multiple_song(discord.ui.Modal,title='Remove Multiple Tracks'):
        def __init__(self,vc:Player,emoji) -> None:
            super().__init__()
            self.vc=vc
            self.green_tick=emoji

        songs = discord.ui.TextInput(
            label='Index',
            style=discord.TextStyle.short,
            placeholder='Input the track\'s index seperated by "," coma',
            required=True
        )

        async def on_submit(self, interaction: discord.Interaction):
            await interaction.response.defer(ephemeral=True)
            sender = postman(interaction)
            indices = self.songs.value.split(',')
            spec = 'Single Track' if len(indices)==1 else 'Multiple Tracks'
            queue = self.vc.queue.copy()            
            for i in indices:
                if not i.isdigit():
                    return await sender(embed=discord.Embed(description='Invalid data input.'))
                if not int(i)-1 in range(self.vc.queue.count) or int(i)<=0:
                    return await sender(embed=discord.Embed(description=f'`{int(i)}` is not a valid index'),ephemeral=True)
                song = queue.__getitem__(int(i)-1)
                index=self.vc.queue._index(song)
                self.vc.queue.__delitem__(index)
            return await sender(embed=discord.Embed(description=f'{self.green_tick} | Removed `{spec}` from the queue'))

        
        async def on_error(self, error: Exception, interaction: Interaction) -> None:
            sender=postman(interaction)
            logger.error(error)
            await sender(embed=discord.Embed(description='Oops! Something went wrong.'), ephemeral=True)
        

    @app_commands.command(name="remove",description='Remove a song or songs from queue')
    @app_commands.describe(option="Chose the options for removing track")
    @app_commands.choices(option=[
        app_commands.Choice(name='Last Track',value=1),
        app_commands.Choice(name='First Track',value=2),    
        app_commands.Choice(name='Single or Multiple Tracks',value=3),
        app_commands.Choice(name='Duplicates',value=4)            
    ])
    async def remove_slash(self,interaction:Interaction,option:app_commands.Choice[int]):
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()),ephemeral=True)

        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not connected to any voice channel',color=discord.Color.red()),ephemeral=True) 

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()),ephemeral=True)

        vc: Player = interaction.guild.voice_client

        if vc.queue.is_empty:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Queue is empty',color=discord.Color.red()),ephemeral=True)        

        if option.value==1:
            vc.queue.__delitem__(-1)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Removed `{option.name}` from the queue'))
        elif option.value==2:
            vc.queue.__delitem__(0)            
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Removed `{option.name}` from the queue'))
        elif option.value==3:
            await interaction.response.send_modal(self.Remove_multiple_song(vc,self.green_tick))
        elif option.value==4:
            tracks= set([x.title for x in vc.queue])
            songs =[]
            for track in vc.queue:
                if track.title in tracks:
                   songs.append(track)
                   tracks.remove(track.title)
            vc.queue.clear()
            vc.queue.extend(songs)            
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Removed `{option.name}` from the queue'))
                    
#===============================================================================================

#===============================================================================================

    @app_commands.command(name="skipto",description='Jump to a particular song in queue')
    @app_commands.describe(index="Enter index of song")    
    async def skipto_slash(self, interaction: discord.Interaction,index:int) -> None:  

        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not Connected to any voice channel',color=discord.Color.red()),ephemeral=True)

        elif interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are not in any voice channel!',color=discord.Color.red()),ephemeral=True)

        else:        
            if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
                return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

        vc:Player = interaction.guild.voice_client

        check = await self.is_privilaged(interaction,vc)
        if not check:
            rid = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | DJMode is enabled!. You do not have the required role <@&{rid}> !',color=discord.Color.red()),ephemeral=True)
        if not vc.queue.is_empty:
            if index-1> vc.queue.__len__(): 
                return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Index not found!',color=discord.Color.red()),ephemeral=True)
            else:
                for _ in range(index-1):
                    vc.queue.__delitem__(0)
                await vc.stop()
                return await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_check} | Skipped to index `{index}` !',color=discord.Color.green()))
        else:
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Queue is empty',color=discord.Color.red()))


#===============================================================================================

    @app_commands.command(name="shuffle",description='Shuffle the queue')
    async def shuffle_slash(self, interaction: discord.Interaction) -> None: 
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.__reduce_ex__()),ephemeral=True)

        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not connected to any voice channel',color=discord.Color.red()),ephemeral=True)
        
        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))
        
        vc: Player = interaction.guild.voice_client 

        check = await self.is_privilaged(interaction,vc)
        if not check:
            rid = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | DJMode is enabled!. You do not have the required role <@&{rid}> !',color=discord.Color.red()),ephemeral=True)
        if not vc.queue.is_empty:
            random.shuffle(vc.queue._queue)
            await interaction.response.send_message(embed=discord.Embed(description = f'{self.green_tick} | Queue shuffled'))
        else:
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Queue is empty!',color=discord.Color.red()),ephemeral=True)

#===============================================================================================
    class np_view_slash(View):
        def __init__(self,inter,vc,bot,lyrics_view):
            super().__init__(timeout=30)
            self.inter=inter
            self.vc=vc
            self.bot=bot
            self.lyrics_view=lyrics_view
            
        @discord.ui.button(label = 'Backward(10s)',style=discord.ButtonStyle.primary,custom_id='back')
        async def button_backward(self,interaction:discord.Interaction,button):             
            pos = self.vc.position
            if self.vc.position - 10<0:
                pos = 0
            else:
                pos -= 10
            await self.vc.seek(pos*1000)
            await asyncio.sleep(0.5)
            track = self.vc.source
            position= f'0s' if duration(int(self.vc.position)) is None else duration(int(self.vc.position))
            dur = duration(int(track.duration))
            guild = self.bot.get_guild(865459468665487381)

            embed = discord.Embed(title='Now Playing', description=f"{track.title} \n\n**{position}** {progress(self.vc.position,track.duration,guild)} **{dur}**", color=discord.Color.random())
            embed.add_field(name='Uploader',value=track.author)
            try:
                embed.set_thumbnail(url=track.thumb)
            except:
                pass
            length = 'Live' if track.is_stream() else f"{dur}"
            embed.add_field(name='Duration',value=f"{length}")                        
            await interaction.response.edit_message(embed=embed)


        @discord.ui.button(label = 'Lyrics',style=discord.ButtonStyle.green,custom_id='ly',emoji='📜')
        async def button_lyrics(self,interaction:discord.Interaction,button):        
            for btn in self.children:
                btn.disabled=True
            
            await interaction.response.edit_message(view=self)
            if self.vc.source is None:
                return

            await interaction.channel.trigger_typing()
            name = title_cleaner(self.vc.source.title)
            title = f'{name} lyrics'.replace(' ','+').replace('&','%26')
            URL = f'https://www.google.com/search?q={title}'
            try:
                response = await get_lyrics(URL)  
                if response is not None:
                    lyrics=response
                else:
                    raise Exception()    
            except Exception as e:                        
                return await self.inter.channel.send('Couldn\'t find lyrics') 

            if len(lyrics)>3900:
                view =self.lyrics_view(name,lyrics)
                embed = discord.Embed(title=name,description = lyrics[:3900],color=discord.Color.random()).set_footer(text = f'Requested by {interaction.user}',icon_url=interaction.user.avatar.url)
                await interaction.followup.send(embed=embed ,view=view)
            else:
                await interaction.followup.send(embed= discord.Embed(title=name,description=lyrics,color = discord.Color.random()).set_footer(text = f'Requested by {self.inter.user}',icon_url=self.inter.user.avatar.url))

    
        @discord.ui.button(label = 'Forward(10s)',style=discord.ButtonStyle.primary,custom_id='front')
        async def button_forward(self,interaction:discord.Interaction,button):              
            pos = self.vc.position
            if self.vc.position + 10> self.vc.source.duration :
                pos = self.vc.source.duration
                for btn in self.children:
                    btn.disabled=True
                await interaction.response.edit_message(view=self)
                return 
            else:
                pos += 10
            await self.vc.seek(pos*1000)
            await asyncio.sleep(0.5)
            track = self.vc.source
            position= duration(int(self.vc.position))
            dur = duration(int(track.duration))
            guild = self.bot.get_guild(865459468665487381)

            embed = discord.Embed(title='Now Playing', description=f"{track.title} \n\n**{position}** {progress(self.vc.position,track.duration,guild)} **{dur}**", color=discord.Color.random())
            embed.add_field(name='Uploader',value=track.author)
            try:
                embed.set_thumbnail(url=track.thumb)
            except:
                pass
            length = 'Live' if track.is_stream() else f"{dur}"
            embed.add_field(name='Duration',value=f"{length}")                        
            await interaction.response.edit_message(embed=embed)


        async def interaction_check(self, interaction: discord.Interaction) -> bool:
            if interaction.user != self.inter.user:
                await interaction.response.send_message(embed=discord.Embed(description=f'This is only for {self.inter.user.mention}'),ephemeral=True)
                return False
            else:
                return True

        async def on_timeout(self):
            self.clear_items()
            try:     
                await self.inter.edit_original_message(view=self)
            except:pass


    @app_commands.command(name="nowplaying",description='Show information about the song currenty being played')
    async def nowplaying_slash(self, interaction: discord.Interaction) -> None:            
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()))      

        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not connected to any voice channel',color=discord.Color.red()),ephemeral=True) 

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

        vc: Player = interaction.guild.voice_client
        
        if vc.is_paused():
            return await interaction.response.send_message(embed=discord.Embed(description='Play back is currently paused',color=discord.Color.random()))

        if vc.is_playing():
            track = vc.source
            position= 'Live' if track.is_stream() else duration(int(vc.position))
            dur = 'Live' if track.is_stream() else duration(int(track.duration))
            guild = self.bot.get_guild(865459468665487381)

            poss = track.duration if track.is_stream() else vc.position
            embed = discord.Embed(title='Now Playing', description=f"{track.title} \n\n**{position}** {progress(poss,track.duration,guild)} **{dur}**", color=discord.Color.random())
            embed.add_field(name='Uploader',value=track.author)
            try:
                embed.set_thumbnail(url=track.thumb)
            except:
                pass

            length = 'Live' if track.is_stream() else f"{dur}"
            embed.add_field(name='Duration',value=f"{length}")  

            bot = self.bot

            if track.is_stream():
                (await interaction.response.send_message(embed=embed))  
            else:
                view= self.np_view_slash(interaction,vc,bot,self.lyrics_view)                
                await interaction.response.send_message(embed=embed,view=view)

        else:
            await interaction.response.send_message('Nothing is being played at this moment')

#===============================================================================================

    @app_commands.command(name="clear",description='Empty the current queue')
    async def clear_slash(self, interaction: discord.Interaction) -> None:          
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()),ephemeral=True)                 

        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not connected to any voice channel',color=discord.Color.red()),ephemeral=True)

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

        vc: Player = interaction.guild.voice_client  

        check = await self.is_privilaged(interaction,vc)
        if not check:
            rid = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | DJMode is enabled!. You do not have the required role <@&{rid}> !',color=discord.Color.red()),ephemeral=True)

        if not vc.queue.is_empty:      
            vc.queue.clear()
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Queue cleared',color=discord.Color.random()))
        else:
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Queue is empty!',color=discord.Color.red()),ephemeral=True)

#===============================================================================================

    @app_commands.command(name="stop",description='Stop the current player')
    async def stop_slash(self, interaction: discord.Interaction) -> None:        
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()),ephemeral=True)
                    
        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not connected to any voice channel',color=discord.Color.red()),ephemeral=True)
        
        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))
        
        vc: Player = interaction.guild.voice_client  

        check = await self.is_privilaged(interaction,vc)
        if not check:
            rid = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | DJMode is enabled!. You do not have the required role <@&{rid}> !',color=discord.Color.red()),ephemeral=True)

        vc.autoplay=False 
        vc.queue.reset()
        vc.loop = LoopMode.off
        await vc.stop()
        await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Player stopped',color=discord.Color.random()))            

#===============================================================================================         

    @app_commands.command(name="pause",description='Pause the current player')
    async def pause_slash(self, interaction: discord.Interaction) -> None:            
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()),ephemeral=True)

        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not connected to any voice channel',color=discord.Color.red()),ephemeral=True)

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

        vc: Player = interaction.guild.voice_client 

        check = await self.is_privilaged(interaction,vc)
        if not check:
            rid = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | DJMode is enabled!. You do not have the required role <@&{rid}> !',color=discord.Color.red()),ephemeral=True)

        if vc.is_playing():
            await vc.pause()
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Paused!'))

        elif vc.is_paused():
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Playback already paused!',color=discord.Color.red()))
#===============================================================================================
  

    @app_commands.command(name="resume",description='Resume audio playback')
    async def resume_slash(self, interaction: discord.Interaction) -> None:         
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()),ephemeral=True)
        
        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not connected to any voice channel',color=discord.Color.red()),ephemeral=True)
        
        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

        vc: Player = interaction.guild.voice_client 

        check = await self.is_privilaged(interaction,vc)
        if not check:
            rid = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | DJMode is enabled!. You do not have the required role <@&{rid}> !',color=discord.Color.red()),ephemeral=True)

        if vc.is_paused():
            await vc.resume()
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Resumed!',color=discord.Color.random()))   
        else:
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Player is not paused!',color=discord.Color.red()))


#===============================================================================================

    @app_commands.command(name="loop",description='Set a loop mode')
    @app_commands.describe(mode='Choose a loop mode')
    @app_commands.choices(mode=[
        app_commands.Choice(name='off', value=0),
        app_commands.Choice(name='current', value=1),
        app_commands.Choice(name='queue', value=2)                  
    ])     
    async def loop_slash(self, interaction: discord.Interaction,mode:app_commands.Choice[int]) -> None:            
        if interaction.user.voice is None:
            return await interaction.response.send_message("Please join a voice channel")     

        if not interaction.guild.voice_client:
            return await interaction.response.send_message('I am not connected to any voice channel')

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

        vc: Player = interaction.guild.voice_client  

        check = await self.is_privilaged(interaction,vc)
        if not check:
            rid = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | DJMode is enabled!. You do not have the required role <@&{rid}> !',color=discord.Color.red()),ephemeral=True)

        if mode.value==1:
            vc.loop=LoopMode.song
            await interaction.response.send_message(embed=discord.Embed(description='Looping `Current Track`',color=discord.Color.random()))
        elif mode.value==2:
            vc.loop = LoopMode.queue
            await interaction.response.send_message(embed=discord.Embed(description='Looping `Queue`',color=discord.Color.random()))          
        elif mode.value==0:
            vc.loop=LoopMode.off
            await interaction.response.send_message(embed=discord.Embed(description='Loop `Disabled`',color=discord.Color.random()))     

#===============================================================================================
              
    @app_commands.command(name="skip",description='Skip the current song')
    async def skip_slash(self, interaction: discord.Interaction) -> None:           
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()),ephemeral=True)   
        
        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not connected to any voice channel',color=discord.Color.red()),ephemeral=True)

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

        vc: Player = interaction.guild.voice_client  
 
        check = await self.is_privilaged(interaction,vc)
        if not check:
            rid = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | DJMode is enabled!. You do not have the required role <@&{rid}> !',color=discord.Color.red()),ephemeral=True)

        if vc.is_playing():
            await vc.stop()
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Skipping current track'))
        else:
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Nothing is being played at thing moment',color=discord.Color.red()))
#===============================================================================================
  
    class queue_view(View):
        def __init__(self,ctx,vc,page):
            super().__init__(timeout=60)
            self.ctx=ctx
            self.page = page
            self.vc=vc
        
        async def update(self,interaction:Interaction, songs:str,vc:Player,page:int,pages:int):
            embed1=discord.Embed(title=f'Queue {len(vc.queue)} songs',description = songs,color=discord.Color.random())
            embed1=embed1.set_footer(text='Viewing page {}/{}'.format(page, pages))
            await interaction.response.edit_message(embed=embed1)
            
            
        @discord.ui.button(label = 'First',style=discord.ButtonStyle.primary,custom_id='first',emoji='⏮')
        async def button_first(self,interaction:discord.Interaction,button):
            self.page = 1
            items_per_page = 10 ; import math
            pages = math.ceil(len(list(self.vc.queue)) / items_per_page)
            start = (self.page - 1) * items_per_page
            end = start + items_per_page
            if self.page>pages or self.page<=0:
                await interaction.response.defer()
            else:  
                songs='```ml\n'
                for no,track in enumerate(list(self.vc.queue)[start:end],start=1):
                    songs+=f'{no}. {track.title} \n\n'
                songs+='```'
                await self.update(interaction,songs,self.vc,self.page,pages)
                #embed1=discord.Embed(title=f'Queue {len(self.vc.queue)} songs',description = songs,color=discord.Color.random())
                #embed1=embed1.set_footer(text='Viewing page {}/{}'.format(self.page, pages))
                #await interaction.response.edit_message(embed=embed1)



        @discord.ui.button(label = 'Previous',style=discord.ButtonStyle.primary,custom_id='prev',emoji='⬅')
        async def button_prev(self,interaction:discord.Interaction,button):
            self.page -= 1
            items_per_page = 10 ; import math
            pages = math.ceil(len(list(self.vc.queue)) / items_per_page)
            if self.page<=0:
                self.page=pages                    
            start = (self.page - 1) * items_per_page
            end = start + items_per_page                          
            songs='```ml\n'
            for no,track in enumerate(list(self.vc.queue)[start:end],start=1):
                songs+=f'{no+(self.page-1)*10}. {track.title} \n\n'
            songs+='```'
            await self.update(interaction,songs,self.vc,self.page,pages)


        @discord.ui.button(label = 'Clear',style=discord.ButtonStyle.red,custom_id='clear',emoji='🗑')
        async def button_clear(self,interaction:discord.Interaction,button):
            self.vc.queue.clear()
            await interaction.response.edit_message(embed=discord.Embed(description=f'🟩 | Queue cleared',color=discord.Color.random()),view=None)

        @discord.ui.button(label = 'Next',style=discord.ButtonStyle.primary,custom_id='next',emoji='➡')
        async def button_next(self,interaction:discord.Interaction,button):
            self.page += 1
            items_per_page = 10 ; import math
            pages = math.ceil(len(list(self.vc.queue)) / items_per_page)
            if self.page>pages:
                self.page = 1                    
            start = (self.page - 1) * items_per_page
            end = start + items_per_page
            songs='```ml\n'
            for no,track in enumerate(list(self.vc.queue)[start:end],start=1):
                songs+=f'{no+(self.page-1)*10}. {track.title} \n\n'
            songs+='```'
            await self.update(interaction,songs,self.vc,self.page,pages)


        @discord.ui.button(label = 'Last',style=discord.ButtonStyle.primary,custom_id='last',emoji='⏭')
        async def button_last(self,interaction:discord.Interaction,button):
            items_per_page = 10 ; import math
            pages = math.ceil(len(list(self.vc.queue)) / items_per_page)
            self.page = pages
            start = (self.page - 1) * items_per_page
            end = start + items_per_page
            if self.page>pages or self.page<=0:
                await interaction.response.defer()
            else:  
                songs='```ml\n'
                for no,track in enumerate(list(self.vc.queue)[start:end],start=1):
                    songs+=f'{no+(self.page-1)*10}. {track.title} \n\n'
                songs+='```'
                await self.update(interaction,songs,self.vc,self.page,pages)

        async def on_timeout(self):
            try:   
                await self.ctx.edit_original_message(view=None)
            except:pass

    @app_commands.command(name="queue",description='Display current queue')
    async def queue_slash(self, interaction: discord.Interaction) -> None:            
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()))

        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not connected to any voice channel',color=discord.Color.red()),ephemeral=True) 

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

        vc: Player = interaction.guild.voice_client

        if not vc.queue.is_empty:
            page = 1
            items_per_page = 10 ; import math
            pages = math.ceil(len(list(vc.queue)) / items_per_page)
            start = (page - 1) * items_per_page
            end = start + items_per_page

            songs='```ml\n'
            for no,track in enumerate(list(vc.queue)[start:end],start=1):
                songs+=f'{no}. {track.title} \n\n'
            songs+='```'

            embed1=discord.Embed(title=f'Queue {len(vc.queue)} songs',description = songs,color=discord.Color.random())
            embed1=embed1.set_footer(text='Viewing page {}/{}'.format(page, pages))
# buttons   
            np = '' ; 
            if vc.is_playing():
                track = vc.source.title
                np = f'Now playing **{track}**'        
            if len(vc.queue)>10:             
                view= queue_view(interaction,vc,page)
                await interaction.response.send_message(np,embed=embed1,view = view)
            else:
                msg = await interaction.response.send_message(np,embed=embed1)
        else:
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Queue is empty!',color=discord.Color.red()))

#===============================================================================================

    @app_commands.command(name="seek",description='Seek to a specific position in song')
    @app_commands.describe(position='Duration to seek. `Eg -> 3:14 or 0:16 or 1:23:45`')
    async def seek_slash(self, interaction: discord.Interaction,position: str) -> None:         
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()),ephemeral=True)

        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not connected to any voice channel',color=discord.Color.red()),ephemeral=True)

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

        vc: Player = interaction.guild.voice_client  

        check = await self.is_privilaged(interaction,vc)
        if not check:
            rid = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | DJMode is enabled!. You do not have the required role <@&{rid}> !',color=discord.Color.red()),ephemeral=True)

        if vc.is_playing():
            try:
                secs = 0 if to_seconds(position)<0 else to_seconds(position)
            except:
                return await interaction.response.send_message(embed=discord.Embed(description='Please use proper timestamp. `Eg -> 3:14 or 0:16 or 1:23:45`',color=discord.Color.red()))
            
            if secs > vc.source.duration:
                return await interaction.response.send_message('Bro why u wanna seek out of the song',ephemeral=True)

            await vc.seek(secs*1000)
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Seeked!',color=discord.Color.random()))
#===============================================================================================
  
    group = app_commands.Group(name="filter", description="Apply filter for a song")
    @group.command(name="custom",description='Make a custom filter') 
    @app_commands.describe(speed='Set playback speed(default 1)',pitch='Set pitch(default 1)',rate='Set rate(default 1)',rotation='Set rotation(default 0)')
    async def custom_sub(self, interaction: discord.Interaction,speed:float=1.0, pitch:float=1.0, rate:float=1.0,rotation:float =0.0) -> None:
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()))      
        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not Connected to any voice channel',color=discord.Color.red()))                            

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

        for i in [speed,pitch,rate,rotation]:
            if not 0<=i<=5:
                return await interaction.response.send_message(embed=discord.Embed(description=f'Value of {i}should be between 0-5 ',color=discord.Color.random()),ephemeral=True)

        vc: Player = interaction.guild.voice_client 
        await vc.set_filter(
            wavelink.filters.Filter(                
                timescale=wavelink.filters.Timescale(speed=speed, pitch=pitch, rate=rate),
                rotation=wavelink.Rotation(rotation),
            ),seek=True
        )
        await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Applyting filter...Please wait.',color=discord.Color.random()))    

#seperate
    @app_commands.command(name="filters",description='Apply song filters')
    @app_commands.describe(mode='Choose a filter')
    @app_commands.choices(mode=[
        app_commands.Choice(name='Normal', value=1),
        app_commands.Choice(name='Nightcore', value=2),
        app_commands.Choice(name='Boost', value=3),
        app_commands.Choice(name='Piano', value=4),   
        app_commands.Choice(name='Metal', value=5),   
        app_commands.Choice(name='8d', value=6),                                        
        app_commands.Choice(name='Karoke', value=7),       
        app_commands.Choice(name='tremolo', value=8),  
        app_commands.Choice(name='earrape', value=9),           
        app_commands.Choice(name='vibrato', value=10) , 
        app_commands.Choice(name='lowpass', value=11),                          
    ])    
    async def filter_slash(self, interaction: discord.Interaction,mode:app_commands.Choice[int]) -> None:
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()))      

        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not Connected to any voice channel',color=discord.Color.red()))                

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))
        vc: Player = interaction.guild.voice_client       

        check = await self.is_privilaged(interaction,vc)
        if not check:
            rid = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | DJMode is enabled!. You do not have the required role <@&{rid}> !',color=discord.Color.red()),ephemeral=True)

        if mode.value == 1:
            await vc.set_filter(wavelink.filters.Filter(equalizer=wavelink.Equalizer.flat()),seek = True)
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Applyting filter...Please wait.',color=discord.Color.random()))

        elif mode.value == 2:
            await vc.set_filter(wavelink.filters.Filter(timescale=wavelink.filters.Timescale(speed=1.15, pitch=1.2, rate=1.15)),seek = True)
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Applyting filter...Please wait.',color=discord.Color.random()))

        elif mode.value == 3:
            await vc.set_filter(wavelink.filters.Filter(equalizer=wavelink.Equalizer.boost()),seek = True)
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Applyting filter...Please wait.',color=discord.Color.random()))

        elif mode.value == 4:
            await vc.set_filter(wavelink.filters.Filter(equalizer=wavelink.Equalizer.piano()),seek = True)
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Applyting filter...Please wait.',color=discord.Color.random()))

        elif mode.value == 5:
            await vc.set_filter(wavelink.filters.Filter(equalizer=wavelink.Equalizer.metal()),seek = True)
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Applyting filter...Please wait.',color=discord.Color.random()))      

        elif mode.value == 6:
            await vc.set_filter(wavelink.filters.Filter(channel_mix=wavelink.ChannelMix.switch(),rotation=wavelink.Rotation(speed=0.25)),seek = True)
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Applyting filter...Please wait.',color=discord.Color.random()))

        elif mode.value == 7:
            await vc.set_filter(wavelink.Filter(karaoke=wavelink.Karaoke()),seek = True)
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Applyting filter...Please wait.',color=discord.Color.random()))

        elif mode.value == 8:
            await vc.set_filter(wavelink.Filter(tremolo=wavelink.Tremolo()),seek = True)
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Applyting filter...Please wait.',color=discord.Color.random()))

        elif mode.value == 9:
            await vc.set_filter(wavelink.filters.Filter(distortion=wavelink.filters.Distortion(sin_offset=0,sin_scale=3,cos_offset=1,tan_offset=2,tan_scale=2,offset=1,scale=4)))
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Applyting filter...Please ~~beware~~ wait.',color=discord.Color.random()))

        elif mode.value == 10:
            await vc.set_filter(wavelink.filters.Filter(vibrato=wavelink.Vibrato()),seek = True)
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Applyting filter...Please wait.',color=discord.Color.random()))

        elif mode.value == 11:
            await vc.set_filter(wavelink.filters.Filter(low_pass=wavelink.filters.LowPass()),seek = True)
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Applyting filter...Please wait.',color=discord.Color.random()))

#=============================================================================================
    class lyrics_view(View):
        def __init__(self,interaction,name,lyrics):
            super().__init__(timeout=180)
            self.interaction=interaction
            self.title=name
            self.lyrics=lyrics
            self.page = 1

        async def update_embed(self,interaction:Interaction,title,lyrics,page,pages):
            embed1=discord.Embed(title=title,description = lyrics,color=discord.Color.random())
            embed1=embed1.set_footer(text='Viewing page {}/{}'.format(page, pages))
            await interaction.response.edit_message(embed=embed1)            

        @discord.ui.button(style=discord.ButtonStyle.primary,custom_id='first',emoji= '<:first:959014001264705576>')
        async def button_first(self,interaction:discord.Interaction,button):
            self.page = 1
            items_per_page = 3900 ; import math
            pages = math.ceil(len(self.lyrics) / items_per_page)
            start = (self.page - 1) * items_per_page
            end = start + items_per_page
            if self.page>pages or self.page<=0:
                await interaction.response.defer(ephemeral=True)
            else:  
                lyrics=self.lyrics[start:end]
                #embed1=discord.Embed(title=self.title,description = lyrics,color=discord.Color.random())
                #embed1=embed1.set_footer(text='Viewing page {}/{}'.format(self.page, pages))
                #await interaction.response.edit_message(embed=embed1)
                await self.update_embed(interaction,self.title,lyrics,self.page,pages)

        @discord.ui.button(style=discord.ButtonStyle.primary,custom_id='prev',emoji= '<:prev:959013753217773591>')
        async def button_prev(self,interaction:discord.Interaction,button):
            self.page -= 1
            items_per_page = 3900 ; import math
            pages = math.ceil(len(self.lyrics) / items_per_page)
            if self.page<=0:
                self.page=pages                    
            start = (self.page - 1) * items_per_page
            end = start + items_per_page                          
            lyrics=self.lyrics[start:end]
            await self.update_embed(interaction,self.title,lyrics,self.page,pages)

        @discord.ui.button(style=discord.ButtonStyle.red,custom_id='stop',emoji= '🗑')
        async def button_stop(self,interaction:discord.Interaction,button):
            await interaction.message.delete()

        @discord.ui.button(style=discord.ButtonStyle.primary,custom_id='next',emoji= '<:next:959013883778056192>')
        async def button_next(self,interaction:discord.Interaction,button):
            self.page += 1
            items_per_page = 3900 ; import math
            pages = math.ceil(len(self.lyrics) / items_per_page)
            if self.page>pages:
                self.page = 1                      
            start = (self.page - 1) * items_per_page
            end = start + items_per_page                          
            lyrics=self.lyrics[start:end]
            await self.update_embed(interaction,self.title,lyrics,self.page,pages)

        @discord.ui.button(style=discord.ButtonStyle.primary,custom_id='last',emoji= '<:last:959014162518904852>')
        async def button_last(self,interaction:discord.Interaction,button):
            items_per_page = 3900 ; import math
            pages = math.ceil(len(self.lyrics) / items_per_page)
            self.page = pages
            start = (self.page - 1) * items_per_page
            end = start + items_per_page
            if self.page>pages or self.page<=0:
                await interaction.response.defer(ephemeral=True)
            else:  
                lyrics=self.lyrics[start:end]
                await self.update_embed(interaction,self.title,lyrics,self.page,pages)

        async def on_timeout(self) -> None:
            for i in self.children:
                i.disabled=True
            try:await self.interaction.edit_original_message(view=None)
            except:pass



    @app_commands.command(name="lyrics",description='Show lyrics')
    @app_commands.describe(name='Song name')
    async def lyrics_slash(self, interaction: discord.Interaction,name:str=None) -> None:
        lyrics = ''             
        if name is None:
            if interaction.user.voice is None:
                return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()),ephemeral=True)

            if not interaction.guild.voice_client:
                return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not connected to any voice channel',color=discord.Color.red()),ephemeral=True) 

            if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
                return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()),ephemeral=True)

            vc: Player = interaction.guild.voice_client
            if vc.is_playing():
                await interaction.response.defer(thinking=True)
                name = title_cleaner(vc.source.title)
                title = f'{name} lyrics'.replace(' ','+').replace('&','%26')
                URL = f'https://www.google.com/search?q={title}'
                response = await get_lyrics(URL)
                if response is not None:
                    lyrics=response
                else:                        
                    return await interaction.followup.send('Couldn\'t find lyrics')
            else:
                return await interaction.followup.send(embed=discord.Embed(description=f'{self.red_check} Nothing is being played at this moment',color=discord.Color.red()))
        else:
            await interaction.response.defer(thinking=True)
            try:
                title = name.replace(' ','+').replace('&','%26')
                URL = f'https://www.google.com/search?q={title} lyrics'
                response = await get_lyrics(URL)  
                if response is not None:
                    lyrics=response
                else:
                    raise Exception()             
            except:
                try:
                    genius = Genius('KFJnh_CzKWQDQOqeV7aqZKRQOrqRJi2gLQQdUSMQ1RIRnCp92UrKs7lEygGTXZcE')
                    lyrics = genius.search_song(name).lyrics.replace('EmbedShare URLCopyEmbedCopy','').replace('Embed','').rstrip('1234567890')                    
                except Exception as e:
                    return await interaction.followup.send('Couldn\'t find lyrics')                


        if len(lyrics)>3900:
            view =self.lyrics_view(interaction,name,lyrics)
            embed = discord.Embed(title=name,description = lyrics[:3900],color=discord.Color.random()).set_footer(text = f'Requested by {interaction.user}',icon_url=interaction.user.avatar.url)
            await interaction.followup.send(embed=embed ,view=view)
        else:
            await interaction.followup.send(embed= discord.Embed(title=name,description=lyrics,color = discord.Color.random()).set_footer(text = f'Requested by {interaction.user}',icon_url=interaction.user.avatar.url))

#=============================================================================================

    @app_commands.command(name="lyricsdownload",description='Get the lyrics as a plane text file')
    @app_commands.describe(name='Song name')
    async def lyricsdownload_slash(self, interaction: discord.Interaction,name:str=None) -> None:
        lyrics = ''             
        if name is None:
            if interaction.user.voice is None:
                return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()),ephemeral=True)

            if not interaction.guild.voice_client:
                return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not connected to any voice channel',color=discord.Color.red()),ephemeral=True) 

            if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
                return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()),ephemeral=True)
          
            vc: Player = interaction.guild.voice_client
            await interaction.response.defer(thinking=True)
            if vc.is_playing():
                name = title_cleaner(vc.source.title)
                title = f'{name} lyrics'.replace(' ','+').replace('&','%26')
                URL = f'https://www.google.com/search?q={title}'
                response = await get_lyrics(URL)
                if response is not None:
                    lyrics=response
                else:                        
                    return await interaction.followup.send('Couldn\'t find lyrics')
            else:
                return await interaction.followup.send(embed=discord.Embed(description='Nothing is played at this moment'))
        else:
            try:
                await interaction.response.defer(thinking=True)
                title = name.replace(' ','+').replace('&','%26')
                URL = f'https://www.google.com/search?q={title} lyrics'
                response = await get_lyrics(URL)  
                if response is not None:
                    lyrics=response
                else:
                    raise Exception()             
            except:
                try:
                    genius = Genius('KFJnh_CzKWQDQOqeV7aqZKRQOrqRJi2gLQQdUSMQ1RIRnCp92UrKs7lEygGTXZcE')
                    lyrics = genius.search_song(name).lyrics.replace('EmbedShare URLCopyEmbedCopy','').replace('Embed','').rstrip('1234567890')                    
                except Exception as e:
                    return await interaction.followup.send('Couldn\'t find lyrics')               

        ly_bytes = io.StringIO()
        ly_bytes.write(lyrics)
        ly_bytes.seek(0)    
        await interaction.followup.send(file=discord.File(fp = ly_bytes,filename=f'{name}.txt'))

#=============================================================================================

    @app_commands.command(name="volume",description='Alter volume of the player')
    @app_commands.describe(volume='New volume')
    async def volume_slash(self, interaction: discord.Interaction,volume:float) -> None:  

        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not Connected to any voice channel',color=discord.Color.red()),ephemeral=True)

        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are not in any voice channel!',color=discord.Color.red()),ephemeral=True)

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

        if volume<0 or volume>100:
            return await interaction.response.send_message(f'{self.red_check} | Volume should be between `0` and `100`',color=discord.Color.red(),ephemeral=True)

        player: Player = interaction.guild.voice_client

        if 0<=volume<=100:
            await player.set_volume(volume)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Volume set to `{volume}` 🔊',color=discord.Color.random()))

#=============================================================================================
    @app_commands.command(name='move',description='Move a song in the queue to new position')
    @app_commands.describe(track='Index of the track in the queue you want to move',position='The new postion of the track')
    async def move_slash(self,interaction:discord.Interaction,track:int,position:int):
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()),ephemeral=True)

        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not connected to any voice channel',color=discord.Color.red()),ephemeral=True) 

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()),ephemeral=True)

        vc: Player = interaction.guild.voice_client

        check = await self.is_privilaged(interaction,vc)
        if not check:
            rid = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | DJMode is enabled!. You do not have the required role <@&{rid}> !',color=discord.Color.red()),ephemeral=True)

        if not vc.queue.is_empty:
            total = len(vc.queue)
            if track>total or position>total or track<=0 or position<=0:
                pos = track if track>total or track<=0 else position
                return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | No such index - {pos}',color=discord.Color.red()),ephemeral=True)
            song = vc.queue.__getitem__(track-1)
            vc.queue.__delitem__(track-1)
            vc.queue.put_at_index(position-1,song)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Track at postion `{track}` moved to positon `{position}`'))
        else:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Queue is empty',color=discord.Color.red()))            
#===============================================================================================

    @app_commands.command(name='artist',description='Shows top 20 songs of an artist')
    @app_commands.describe(name='artist\'s name')
    async def artist_slash(self,interaction:discord.Interaction,name:str):
        await interaction.response.defer(thinking=True)
        song_list=[]
        song_names=''
        genius = Genius('KFJnh_CzKWQDQOqeV7aqZKRQOrqRJi2gLQQdUSMQ1RIRnCp92UrKs7lEygGTXZcE')
        artist1 = genius.search_artist(name,0)

        if artist1 !=None:                
            a = genius.artist(artist1.id) # for image url
            image_url = a['artist']['image_url']

            song = genius.artist_songs(artist1.id,20,sort='popularity')
            for names in song['songs']:
                song_list.append(names['title'].capitalize())
            for num,title in enumerate(song_list,start=1):
                song_names+=f'{num}. **{title}**\n'
            await interaction.followup.send(embed=discord.Embed(title=f'{artist1.name}',description=song_names,color=discord.Color.random()).set_thumbnail(url=a['artist']['image_url']))
        else:
            await interaction.followup.send(embed=discord.Embed(title='Oops!',description=f'Coundn\'t find the artist: `{name}`',color=discord.Color.random()))
        

#===============================================================================================
  
    @commands.command(name="do",description='Evaluate code')
    @commands.is_owner()
    async def _eval(self,ctx, *, code):
        vc: Player = ctx.guild.voice_client

        if code.startswith("```") and code.endswith("```"):
            code = clean_code(code)
            local_variables = {
                "discord": discord,
                "commands": commands,
                "wavelink":wavelink, 
                "Player":Player,               
                "bot": self.bot,
                "ctx": ctx,
                "channel": ctx.channel,
                "author": ctx.author,
                "guild": ctx.guild,
                "message": ctx.message,
                "vc": vc
            }

            stdout = io.StringIO()

            try:
                with contextlib.redirect_stdout(stdout):
                    exec(
                        f"async def func():\n{textwrap.indent(code, '    ')}",
                        local_variables,
                    )

                    obj = await local_variables["func"]()
                    result = f"{stdout.getvalue()}"
            except Exception as e:
                result = "".join(format_exception(e, e, e.__traceback__))

            pager = paginator(
                timeout=100,
                entries=[result[i:i + 2000] for i in range(0, len(result), 2000)],
                length=1,
                prefix="```py\n",
                suffix="```")

            try: #########
                await pager.start(ctx)
            except: #########
                pass
                

        else:
            try:
                await ctx.send(embed=discord.Embed(description=eval(code),
                                                color=discord.Color.random()))
            except Exception as e:
                await ctx.send(e)

#===============================================================================================  

    @app_commands.command(name='autoplay',description='Toggle autoplay mode which automatically finds another song related to current song')
    async def autoplay_slash(self,interaction:discord.Interaction):
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Please join a voice channel',color=discord.Color.red()),ephemeral=True)

        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not Connected to any voice channel',color=discord.Color.red()))  
        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

        vc: Player = interaction.guild.voice_client 

        check = await self.is_privilaged(interaction,vc)
        if not check:
            rid = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | DJMode is enabled!. You do not have the required role <@&{rid}> !',color=discord.Color.red()),ephemeral=True)

        vc.autoplay^=True
        if not vc.autoplay:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | AutoPlay `Dislabled`!',color=discord.Color.red()))
        else:
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | AutoPlay `Enabled`!',color=discord.Color.red()))
            if vc.is_playing() and vc.queue.is_empty:
                self.next_autoplay_track = await get_next_autoplay_track(vc,vc.source.identifier)

#===============================================================================================

    @app_commands.command(name='replay',description='Replay current song')
    async def replay_slash(self,interaction:discord.Interaction):

        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not Connected to any voice channel',color=discord.Color.red()),ephemeral=True)

        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are not in any voice channel!',color=discord.Color.red()),ephemeral=True)

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

        vc: Player = interaction.guild.voice_client 
        
        check = await self.is_privilaged(interaction,vc)
        if not check:
            rid = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | DJMode is enabled!. You do not have the required role <@&{rid}> !',color=discord.Color.red()),ephemeral=True)

        if vc.is_playing():
            await vc.seek(0)
            if vc.is_paused():
                await vc.resume() 
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Replaying current song!',color=discord.Color.random()) )
        else:
            await interaction.response.send_message(embed=discord.Embed(description='Nothing is currently being played',color=discord.Color.random()) )

#===============================================================================================

    @app_commands.command(name='247',description='Toggle 24/7 mode for your server')
    async def _247_slash(self,interaction:discord.Interaction):  
        await interaction.response.defer(thinking=True)
        if interaction.user.guild_permissions.administrator:
            check = await self.bot_db.fetchall("SELECT * FROM tfs WHERE gid=?",interaction.guild.id)
            if not check:
                if interaction.user.voice is not None:
                    await self.bot_db.execute("INSERT INTO tfs VALUES(?,?)",interaction.guild.id,interaction.user.voice.channel.id)
                    try:
                        await interaction.user.voice.channel.connect(cls=Player)
                        await interaction.guild.change_voice_state(channel=interaction.user.voice.channel,self_deaf=True)    
                    except:pass
                else:
                    await self.bot_db.execute("INSERT INTO tfs(GID) VALUES(?)",interaction.guild.id)
                embed=discord.Embed(title='24/7 Mode',description = f'{self.green_tick} | 24/7 has been `enabled` for **{interaction.guild.name}**',color=discord.Color.random())
                if interaction.guild.icon is not None: embed.set_thumbnail(url=interaction.guild.icon.url)    
                return await interaction.followup.send(embed=embed)
            else:
                await self.bot_db.execute("DELETE FROM tfs WHERE gid=?",interaction.guild.id)   
                embed=discord.Embed(title='24/7 Mode',description = f'{self.red_check} | 24/7 has been `disbaled` for **{interaction.guild.name}**',color=discord.Color.red())
                if interaction.guild.icon is not None:embed.set_thumbnail(url=interaction.guild.icon.url)                  
                return await interaction.followup.send(embed=embed)
        else:
            await interaction.followup.send(embed=discord.Embed(description=f'{self.red_check} | You do not have required permissions',color=discord.Color.red()),ephemeral=True)


    @commands.Cog.listener()
    async def on_voice_state_update(self,member, before, after):
        try:
            if not self.bot.user in member.guild.voice_client.channel.members:
                await member.guild.voice_client.disconnect()
                logger.opt(colors=True).warning('<red>Right Click Disconnet spotted</red> <green> {gid} </green> .<yellow>DW 🤭</yellow>',gid=member.guild.id)
        except AttributeError:
            ...  

        gids = []
        gld = await self.bot_db.fetchall("SELECT gid FROM tfs")
        for i in gld:
           gids.append(i[0])
        if not member.bot and member.guild.id in gids:
           check = await self.bot_db.fetchall("SELECT vcid FROM tfs WHERE gid=?",member.guild.id)
           if check is not None and member.voice is not None and check[0] != member.voice.channel.id:
               await self.bot_db.execute("UPDATE tfs SET vcid=? WHERE gid=?",member.voice.channel.id,member.guild.id)


    @commands.Cog.listener()
    async def on_guild_remove(self,guild:discord.Guild) :
        await self.bot_db.execute("DELETE FROM tfs WHERE gid=?",guild.id)
        await self.bot_db.execute("DELETE FROM djdb WHERE gid=?",guild.id)

        channel= self.bot.get_channel(865497334347333642) 
        embed=discord.Embed(description=f'id:{guild.id} \nmembers:{guild.member_count}',color=discord.Color.random())
        try:embed.set_thumbnail(url=guild.icon.url)
        except:pass
        await channel.send(f'<@758681854424514561> Left **{guild.name}**',embed=embed)

    @commands.Cog.listener()
    async def on_guild_join(self,guild:discord.Guild) :
        channel= self.bot.get_channel(865497334347333642) 
        embed=discord.Embed(description=f'id:{guild.id} \nmembers:{guild.member_count}',color=discord.Color.random())
        try:embed.set_thumbnail(url=guild.icon.url)
        except:pass
        await channel.send(f'<@758681854424514561> Join **{guild.name}**',embed=embed)

#===============================================================================================

    @app_commands.command(name='live',description='Play live video')
    @app_commands.describe(link='Youtube video link')
    async def live_slash(self,interaction:discord.Interaction,link:str):      
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()))       

        if not interaction.guild.voice_client:
            vc: Player = await interaction.user.voice.channel.connect(cls=Player)      
            await interaction.guild.change_voice_state(channel=vc.channel,self_deaf=True)      
        else:
            if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
                if all([x.bot for x in interaction.guild.voice_client.channel.members]):
                    await interaction.guild.voice_client.move_to(interaction.user.voice.channel)
                else:
                    return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))
            vc: Player = interaction.guild.voice_client 

        vc.set_values(interaction)
        try:
            track = await wavelink.NodePool.get_node().get_tracks(wavelink.SearchableTrack,link)    
            await self.play_music_slash(vc,track[0],interaction=interaction)
        except Exception as e:
            await interaction.response.send_message(embed=discord.Embed(description='Pleave provide a suitable link'))
#===============================================================================================  

    @app_commands.command(name='save',description='Save the current song in dms')
    async def save_slash(self,interaction:discord.Interaction):
        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not Connected to any voice channel',color=discord.Color.red()))  

        elif interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are not in any voice channel!',color=discord.Color.red()))  

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

        else:        
            vc:Player = interaction.guild.voice_client            
            if vc.source is not None:
                track=vc.source
                embed=discord.Embed(
                        title='Song info',
                        description =track.title,
                        color=discord.Color.random()
                    ).add_field(name=f'Author',value=f'{track.author}')
                    
                if track.is_stream():
                    embed.add_field(name='Duration',value=f'Live')
                else:
                    embed.add_field(name='Duration',value=f'{duration(int(track.duration))}')

                #views = await view_count(track.uri)
                #try:                    
                #    if views is not None:embed.add_field(name='Views',value=views)
                #except:pass
                                
                try:embed.set_thumbnail(url=track.thumb)
                except:pass
                await interaction.response.send_message(embed=discord.Embed(description= f'{self.green_tick} | Dm sent',color=discord.Color.random()),ephemeral=True)
                await interaction.user.send(embed=embed)        
#===============================================================================================     
  
    dj = app_commands.Group(name="dj",description='dj commands')

    @dj.command(name='setrole',description='Set a role for DJ mode')
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(role='DJ role of your server')
    async def role_dj(self, interaction: discord.Interaction,role:discord.Role) -> None:   
        await interaction.response.defer(thinking=True)
        check = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
        if check is None:
            await self.bot_db.execute("INSERT INTO djdb(gid,roleid) VALUES(?,?)",interaction.guild_id,role.id)
        else:
            await self.bot_db.execute("UPDATE djdb SET roleid=? where gid=?",role.id,interaction.guild_id)
        return await interaction.followup.send(embed=discord.Embed(description=f'{self.green_tick} | DJ role set to {role.mention}'))

    @role_dj.error
    async def role_dj_error(self,interaction:discord.Interaction, error):
        if isinstance(error, discord.app_commands.MissingPermissions):
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | {str(error)}',color=discord.Color.red()),ephemeral=True)
#
    @dj.command(name='removerole',description='remove the existing DJ role')
    @app_commands.checks.has_permissions(administrator=True)
    async def removerole_dj(self, interaction: discord.Interaction) -> None:   
        await interaction.response.defer(thinking=True)
        check = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
        if check is None:
            return await interaction.followup.send(embed=discord.Embed(description=f'{self.red_check} | No role has been set before',color=discord.Color.red()),ephemeral=True)
        await self.bot_db.execute("DELETE FROM djdb where gid=?",interaction.guild_id)
        return await interaction.followup.send(embed=discord.Embed(description=f'{self.green_tick} | Existing role <@&{check}> has been removed'))

    @removerole_dj.error
    async def removerole_dj_error(self,interaction:discord.Interaction, error):
        if isinstance(error, discord.app_commands.MissingPermissions):
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | {str(error)}',color=discord.Color.red()),ephemeral=True)
#
    @dj.command(name='djmode',description='Enable or diable dj mode for your server')
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(mode='Enable or Disable dj mode')    
    @app_commands.choices(mode=[
        app_commands.Choice(name='Disable', value=0),
        app_commands.Choice(name='Enable', value=1)               
    ])      
    async def djmode(self,interaction:discord.Interaction,mode:app_commands.Choice[int]):
        await interaction.response.defer(thinking=True)
        if mode.value==0:
            await self.bot_db.execute("UPDATE djdb SET mode=0 WHERE gid=?",interaction.guild_id)
            return await interaction.followup.send(embed=discord.Embed(description=f'{self.green_tick} | DJ mode has been `Disabled` for this server'))
        elif mode.value==1:
            check = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            if check is None:
                return await interaction.followup.send(embed=discord.Embed(description=f'{self.red_check} | Please set a dj role using `/dj setrole`',color=discord.Color.red()),ephemeral=True)
            else:
                await self.bot_db.execute("UPDATE djdb SET mode=1 WHERE gid=?",interaction.guild_id)
                return await interaction.followup.send(embed=discord.Embed(description=f'{self.green_tick} | DJ mode has been `Enabled` for this server'))

    @djmode.error
    async def djmode_error(self,interaction:discord.Interaction, error):
        if isinstance(error, discord.app_commands.MissingPermissions):
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | {str(error)}',color=discord.Color.red()),ephemeral=True)

#===============================================================================================  
    @app_commands.command(name='swap',description='Swap the position between two tracks in queue')
    @app_commands.describe(first='Index of the first track',second='Index of the track you want to swap with')
    async def swap_slash(self,interaction:discord.Interaction,first:int,second:int):
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()),ephemeral=True)

        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not connected to any voice channel',color=discord.Color.red()),ephemeral=True) 

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()),ephemeral=True)

        vc: Player = interaction.guild.voice_client

        check = await self.is_privilaged(interaction,vc)
        if not check:
            rid = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | DJMode is enabled!. You do not have the required role <@&{rid}> !',color=discord.Color.red()),ephemeral=True)

        if vc.queue.is_empty:
            return await interaction.response.send_message(embed=discord.Embed(description='Queue is empty'),ephemeral=True)

        total = vc.queue.count
        if first>total or second>total or first<=0 or second<=0:
            pos = first if first>total or first<=0 else second
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | No such index - {pos}',color=discord.Color.red()),ephemeral=True)
        song1 = vc.queue.__getitem__(first-1)
        song2 = vc.queue.__getitem__(second-1)
        vc.queue.__delitem__(first-1)
        vc.queue.put_at_index(first-1,song2)
        vc.queue.__delitem__(second-1)            
        vc.queue.put_at_index(second-1,song1)
        return await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Swapped songs at index `{first}` and `{second}`')) 
#===============================================================================================  

    @app_commands.command(name='reverse-queue',description='Reverse the order of tracks in the queue')
    async def reverse_slash(self,interaction:Interaction):
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()),ephemeral=True)

        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not connected to any voice channel',color=discord.Color.red()),ephemeral=True) 

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()),ephemeral=True)

        vc: Player = interaction.guild.voice_client

        check = await self.is_privilaged(interaction,vc)
        if not check:
            rid = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | DJMode is enabled!. You do not have the required role <@&{rid}> !',color=discord.Color.red()),ephemeral=True)

        if vc.queue.is_empty:
            return await interaction.response.send_message(embed=discord.Embed(description='Queue is empty'),ephemeral=True)
        vc.queue._queue.reverse()
        await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Queue has been reversed',color=discord.Color.green()))

#===============================================================================================  

    @app_commands.command(name='sort',description='Sort the queue as per your wish')
    @app_commands.describe(order='Chose your order')
    @app_commands.choices(order=[
        app_commands.Choice(name='Alphabetical',value=1),
        app_commands.Choice(name='Alphabetical (reverse)',value=2),    
        #app_commands.Choice(name='Duration',value=3),
        #app_commands.Choice(name='Duration (reverse)',value=4)            
    ])
    async def sort_slash(self,interaction:Interaction,order:app_commands.Choice[int]):
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Please join a voice channel",color=discord.Color.red()),ephemeral=True)

        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not connected to any voice channel',color=discord.Color.red()),ephemeral=True) 

        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()),ephemeral=True)

        vc: Player = interaction.guild.voice_client

        check = await self.is_privilaged(interaction,vc)
        if not check:
            rid = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | DJMode is enabled!. You do not have the required role <@&{rid}> !',color=discord.Color.red()),ephemeral=True)
            
        if vc.queue.is_empty:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Queue is empty'),ephemeral=True)        

        _key,_rev=None,False

        if order.value == 1:
            _key = lambda x : x.title
            _rev= False
        elif order.value == 2:
            _key = lambda x : x.title
            _rev= True
        elif order.value == 3:
            _key = lambda x : x.duration
            _rev= False
        elif order.value == 4:
            _key = lambda x : x.duration
            _rev= True

        queue = sorted(vc.queue._queue,key=_key,reverse=_rev)
        vc.queue.clear()
        vc.queue.extend(queue)
        await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Sorted in `{order.name}` order'))        
#===============================================================================================

    @app_commands.command(name='announce',description="Toggle whether to announce when a new track starts playing [default: Enable]")
    @app_commands.choices(mode=[
        app_commands.Choice(name='Disable', value=0),
        app_commands.Choice(name='Enable', value=1)
    ])
    async def announce(self,interaction:Interaction,mode:app_commands.Choice[int]): # if check is 1, announce is already disabled
        check = await self.bot_db.fetchone("SELECT EXISTS(SELECT gid FROM announce WHERE gid = ?)",interaction.guild.id)
        if mode.value ==1:
            await self.bot_db.execute("DELETE FROM announce WHERE gid=?",interaction.guild.id)
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Announce mode enabled',color = discord.Color.green()))
        elif mode.value==0:
            await self.bot_db.execute("INSERT INTO announce VALUES (?)",interaction.guild.id) if not check else ...
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Announce mode disabled',color = discord.Color.red()))

    @app_commands.command(name='buttons',description="Toggle whether control buttons should be added with embed")
    @app_commands.choices(mode=[
        app_commands.Choice(name='Enable', value=1),
        app_commands.Choice(name='Disable', value=0)
    ])
    async def buttons(self,interaction:discord.Interaction,mode:app_commands.Choice[int]): # if check is 1, buttons enabled
        check = await self.bot_db.fetchone("SELECT EXISTS(SELECT gid FROM buttons WHERE gid = ?)",interaction.guild.id)
        if mode.value ==0:
            await self.bot_db.execute("DELETE FROM buttons WHERE gid=?",interaction.guild.id)
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Buttons disabled',color = discord.Color.red()))
        elif mode.value==1:
            await self.bot_db.execute("INSERT INTO buttons VALUES (?)",interaction.guild.id) if not check else ...
            await interaction.response.send_message(embed=discord.Embed(description=f'{self.green_tick} | Buttons enabled',color = discord.Color.green()))


# #===============================================================================================
    class relatedDropdown(discord.ui.Select):
        def __init__(self,options,music_class,vc,/,delMsg:Interaction=None):
            super().__init__(placeholder='Choose your songs...', min_values=1, max_values=len(options) if len(options)<25 else 25, options=options)    
            self.music_class:Music = music_class
            self.vc:Player = vc
            self.delMsg = delMsg

        async def callback(self, interaction: Interaction):
            if self.delMsg is not None:await self.delMsg.delete_original_response()
            await interaction.response.defer(thinking = True)
            count = 0
            for vid in self.values:
                try:
                    track = await wavelink.YouTubeTrack.search(query=vid, return_first=True)
                except IndexError:
                    return interaction.response.send_message(embed=discord.Embed(description=f"{self.music_class.red_check} | Couldn\'t load track {self.values.index(vid)+1}",color=discord.Color.red()))
                if self.vc.is_playing():
                    self.vc.queue.put(track)
                    count+=1
                else:
                    await self.music_class.play_music_slash(self.vc,track,interaction=interaction)
            if count >0:await postman(interaction)(embed=discord.Embed(description=f'Queued {count} track(s)',color=discord.Color.random()))

    @app_commands.command(name='related-tracks',description ="Show related tracks for the currently playing music")
    async def related(self,interaction:Interaction):
        if not interaction.guild.voice_client:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not Connected to any voice channel',color=discord.Color.red()),ephemeral=True)
        if interaction.user.voice is None:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are not in any voice channel!',color=discord.Color.red()),ephemeral=True)
        if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

        vc:Player = interaction.guild.voice_client
        if vc.source is None:return await interaction.response.send_message(embed=discord.Embed(description=f"{self.red_check} | Currently I am not playing any audio",color=discord.Color.random()))
        vid = vc.source.identifier
        url = f'https://www.youtube.com/watch?v={vid}&list=RD{vid}' 
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                result = ydl.extract_info(url, download=False)
                if result is None:return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Couldn\'t find tracks',color=discord.Color.red()))
                data = result.get("entries")[1:25]
                soptions = [discord.SelectOption(label = song.get("title")[:100], value=song.get("url"), description= f'by {song.get("uploader")} ║ {duration(int(song.get("duration")))}')  for song in data ]
                view = View()
                view.add_item(self.relatedDropdown(soptions,self,vc,delMsg=interaction))
                await interaction.response.send_message("Related tracks...",view=view)
        except Exception as e :
           print(e)
           return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Couldn\'t find tracks',color=discord.Color.red()))


#===============================================================================================


async def setup(bot):
    await bot.add_cog(Music(bot))
