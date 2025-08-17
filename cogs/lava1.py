from discord.ext import commands

import discord
from discord import app_commands, Interaction
from utils.buttons import Player
from discord.ui import View
import yt_dlp

options = {
    'format': 'bestaudio/best',
    'quiet': True,
    'extract_flat': True
}

class music_ctx_ping(commands.Cog):

    def __init__(self, bot: commands.Bot):
        self.bot:commands.Bot = bot

    @commands.command('join',description='Join a voice channel')
    async def join(self,ctx):
        ...     

    @commands.command('play',aliases=['p'],description='Play a song based on query')
    async def play(self, ctx: commands.Context):
        ...

    @commands.command(name='search',description='Search a query and chose the track among them')
    async def search(self, ctx: commands.Context):
        ...

    @commands.command('disconnect',aliases=['die','dc','leave'],description='Disconnect from voice channel')
    async def dc(self,ctx):
        ...

    @commands.command(name='remove',aliases=['rem','del'],description='Remove a track from the queue')
    async def remove(self, ctx: commands.Context): 
        ...

    @commands.command(name='skipto',aliases=['jump','jumpto'],description='Jump to a particular song in queue')
    async def jump(self, ctx: commands.Context):
        ...

    @commands.command('shuffle',description='Shuffle the queue')
    async def shuffle(self,ctx):
        ...

    @commands.command('nowplaying',aliases=['np','now'],description='Shows the information of the current song')
    async def np(self,ctx):
        ...

    @commands.command('clear',description='Empty the current queue')
    async def clear(self,ctx:commands.Context):
        ...

    @commands.command('stop',description='Stop the current audio player')
    async def stop(self,ctx:commands.Context):
        ...

    @commands.command('pause',description='Pause the audio player')
    async def pause(self, ctx: commands.Context):
        ...
  
    @commands.command('resume',aliases=['res'],description='Resume audio playback')
    async def resume(self, ctx: commands.Context): 
        ...
  
    @commands.command('loop',description='Set a loop mode')
    async def _loop(self, ctx: commands.Context): 
        ...
             
    @commands.command('skip',description='Skip the current track')
    async def skip(self,ctx):
        ...

    @commands.command('queue',aliases=['q'],description='Displays the current queue')
    async def q(self,ctx):
        ...

    @commands.command('seek',description='Seek to a specific positon in the current song')
    async def seek(self,ctx:commands.Context): 
         ...
 
    @commands.group('filter',invoke_without_command=True,description='Set a filter for the playing audio')
    async def _filter(self,ctx):
        ...

    @commands.command('lyrics',aliases=["ly"],description='Display lyrics of the current song or a query')
    async def lyrics(self,ctx:commands.Context):
        ...

    @commands.command('lyricsdownload',description='Get the lyrics as a plane text file')
    async def lyricsdownload_cmd(self,ctx:commands.Context):
        ...

    @commands.command('volume',aliases=['vol'],description='Set a volume for audio player. range between 0 and 100')
    async def volume(self, ctx: commands.Context):
        ...
 
    @commands.command(name='artistsongs',aliases=['as','artist'],description='Displays the top 20 songs of an artist')
    async def artist(self,ctx):
        ...

    @commands.command('autoplay',description='Toggle autoplay mode which automatically finds another song related to current song')
    async def autoplay_cmd(self,ctx):
        ...

    @commands.command('replay',aliases=['startover'],description='Start the current song again from beginning')
    async def replay(self,ctx):
        ...

    @commands.command('247',description='Toggle 24/7 mode for your server')
    async def _247(self,ctx:commands.Context):
        ...

    @commands.command(name='live',aliases=['stream'],description='Play youtube streams using their link')
    async def live(self, ctx: commands.Context): #): #, *, link:str):
        ...

    @commands.command('save',description='Save current song to your dm')
    async def save(self,ctx:commands.Context):
        ...

    # @app_commands.command(name='related-tracks')
    # async def related(self,interaction:Interaction):
    #     if not interaction.guild.voice_client:
    #         return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Not Connected to any voice channel',color=discord.Color.red()),ephemeral=True)
    #     if interaction.user.voice is None:
    #         return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are not in any voice channel!',color=discord.Color.red()),ephemeral=True)
    #     if interaction.user.voice.channel.id !=interaction.guild.voice_client.channel.id:
    #         return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | You are connected to a different voice channel!',color=discord.Color.red()))

    #     vc:Player = interaction.guild.voice_client
    #     if vc.source is None:return 
    #     vid = vc.source.identifier
    #     url = f'https://www.youtube.com/watch?v={vid}&list=RD{vid}' 
    #     try:
    #         with yt_dlp.YoutubeDL(options) as ydl:
    #             result = ydl.extract_info(url, download=False)
    #             if result is None:return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Couldn\'t find tracks',color=discord.Color.red()))
    #             data = result.get("entries")[1::]
    #             soptions = [discord.SelectOption(label = song.get("title")[:100], value=song.get("url"), description= f'by {song.get("uploader")} ║ {int(song.get("duration"))}')  for song in data ]
    #             view = View()
    #             view.add_item(self.relatedDropdown(soptions))
    #             a = await interaction.response.send_message("Related tracks...",view=view)
    #             print(a)
    #     except Exception as e :
    #        print(e)
    #        return await interaction.response.send_message(embed=discord.Embed(description=f'{self.red_check} | Couldn\'t find tracks',color=discord.Color.red()))




async def setup(bot):
    await bot.add_cog(music_ctx_ping(bot))
