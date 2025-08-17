import discord
import wavelink
import asyncio
from discord import Interaction, app_commands,SelectOption
from discord.ext import commands
from db.database import Database
from utils import (
    Player,postman,logger,
    get_duration,progress,create_embed,get_lyrics,
    try_connect,check_basics,check_privilages,is_voted,
    NowPlayingButtons,QueueViewButtons,SearchViewDropdown,LyricsViewDropdown,PlainLyricsButtons
)
from duration import to_seconds
from math import ceil
from config import emoji,color
from typing import cast
from lrcup import LRCLib
import deezer
import re
import time

REGEX_DEEZER = r"^https?:\/\/(?:www\.)?deezer\.com\/(?:[a-z]{2}\/)?(track|album|playlist)\/(\d+)(?:\?.*)?$"

class Music(commands.Cog):

    def __init__(self, bot: commands.Bot):
        self.bot:commands.Bot = bot
        self.soundcloud_id = None
        self.bot_db:Database = bot.db
        self.deezer = deezer.Client()
        self.lrclib = LRCLib()
    
    async def track_autocomplete(self,interaction: discord.Interaction,current: str) :
        if interaction.user.voice is None or not interaction.guild.voice_client or interaction.user.voice.channel != interaction.guild.voice_client.channel or interaction.guild.voice_client.queue.is_empty:
            return []
        db:Database = interaction.client.db
        player:Player = interaction.guild.voice_client
        check = (await db.fetchall("SELECT roleid,mode FROM djdb WHERE gid=?",interaction.guild_id))[0]  #(1013481738216943737, 0)
        djrole,mode = check
        if mode and not djrole in [r.id for r in interaction.user.roles]:  # if djrole is not in list of roles of current user
            return []
        player: Player = cast(Player, interaction.guild.voice_client)
        return [app_commands.Choice(name=f"{player.queue.index(track)+1}. {track.title} - {track.author}"[:99], value=player.queue.index(track)) for track in player.queue._items if current.lower() in track.title.lower()][:25]

    async def hitory_track_autocomplete(self,interaction: discord.Interaction,current: str) :
        if interaction.user.voice is None or not interaction.guild.voice_client or interaction.user.voice.channel != interaction.guild.voice_client.channel or interaction.guild.voice_client.queue.is_empty:
            return []
        db:Database = interaction.client.db
        player:Player = interaction.guild.voice_client
        check = (await db.fetchall("SELECT roleid,mode FROM djdb WHERE gid=?",interaction.guild_id))[0]  #(1013481738216943737, 0)
        djrole,mode = check
        if mode and not djrole in [r.id for r in interaction.user.roles]:  # if djrole is not in list of roles of current user
            return []
        player: Player = cast(Player, interaction.guild.voice_client)
        return [app_commands.Choice(name=f"{player.queue.history.index(track)+1}. {track.title} - {track.author}"[:99], value=player.queue.history.index(track)) for track in player.queue.history._items if current.lower() in track.title.lower()][:25]
  
    
    async def initiate_play(self,interaction:Interaction,player:Player,search:str|list):
        sender = postman(interaction)

        if isinstance(search,str):
            tracks: wavelink.Search = await wavelink.Playable.search(search,source="spsearch")
            if tracks==[]:
                return await sender(embed=discord.Embed(description=f"{emoji.red_check} | No results found",color=color.red))

            # if tracks.is_stream: #not here coz this is list of tracks
            #     pass  # TODO : create live stream premium or voting

        else:
            async def get_track(search:str)->wavelink.Playable:
                tracks: wavelink.Search = await wavelink.Playable.search(search,source="spsearch")
                if not tracks==[]:
                    return tracks[0]

            search = search[:25]
            tasks = [asyncio.create_task(get_track(track)) for track in search]
            search = await asyncio.gather(*tasks)

        if isinstance(tracks, wavelink.Playlist):
            if isinstance(search,list):
                tracks = search
            if not player.playing:
                await player.play(tracks.pop(0))
            added: int = await player.queue.put_wait(tracks,atomic=False)
            await sender(embed=discord.Embed(description=f"Added the playlist ({added} songs) to the queue.",color=discord.Color.random()))
        else:
            track:wavelink.Playable = tracks[0]
            if not player.playing:
                await player.play(track)
                await sender(embed=discord.Embed(description="Queued 1 track",))
                await asyncio.sleep(5)
                await interaction.delete_original_response()
            else:
                await player.queue.put_wait(track)
                await sender(embed=create_embed('Added to Queue',track))
        
        #player.response_msg = await interaction.original_response() #TODO check and implement

#----------------------EVENTS----------------------------------------------------------------------------------

    @commands.Cog.listener()
    async def on_voice_state_update(self,member:discord.Member, before:discord.VoiceState, after:discord.VoiceState):
        if member == self.bot.user and after.channel is None:
            try:
                await before.channel.edit(status=None)
            except Exception as e:
                logger.error(e)


    @commands.Cog.listener()
    async def on_wavelink_node_ready(self, payload: wavelink.NodeReadyEventPayload) -> None:
        print(f"Node {payload.node!r} is ready!")

    @commands.Cog.listener()
    async def on_wavelink_inactive_player(self,player: Player):
        check = await self.bot_db.fetchone("SELECT vcid FROM tfs WHERE gid=?",player.guild.id)
        if check:
            return
        try:
            embed=discord.Embed(description=f"The player was inactive for {int(player.inactive_timeout/60)} minutes. Disconnecting!",color=color.red)
            embed.set_footer(text="Enable /247 to prevents disconnecting.")
            player.queue.reset()
            await player.disconnect(force=True)
            await player.chat.send(embed=embed)
        except Exception as e:
            logger.error(e)

    @commands.Cog.listener()
    async def on_wavelink_track_exception(self, payload: wavelink.TrackExceptionEventPayload) -> None:
        logger.error(f"Exception {payload.exception}")
        await payload.player.channel.edit(status=None)
        ##########
            # if player and player.chat is not None:
            #     embed = discord.Embed(description=f"{emoji.red_check} | An error occured !",color=color.danger)
            #     if payload.player.autoplay != wavelink.AutoPlayMode.disabled:
            #         payload.player.autoplay=wavelink.AutoPlayMode.disabled
            #         embed.set_footer("Auto play has been disabled.")
            #     await payload.player.chat.send(embed=embed)

    @commands.Cog.listener()
    async def on_wavelink_track_start(self,payload: wavelink.TrackStartEventPayload):
        player:Player = payload.player #TODO if autoplay enabled and used /play, 2 embeds are send
        #if player.autoplay == wavelink.AutoPlayMode.enabled:
        announce_check = await self.bot_db.fetchone("SELECT EXISTS(SELECT gid FROM announce WHERE gid = ?)",player.guild.id)
        if not announce_check: # if announce_check is 1(true) - dont announce(disabled)
            await player.chat.send(embed=create_embed("Now Playing",player.current))
        
        try:
            await payload.player.channel.edit(status=f"🎵 {payload.track.title}")
        except Exception as e:
            logger.error(e)


    @commands.Cog.listener()
    async def on_wavelink_track_end(self,payload: wavelink.TrackEndEventPayload):
        player:Player = payload.player
        
        if not player:
            return
        
        if player.queue.is_empty and player.autoplay == wavelink.AutoPlayMode.disabled:
            try:
                await payload.player.channel.edit(status=None)
            except Exception as e:
                ...

        if not player.queue.is_empty and player.autoplay == wavelink.AutoPlayMode.disabled: 
            await player.play(player.queue.get())
            #await player.response_msg.delete() #TODO implement if needed

    @commands.Cog.listener()
    async def on_wavelink_node_closed(node: wavelink.Node, disconnected: list[Player]): 
        logger.error(f"Node closed: {node}. Disconnected players: {disconnected}") 
        # Handle node closed to prevent spamming 
        for player in disconnected: 
            try:
                current:wavelink.Playable = player.current
                q_items:list[wavelink.Playable] = player.queue._items
                mode:wavelink.AutoPlayMode = player.autoplay
                vc = player.channel

                player.queue.reset()
                await player.stop() 
                
                await asyncio.sleep(0.5)
                player = await vc.connect(cls=Player,self_deaf=True)
                await player.queue.put_wait(q_items)
                await player.play(current)
                player.autoplay = mode
            except Exception as e:
                logger.error(e)

#----------------------------------------------------------------------------------------------
    @app_commands.command(name="join",description='Join the user voice channel.')
    @try_connect()
    async def join_(self, interaction: discord.Interaction) -> None:  
        await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.green_tick} | Joined {interaction.guild.voice_client.channel.mention}',color=discord.Color.random()))


    @app_commands.command(name="play",description='Play a querry')
    @app_commands.describe(query="Enter the querry or link") 
    @try_connect()
    async def play_(self, interaction: Interaction,query:str) -> None:
        
        await interaction.response.defer(thinking=True,ephemeral=False)  #TODO emphemeral if announce false
        player:Player = cast(Player,interaction.guild.voice_client)

        if not player.chat:
            player.chat = interaction.channel

        if "deezer.com" in query:
            match = re.match(REGEX_DEEZER, query)
            category:str =  match.group(1)
            _id:int = int(match.group(2))
            if category == "track":
                song = self.deezer.get_track(_id)
                query = f"{song.title} {song.artist.name}"
            else:
                item = self.deezer.get_album(_id) if category=="album" else self.deezer.get_playlist(_id)
                query = [f"{i.title} {i.artist.name}" for i in item.tracks]
    
        #TODO add additional music support
        await self.initiate_play(interaction,player,query)

    @app_commands.command(name="pause",description='Pause the current player')
    @check_basics()
    @check_privilages()
    async def pause_(self, interaction: discord.Interaction) -> None:  
        try:
            player: Player = cast(Player, interaction.guild.voice_client)
            await player.pause(True)
            await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.green_tick} | Paused",color=color.success))
        except Exception as e:
            logger.error(e)
            await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.red_check} | An error occured!",color=color.danger))

    @app_commands.command(name="resume",description='Resume the current player')
    @check_basics()
    @check_privilages()
    async def resume_(self, interaction: discord.Interaction) -> None:  
        try:
            player: Player = cast(Player, interaction.guild.voice_client)
            await player.pause(False)
            await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.green_tick} | Resuming",color=color.success))
        except Exception as e:
            logger.error(e)
            await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.red_check} | An error occured!",color=color.danger))

    @app_commands.command(name="skip",description='Skip the current song')
    @check_basics()
    @check_privilages()
    async def skip_(self, interaction: Interaction) -> None:
        try:
            player: Player = cast(Player, interaction.guild.voice_client)
            await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.green_tick} | Skipping `{player.current.title}`",color=color.success))
            await player.skip(force=True)
            if player.paused:
                await asyncio.sleep(0.5)
                await player.pause(False)
        except Exception as e:
            logger.error(e)
            await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.red_check} | An error occured!",color=color.danger))

    @app_commands.command(name="skipto",description='Jump to a particular song in queue')
    @app_commands.describe(index="Enter index of song")    
    @app_commands.autocomplete(index=track_autocomplete)
    @check_basics()
    @check_privilages()
    async def skipto_(self, interaction: discord.Interaction,index:int) -> None:  
        player: Player = cast(Player, interaction.guild.voice_client)

        if  player.queue.is_empty:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.red_check} | Queue is empty',color=color.danger))
        
        if index> player.queue.count: 
            return await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.red_check} | Index not found!',color=color.danger),ephemeral=True)
        else:
            for _ in range(index):
                player.queue.__delitem__(0)
            if player.playing:
                await player.skip()
            return await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.green_tick} | Skipped to index `{index+1}` !',color=color.green))

    @app_commands.command(name="remove",description='Remove a particular song in queue')
    @app_commands.describe(index="Enter index of song")    
    @app_commands.autocomplete(index=track_autocomplete)
    @check_basics()
    @check_privilages()
    async def remove_(self,interaction: discord.Interaction,index:int) -> None:
        player: Player = cast(Player, interaction.guild.voice_client)
        if  player.queue.is_empty:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.red_check} | Queue is empty',color=color.danger))
        if index> player.queue.count: 
            return await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.red_check} | Index not found!',color=color.danger),ephemeral=True) 
        player.queue.__delitem__(index)
        await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.green_tick} | Removed track at index `{index+1}` !',color=color.green))

    @app_commands.command(name="disconnect",description='Disconnect from voice channel')
    @check_basics()
    @check_privilages()
    async def disconnect_(self, interaction: discord.Interaction) -> None:     
        try:
            player: Player = cast(Player, interaction.guild.voice_client)
            await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.green_tick} | Disconnected",color=color.success))
            await player.disconnect(force=True)
        except Exception as e:
            logger.error(e)
            await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.red_check} | An error occured!",color=color.danger))

    @app_commands.command(name="nowplaying",description='Show information about the song currenty being played')
    @check_basics()
    async def nowplaying_(self, interaction: discord.Interaction) -> None:     # TODO - make view for nowplaying 
        player:Player = cast(Player,interaction.guild.voice_client)
        if player.playing:
                track = player.current
                position= 'Live' if track.is_stream else get_duration(int(player.position/1000))
                dur = 'Live' if track.is_stream else get_duration(int(track.length/1000))

                poss = track.length if track.is_stream else player.position
                embed = discord.Embed(title='Now Playing', description=f"{track.title} \n\n**{position}** {progress(poss,track.length)} **{dur}**", color=discord.Color.random())
                embed.add_field(name='Uploader',value=track.author)
                try:
                    embed.set_thumbnail(url=track.artwork)
                except:
                    pass

                length = 'Live' if track.is_stream else f"{dur}"
                embed.add_field(name='Duration',value=f"{length}")  


                if track.is_stream:
                    (await interaction.response.send_message(embed=embed))  
                else:
                    #view= self.np_view_slash(interaction,vc,bot,self.lyrics_view)   
                    view = NowPlayingButtons(interaction.user.id)             
                    await interaction.response.send_message(embed=embed,view=view)
        else:
            await interaction.response.send_message('Nothing is being played at this moment')

    @app_commands.command(name="queue",description='Display current queue')
    @check_basics()
    async def queue_(self, interaction: discord.Interaction) -> None:    
        player: Player = cast(Player, interaction.guild.voice_client)

        if player.queue.count==0:
            return await interaction.response.send_message(embed=discord.Embed(description=f"Queue is empty"))
        page = 1
        items_per_page=10
        pages = ceil(player.queue.count / items_per_page)
        start = 0
        end = 10

        songs='```ml\n'
        for no,track in enumerate(player.queue._items[start:end],start=1):
            songs+=f'{no}. {track.title} \n\n'
        songs+='```'
        embed=discord.Embed(title=f'Queue {player.queue.count} songs',description = songs,color=discord.Color.random())
        embed=embed.set_footer(text=f'Viewing page {page}/{pages}')
        await interaction.response.send_message(embed=embed,view=QueueViewButtons(interaction,player) if player.queue.count>10 else discord.utils.MISSING)

    @app_commands.command(name="search",description='Search for tracks')
    @app_commands.describe(search="Enter the querry")
    @try_connect()
    async def search_(self, interaction: discord.Interaction,search:str) -> None: 
        await interaction.response.defer(thinking=True,ephemeral=False)
        player:Player = cast(Player,interaction.guild.voice_client)

        if not player.chat:
            player.chat = interaction.channel
        
        tracks=[]

        if "deezer.com" in search:
            match = re.match(REGEX_DEEZER, search)
            category:str =  match.group(1)
            _id:int = int(match.group(2))
            if category == "track":
                song = self.deezer.get_track(_id)
                search = f"{song.title} {song.artist.name}"
            else:
                item = self.deezer.get_album(_id) if category=="album" else self.deezer.get_playlist(_id)
                tracks = [f"{i.title} {i.artist.name}" for i in item.tracks]

        if tracks==[]:
            tracks: wavelink.Search = await wavelink.Playable.search(search,source="spsearch")
            if tracks==[]:
                return await interaction.followup.send(embed=discord.Embed(description=f"{emoji.red_check} | No tracks found",color=color.red))
            tracks = tracks[:25]


        soptions = [SelectOption(label=track.title[:100], value=tracks.index(track) , description= f'by {track.author} ║ {get_duration(int(track.length/1000))}')  for track in tracks ]
        view = SearchViewDropdown(interaction,soptions,tracks)
        await interaction.followup.send(embed=discord.Embed(title=f"Results for \"{search}\" "),view=view)



    @app_commands.command(name="shuffle",description='Shuffle the queue')
    @check_basics()
    @check_privilages()
    async def shuffle_(self, interaction: discord.Interaction) -> None: 
        try:
            player: Player = cast(Player, interaction.guild.voice_client)
            player.queue.shuffle()
            await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.green_tick} | Queue has been shuffled.",color=color.success))
        except Exception as e:
            logger.error(e)
            await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.red_check} | An error occured!",color=color.danger))

    @app_commands.command(name="clear",description='Empty the current queue')
    @check_basics()
    @check_privilages()
    async def clear_(self, interaction: discord.Interaction) -> None:      
        try:
            player: Player = cast(Player, interaction.guild.voice_client)
            player.queue.clear()
            await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.green_tick} | Queue has been cleared.",color=color.success))
        except Exception as e:
            logger.error(e)
            await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.red_check} | An error occured!",color=color.danger))

    @app_commands.command(name='replay',description='Replay current song')
    @check_basics()
    @check_privilages()
    async def replay_(self,interaction:discord.Interaction):
        player: Player = cast(Player, interaction.guild.voice_client)
        
        if player.current:
            await player.seek(0)
            if player.paused:
                await player.pause(False)
            await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.green_tick} | Replaying current song!',color=color.success))
        else:
            await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.red_check} | Nothing is currently being played!',color=color.danger))

    @app_commands.command(name="volume",description='Alter volume of the player')
    @app_commands.describe(volume='New volume')
    @check_basics()
    @check_privilages()
    async def volume_(self, interaction: discord.Interaction,volume:float) -> None:  
        if volume<0 or volume>100:
            return await interaction.response.send_message(f'{emoji.red_check} | Volume should be between `0` and `100`',color=color.green,ephemeral=True)
        player: Player = interaction.guild.voice_client
        if 0<=volume<=100:
            await player.set_volume(volume)
            return await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.green_tick} | Volume set to `{volume}` 🔊',color=color.success))

    @app_commands.command(name="seek",description='Seek to a specific position in song')
    @app_commands.describe(position='Duration to seek. `Eg -> 3:14 or 0:16 or 1:23:45`')
    @check_basics()
    @check_privilages()
    async def seek_(self, interaction: discord.Interaction,position: str) -> None:   
        player: Player = cast(Player, interaction.guild.voice_client) 

        if player.playing:
            try:
                secs = 0 if to_seconds(position)<0 else to_seconds(position)
                if secs*1000> player.current.length:
                    return await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.red_check} | Given postion is greater than song duration!",color=color.red))
            except:
                return await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.red_check} | Please use proper timestamp. `Eg -> 3:14 or 0:16 or 1:23:45`',color=color.danger))

            await player.seek(secs*1000)
            await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.green_tick} | Seeked!',color=color.green))


    @app_commands.command(name="move",description='Move a song in the queue to new position')
    @app_commands.describe(track='Index of the track in the queue you want to move',position='The new postion of the track')
    @app_commands.autocomplete(track=track_autocomplete)
    @check_basics()
    @check_privilages()
    async def move_(self,interaction:discord.Interaction,track:int,position:int): # track contains the index(int)
        player: Player = cast(Player, interaction.guild.voice_client)

        if player.queue.is_empty:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.red_check} | Queue is empty',color=color.danger))

        total = player.queue.__len__()
        if position>total or position<=0:
            pos = track if track>total or track<=0 else position
            return await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.red_check} | No such index - {pos}',color=color.danger),ephemeral=True)
        
        song:wavelink.Playable = player.queue.get_at(track)
        player.queue.put_at(position-1,song)
        return await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.green_tick} | Track at postion `{track+1}` moved to positon `{position}`',color=color.success))

  
    @app_commands.command(name="swap",description='Swap the position between two tracks in queue')
    @app_commands.autocomplete(first=track_autocomplete,second=track_autocomplete)
    @app_commands.describe(first='Index of the first track',second='Index of the track you want to swap with')
    @check_basics()
    @check_privilages()
    async def swap_(self,interaction:discord.Interaction,first:int,second:int):
        # first and second contains values set in autocomplete
        player: Player = cast(Player, interaction.guild.voice_client)
        if player.queue.is_empty:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.red_check} | Queue is already empty!",color=color.danger))
        
        try:
            player.queue.swap(first,second)
            return await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.green_tick} | Swapped successfully!",color=color.green))
        except:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.red_check} | Specified index does not exist!",color=color.danger))

    # @app_commands.command(name="previous",description='Play previous song')
    # @check_basics()
    # @check_privilages()
    # async def prev_(self, interaction: Interaction) -> None:
    #     try:
    #         player: Player = cast(Player, interaction.guild.voice_client)
    #         if player.queue.history.is_empty:
    #             return await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.red_check} | Queue is already empty!",color=color.danger))
    #         if player.current:
    #             t = player.queue.history._items.pop()
    #             print('f',t.title)
    #             player.queue.put_at(0,t)
    #         prev = player.queue.history._items.pop() ;print('p',prev.title)
    #         await player.play(prev)
    #         return await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.green_tick} | Playing previous track `{prev.title}`",color=color.green))

    #     except Exception as e:
    #         print(e)
    #         return await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.red_check} | An error ocuured!",color=color.danger))

    @app_commands.command(name='reverse-queue',description='Reverse the order of tracks in the queue')
    @check_basics()
    @check_privilages()
    async def reverse_slash(self,interaction:Interaction):
        player: Player = cast(Player, interaction.guild.voice_client)
        if player.queue.is_empty:
            return await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.red_check} | Queue is already empty!",color=color.danger))

        player.queue._items.reverse()  
        return await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.green_tick} | Queue has been reversed",color=color.success))

    @app_commands.command(name="autoplay",description='Toggle autoplay mode which automatically finds another song related to current song')
    @is_voted()
    @check_basics()
    @check_privilages()
    async def autoplay_(self,interaction:discord.Interaction): # TODO make it voting or premium
        player: Player = cast(Player, interaction.guild.voice_client)
        mode:wavelink.AutoPlayMode = player.autoplay
        if mode == wavelink.AutoPlayMode.enabled:
            player.autoplay = wavelink.AutoPlayMode.disabled
            return await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.red_check} | AutoPlay `Dislabled`!',color=color.danger))
        else:
            player.autoplay = wavelink.AutoPlayMode.enabled
            await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.green_tick} | AutoPlay `Enabled`!',color=color.green))

    @app_commands.command(name="loop",description='Set a loop mode')
    @app_commands.describe(mode='Choose a loop mode')
    @app_commands.choices(mode=[
        app_commands.Choice(name='off', value=0),
        app_commands.Choice(name='current', value=1),
        app_commands.Choice(name='queue', value=2)                  
    ])     
    @check_basics()
    @check_privilages()
    async def loop_(self, interaction: discord.Interaction,mode:app_commands.Choice[int]) -> None:     
        player: Player = cast(Player, interaction.guild.voice_client)
        if mode.value==0:
            player.queue.mode = wavelink.QueueMode.normal
            player.autoplay = wavelink.AutoPlayMode.disabled
            await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.green_tick} | Looping set to `Disabled`',color=discord.Color.random()))  
        elif mode.value==1:
            player.queue.mode = wavelink.QueueMode.loop
            player.autoplay = wavelink.AutoPlayMode.partial
            await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.green_tick} | Looping set to `Current Track`',color=discord.Color.random()))         
        elif mode.value==2:
            player.queue.mode = wavelink.QueueMode.loop_all
            player.autoplay = wavelink.AutoPlayMode.partial
            await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.green_tick} | Looping set to `Queue`',color=discord.Color.random())) 
 #===============================================================================================     
  
    filters = app_commands.Group(name="filters",description='Filter commands')

    @filters.command(name="set",description='Apply song filters')
    @app_commands.describe(mode='Choose a filter')
    @app_commands.choices(mode=[
        app_commands.Choice(name='Normal', value=1),
        app_commands.Choice(name='Nightcore', value=2),
        app_commands.Choice(name='Boost', value=3),
        app_commands.Choice(name='Piano', value=4),   
        app_commands.Choice(name='Metal', value=5),   
        app_commands.Choice(name='8d', value=6),                                        
        app_commands.Choice(name='Karoke', value=7),       
        app_commands.Choice(name='Tremolo', value=8),  
        app_commands.Choice(name='Vibrato', value=9),           
        app_commands.Choice(name='Lowpass', value=10) , 
        #app_commands.Choice(name='Lowpass', value=11),                          
    ])    
    @check_basics()
    @check_privilages()
    @is_voted()
    async def filter_set(self, interaction: Interaction,mode:app_commands.Choice[int]) -> None:
        player: Player = cast(Player, interaction.guild.voice_client)
        _filters: wavelink.Filters = player.filters

        async def set_filter(filters):
            try:
                await player.set_filters(filters,seek=True)
                await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.green_tick} | Applyting {mode.name} filter...Please wait.',color=color.green))
            except Exception as e:
                logger.error(e)
                await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.red_check} | An error occured",color=color.red))
            

        if mode.value==1: # Normal
            _filters.reset()
            await set_filter(_filters)
        elif mode.value==2: #Nightcore
            _filters.timescale.set(speed=1.10, pitch=1.2, rate=1.10)
            await set_filter(_filters)

        elif mode.value==3: #Boost ############
            
            _filters.equalizer.set(bands=[
                    {"band": 0, "gain": 0.0},  # Sub-bass
                    {"band": 1, "gain": 0.0},  # Low Bass
                    {"band": 2, "gain": 1.0},  # Boost this band for more bass
                    {"band": 3, "gain": 0.5}, 
                    {"band": 4, "gain": 0.3}, 
                    {"band": 5, "gain": 0.0}, 
                    {"band": 6, "gain": 0.0}, 
                    {"band": 7, "gain": 0.0}, 
                    {"band": 8, "gain": 0.0}, 
                    {"band": 9, "gain": 0.0}, 
                    {"band": 10, "gain": 0.0}, 
                    {"band": 11, "gain": 0.0}, 
                    {"band": 12, "gain": 0.0}, 
                    {"band": 13, "gain": 0.0}, 
                    {"band": 14, "gain": 0.0}, 
                ])
            await set_filter(_filters)

        elif mode.value==4:  # Piano  ##########
            _filters.equalizer.set(bands=[
                    {"band": 0, "gain": 0.0},   # 20 Hz
                    {"band": 1, "gain": 0.0},   # 40 Hz
                    {"band": 2, "gain": 0.5},   # 80 Hz (boost for lower piano frequencies)
                    {"band": 3, "gain": 0.5},   # 160 Hz (boost for lower piano frequencies)
                    {"band": 4, "gain": 0.5},   # 320 Hz (boost for lower piano frequencies)
                    {"band": 5, "gain": 0.0},   # 640 Hz
                    {"band": 6, "gain": 0.0},   # 1.2 kHz
                    {"band": 7, "gain": 0.0},   # 2.5 kHz
                    {"band": 8, "gain": 0.0},   # 5 kHz
                    {"band": 9, "gain": 0.0},   # 10 kHz
                    {"band": 10, "gain": 0.0},  # 20 kHz
                    {"band": 11, "gain": 0.0},  # 40 kHz
                    {"band": 12, "gain": 0.0},  # 80 kHz
                    {"band": 13, "gain": 0.0},  # 160 kHz
                    {"band": 14, "gain": 0.0},  # 320 kHz
                ])
            await set_filter(_filters)


        elif mode.value==5:  # Metal #############
            _filters.equalizer.set(bands=[
                        {"band": 0, "gain": 0.0},   # 20 Hz (sub-bass)
                        {"band": 1, "gain": 0.0},   # 40 Hz (bass)
                        {"band": 2, "gain": 0.5},   # 80 Hz (lower bass)
                        {"band": 3, "gain": 0.5},   # 160 Hz (lower midrange)
                        {"band": 4, "gain": 0.5},   # 320 Hz (midrange)
                        {"band": 5, "gain": 0.0},   # 640 Hz
                        {"band": 6, "gain": 0.0},   # 1.2 kHz (upper midrange)
                        {"band": 7, "gain": 0.5},   # 2.5 kHz (presence)
                        {"band": 8, "gain": 0.5},   # 5 kHz (brilliance)
                        {"band": 9, "gain": 0.0},   # 10 kHz
                        {"band": 10, "gain": 0.0},  # 20 kHz
                        {"band": 11, "gain": 0.0},  # 40 kHz
                        {"band": 12, "gain": 0.0},  # 80 kHz
                        {"band": 13, "gain": 0.0},  # 160 kHz
                        {"band": 14, "gain": 0.0},  # 320 kHz
                    ])
            await set_filter(_filters)

        elif mode.value==6:  # 8d   ###########
            equalizer=[
                    {"band": 0, "gain": 0.0},   # 20 Hz
                    {"band": 1, "gain": 0.0},   # 40 Hz
                    {"band": 2, "gain": 0.0},   # 80 Hz
                    {"band": 3, "gain": 0.0},   # 160 Hz
                    {"band": 4, "gain": 0.5},   # 320 Hz (boost midrange)
                    {"band": 5, "gain": 0.0},   # 640 Hz
                    {"band": 6, "gain": 0.0},   # 1.2 kHz
                    {"band": 7, "gain": 0.0},   # 2.5 kHz
                    {"band": 8, "gain": 0.0},   # 5 kHz
                    {"band": 9, "gain": 0.0},   # 10 kHz
                    {"band": 10, "gain": 0.0},  # 20 kHz
                    {"band": 11, "gain": 0.0},  # 40 kHz
                    {"band": 12, "gain": 0.0},  # 80 kHz
                    {"band": 13, "gain": 0.0},  # 160 kHz
                    {"band": 14, "gain": 0.0},  # 320 kHz
                ]

            _filters.equalizer.set(bands=equalizer)
            _filters.channel_mix.set(left_to_left=0,left_to_right=1,right_to_left=1,right_to_right=0)
            #_filters.rotation.set(rotation_hz=0.1)  # Adjust the frequency of rotation
            await set_filter(_filters)

        elif mode.value==7:  # Karoke

            _filters.karaoke.set(
                level=1.0,
                mono_level=0.0,
                filter_band=600.0,  # Target higher vocal frequencies
                filter_width=100.0
            )
            await set_filter(_filters)

        elif mode.value==8: #tremolo
            _filters.tremolo.set(
                frequency=5.0,  # Frequency of the tremolo effect (in Hz)
                depth=0.6      # Depth of the tremolo effect (0.0 to 1.0)
            )
            await set_filter(_filters)
        elif mode.value==9: # Vibrato
            _filters.vibrato.set(
                frequency=5.0,  # Frequency of the vibrato effect (in Hz)
                depth=0.5       # Depth of the vibrato effect (0.0 to 1.0)
            )
            await set_filter(_filters)
        elif mode.value==10: # Lowpass
            _filters.low_pass.set(
                smoothing=0.5  # Smoothing factor (0.0 to 1.0, where 1.0 disables the filter)
            )
            await set_filter(_filters)
        elif mode.value==11:
            ...# Earrape 



    @app_commands.command(name="switchdj",description="Switch the current DJ")
    @app_commands.describe(member="New member to be DJ") 
    @check_basics()
    async def switchDJ_(self, interaction: Interaction,member:discord.Member) -> None:
        player: Player = cast(Player, interaction.guild.voice_client)

        if member.bot:
            return await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.bruh} | Bots can\'t be given this position',color=color.red))

        if interaction.user.guild_permissions.administrator or player.dj == interaction.user:
            old:discord.Member = player.dj
            player.dj = member
            await interaction.response.send_message(embed=discord.Embed(description=f"{emoji.green_tick} | DJ switched from {old.mention} to {player.dj.mention}"))
        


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
        return await interaction.followup.send(embed=discord.Embed(description=f'{emoji.green_tick} | DJ role set to {role.mention}'))

    @role_dj.error
    async def role_dj_error(self,interaction:discord.Interaction, error):
        if isinstance(error, discord.app_commands.MissingPermissions):
            return await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.red_check} | {str(error)}',color=color.danger),ephemeral=True)
#
    @dj.command(name='removerole',description='Remove the existing DJ role')
    @app_commands.checks.has_permissions(administrator=True)
    async def removerole_dj(self, interaction: discord.Interaction) -> None:   
        await interaction.response.defer(thinking=True)
        check = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
        if check is None:
            return await interaction.followup.send(embed=discord.Embed(description=f'{emoji.red_check} | No role has been set before',color=color.danger),ephemeral=True)
        await self.bot_db.execute("DELETE FROM djdb where gid=?",interaction.guild_id)
        return await interaction.followup.send(embed=discord.Embed(description=f'{emoji.green_tick} | Existing role <@&{check}> has been removed'))

    @removerole_dj.error
    async def removerole_dj_error(self,interaction:discord.Interaction, error):
        if isinstance(error, discord.app_commands.MissingPermissions):
            return await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.red_check} | {str(error)}',color=color.danger),ephemeral=True)
#
    @dj.command(name='djmode',description='Enable or diable dj mode for your server')
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(mode='Enable or Disable DJ mode')    
    @app_commands.choices(mode=[
        app_commands.Choice(name='Disable', value=0),
        app_commands.Choice(name='Enable', value=1)               
    ])      
    async def djmode(self,interaction:discord.Interaction,mode:app_commands.Choice[int]):
        await interaction.response.defer(thinking=True)
        if mode.value==0:
            await self.bot_db.execute("UPDATE djdb SET mode=0 WHERE gid=?",interaction.guild_id)
            return await interaction.followup.send(embed=discord.Embed(description=f'{emoji.green_tick} | DJ mode has been `Disabled` for this server'))
        elif mode.value==1:
            check = await self.bot_db.fetchone("SELECT roleid FROM djdb WHERE gid=?",interaction.guild_id)
            if check is None:
                return await interaction.followup.send(embed=discord.Embed(description=f'{emoji.red_check} | Please set a dj role using `/dj setrole`',color=color.danger),ephemeral=True)
            else:
                await self.bot_db.execute("UPDATE djdb SET mode=1 WHERE gid=?",interaction.guild_id)
                return await interaction.followup.send(embed=discord.Embed(description=f'{emoji.green_tick} | DJ mode has been `Enabled` for this server'))

    @djmode.error
    async def djmode_error(self,interaction:discord.Interaction, error):
        if isinstance(error, discord.app_commands.MissingPermissions):
            return await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.red_check} | {str(error)}',color=color.danger),ephemeral=True)

#===============================================================================================     
  
    lyrics = app_commands.Group(name="lyrics",description='Lyrics commands')
    # searcg save download. synced and unsynced as button
    
    @lyrics.command(name='search',description='Search for lyrics. If no input provided, will fetch lyrics for current track')
    @is_voted()
    @app_commands.describe(name='Enter track name',artist="Enter artist name")  
    async def lyrics_search(self, interaction: discord.Interaction,name:str=None,artist:str=None) -> None:
        
        player: Player = cast(Player, interaction.guild.voice_client)
        await interaction.response.defer(thinking=True)
        sender = postman(interaction)

        if (not player and not name):
            return await sender(embed=discord.Embed(description=f"{emoji.red_check} | Nothing playing at the moment", color=color.red),ephemeral=True)
        
        if not name:
            name = player.current.title
            artist = player.current.author

        try:
            results = get_lyrics(self.lrclib,name,artist)
        except:
            return sender(embed=discord.Embed(description=f"{emoji.red_check} |  Error! Couldn\'t fetch lyrics",color=color.red))

        if results==[]:
            return await sender(embed=discord.Embed(description=f"{emoji.red_check} | No lyrics found!",color=color.red))
        
        good_results = [result for result in results if result['plainLyrics'] is not None]
        options = [SelectOption(label=result['trackName'], value=i, description= f"by {result['artistName']} ║ {get_duration(int(result['duration']))}")  for i,result in enumerate(good_results) ]
        view = LyricsViewDropdown(interaction,options,good_results)
        await interaction.followup.send(embed=discord.Embed(title=f"Results"),view=view)


          
    @lyrics.command(name='get',description='Get lyrics for current song(synced/unsynced)')
    @is_voted()
    @app_commands.describe(synced="Whether synced lyrics to be shown or not")  
    async def lyrics_search(self, interaction: discord.Interaction,synced:bool=False) -> None:
        player: Player = cast(Player, interaction.guild.voice_client)
        await interaction.response.defer(thinking=True)
        sender = postman(interaction)

        if not player or not player.current:
            return await sender(embed=discord.Embed(description=f"{emoji.red_check} | Nothing playing at the moment", color=color.red),ephemeral=True)
        
        if not hasattr(player.current,"good_results"):
            name = player.current.title
            artist = player.current.author
            try:
                results = get_lyrics(self.lrclib,name,artist)
            except:
                return sender(embed=discord.Embed(description=f"{emoji.red_check} |  Error! Couldn\'t fetch lyrics",color=color.red))

            if results==[]:
                return await sender(embed=discord.Embed(description=f"{emoji.red_check} | No lyrics found!",color=color.red))
            
            plain_results = [result for result in results if result['plainLyrics'] is not None]
            synced_results = [result for result in results if result['syncedLyrics'] is not None]
            player.current.good_results = {"plain":plain_results , "synced":synced_results}
        
        lrc = player.current.good_results

        if not synced:
            if lrc['plain']==[]:
                return await sender(embed=discord.Embed(description=f"{emoji.red_check} | No lyrics found",color=color.red))
            
            if len(lrc['plain'][0]['plainLyrics'])<3000:
                return await interaction.followup.send(embed=discord.Embed(title=lrc['plain'][0]['trackName'],description=lrc['plain'][0]['plainLyrics'],color=discord.Color.random()))
            
            page = 1
            items_per_page = 3000 
            pages = ceil(len(lrc['plain'][0]['plainLyrics']) / items_per_page)
            start = (page - 1) * items_per_page
            end = start + items_per_page
            lyrics = lrc['plain'][0]['plainLyrics'][start:end]
            embed=discord.Embed(title=lrc['plain'][0]['trackName'],description = lyrics,color=color.lava)
            embed=embed.set_footer(text='Viewing page {}/{}'.format(page, pages))
            view = PlainLyricsButtons(interaction,embed.title,lrc['plain'][0]['plainLyrics'],pages)
            await interaction.followup.send(embed=embed,view=view)    
        
        else: # SYNCED PART
            if lrc['synced']==[]:
                return await sender(embed=discord.Embed(description=f"{emoji.red_check} | No lyrics found",color=color.red))
            
            if hasattr(player,'synced_msg'):
                try:
                    await player.synced_msg.delete()
                    player.synced_msg = await interaction.original_response()
                except:pass
            else:
                player.synced_msg = await interaction.original_response()
            
            synced_lrc:str = lrc['synced'][0]['syncedLyrics']
            lyrics_with_timestamps=[]
            for line in synced_lrc.split('\n'):
                timestamp, lyric = line.split(']', 1)
                timestamp = timestamp.strip('[')
                lyric = lyric.strip()
                lyrics_with_timestamps.append((timestamp, lyric))
            #----------------- FUNCTIONS--------------
            def parse_timestamp(timestamp):
                minutes, seconds = map(float, timestamp.split(':'))
                return minutes * 60 + seconds
            
            def format_lyrics(lyrics, current_index):
                prev_lyrics = ""
                if current_index - 2 >= 0:
                    prev_lyrics = f"{lyrics[current_index - 2][1]}\n{lyrics[current_index - 1][1]}"
                elif current_index - 1 >= 0:
                    prev_lyrics = lyrics[current_index - 1][1]

                current_lyric1 = lyrics[current_index][1]
                current_lyric2 = lyrics[current_index + 1][1] if current_index + 1 < len(lyrics) else ""

                next_lyrics = ""
                try:
                    if current_index + 2 < len(lyrics): # Check if next *pair* exists
                        next_lyrics = f"{lyrics[current_index + 2][1]}\n{lyrics[current_index + 3][1] if current_index + 3 < len(lyrics) else ''}" # Inner check!
                    elif current_index + 2 < len(lyrics): #If only one next line exists.
                        next_lyrics = lyrics[current_index + 2][1]
                except:
                    pass

                return f"\n{prev_lyrics}\n**{current_lyric1}\n{current_lyric2}**\n{next_lyrics}\n"



            def find_starting_index(lyrics, player_position):
                for i in range(0, len(lyrics) - 1, 2): # Check pairs
                    timestamp = parse_timestamp(lyrics[i][0]) #Time of the first line in the pair.
                    if player_position < timestamp:
                        return max(i - 2, 0)  # Start from the pair *before* if possible
                return max(len(lyrics) - 2, 0) if len(lyrics) > 0 else 0  # Last pair or 0 if empty


            #-------------------------------
            current_lyrics_index = find_starting_index(lyrics_with_timestamps, player.position / 1000)
            print(f"Starting index: {current_lyrics_index}")

            try:
                await interaction.edit_original_response(embed=discord.Embed(description=format_lyrics(lyrics_with_timestamps, current_lyrics_index), color=color.lava))
            except discord.errors.NotFound:
                pass

            start_time = time.time()
            last_position_check = player.position / 1000 #Keep track of last checked position.

            while current_lyrics_index < len(lyrics_with_timestamps) - 1:
                if time.time() - start_time >= 600:
                    await interaction.delete_original_response()
                    break

                current_time = player.position / 1000

                # Check for seeks: If the player position has changed *significantly*
                if abs(current_time - last_position_check) > 2:  # Adjust '2' (seconds) as needed
                    current_lyrics_index = find_starting_index(lyrics_with_timestamps, current_time)
                    try:
                        await interaction.edit_original_response(embed=discord.Embed(description=format_lyrics(lyrics_with_timestamps, current_lyrics_index), color=color.lava))
                    except discord.errors.NotFound:
                        pass
                    last_position_check = current_time #Update last checked position.
                    #Continue the loop from the new position
                    continue

                try:
                    next_time = parse_timestamp(lyrics_with_timestamps[current_lyrics_index + 2][0])
                except IndexError:
                    try:
                        await interaction.edit_original_response(embed=discord.Embed(description=format_lyrics(lyrics_with_timestamps, current_lyrics_index), color=color.lava))
                    except discord.errors.NotFound:
                        pass
                    break

                if current_time >= next_time:
                    current_lyrics_index += 2
                    try:
                        await interaction.edit_original_response(embed=discord.Embed(description=format_lyrics(lyrics_with_timestamps, current_lyrics_index), color=color.lava))
                    except discord.errors.NotFound:
                        pass

                await asyncio.sleep(0.5)

            try:
                await interaction.edit_original_response(embed=discord.Embed(description=format_lyrics(lyrics_with_timestamps, current_lyrics_index), color=color.lava))
            except discord.errors.NotFound:
                pass


#===============================================================================================  
    playlist = app_commands.Group(name="playlist",description='Playlist commands')

    @playlist.command(name='create',description='Create a new playlist')
    @app_commands.describe(name='Enter track name')  
    async def playlist_create(self, interaction: discord.Interaction,name:str=None) -> None:
        ...

#===============================================================================================  

    @app_commands.command(name='247',description='Toggle 24/7 mode for your server')
    async def tfs_(self,interaction:discord.Interaction):  
        await interaction.response.defer(thinking=True)
        if interaction.user.guild_permissions.administrator:
            check = await self.bot_db.fetchall("SELECT * FROM tfs WHERE gid=?",interaction.guild_id)
            if not check:
                if interaction.user.voice is not None:
                    await self.bot_db.execute("INSERT INTO tfs VALUES(?,?)",interaction.guild_id,interaction.user.voice.channel.id)
                    try:
                        player:Player = await interaction.user.voice.channel.connect(cls=Player,self_deaf=True)
                        player.chat = interaction.channel
                        player.dj = interaction.user
                    except:pass
                else:
                    await self.bot_db.execute("INSERT INTO tfs(GID) VALUES(?)",interaction.guild_id)
                embed=discord.Embed(title='24/7 Mode',description = f'{emoji.green_tick} | 24/7 has been `enabled` for **{interaction.guild.name}**',color=color.green)
                if interaction.guild.icon is not None: embed.set_thumbnail(url=interaction.guild.icon.url)    
                return await interaction.followup.send(embed=embed)
            else:
                await self.bot_db.execute("DELETE FROM tfs WHERE gid=?",interaction.guild_id)   
                embed=discord.Embed(title='24/7 Mode',description = f'{emoji.red_check} | 24/7 has been `disbaled` for **{interaction.guild.name}**',color=color.danger)
                if interaction.guild.voice_client:
                    await interaction.guild.voice_client.disconnect()
                if interaction.guild.icon is not None:embed.set_thumbnail(url=interaction.guild.icon.url)                  
                return await interaction.followup.send(embed=embed)
        else:
            await interaction.followup.send(embed=discord.Embed(description=f'{emoji.red_check} | You do not have required permissions',color=color.danger),ephemeral=True)

#===============================================================================================  








async def setup(bot):
    await bot.add_cog(Music(bot))


