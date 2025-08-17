import discord
import wavelink
from discord.ui import View,button,Button,Select
from discord import Interaction,SelectOption
from .player import Player
from .util import progress,get_duration,create_embed
from config import emoji,color
from typing import cast
from math import ceil
from db import Database


class NowPlayingButtons(View):

    def __init__(self,user_id:int):
        super().__init__()
        self.user_id = user_id

    async def interaction_check(self, interaction:Interaction):
        if interaction.user.voice is None or not interaction.guild.voice_client or interaction.user.voice.channel != interaction.guild.voice_client.channel:
            return await interaction.response.send_message('You cannot perform this command',ephemeral=True)
        db:Database = interaction.client.db
        check = (await db.fetchall("SELECT roleid,mode FROM djdb WHERE gid=?",interaction.guild_id))[0]  #(1013481738216943737, 0)
        djrole,mode = check
        if mode and not djrole in [r.id for r in interaction.user.roles]:  # if djrole is not in list of roles of current user
            return await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.red_check} | DJ mode is `Enabled`. You need to have Admin permissions or <@&{djrole}> to perform this action.',color=discord.Color.red()),ephemeral=True)
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.red_check} | This is only for <@{self.user_id}>'),ephemeral=True)
            return False
        return True

    @button(label = 'Backward(10s)',style=discord.ButtonStyle.primary,custom_id='backward')
    async def button_backward(self,interaction:Interaction,button:Button):
        player: Player = cast(Player, interaction.guild.voice_client)
        pos:float = player.position/1000 
        track = player.current
        pos = 0 if pos-10<0 else int(pos-10) 

        position= 'Live' if track.is_stream else get_duration(int(pos)) 
        duration = 'Live' if track.is_stream else get_duration(int(track.length/1000))
    
        embed = interaction.message.embeds[0]
        embed.description = f"{track.title} \n\n**{position}** {progress(pos,track.length/1000)} **{duration}**"
        await player.seek(pos*1000)
        await interaction.response.edit_message(embed=embed)

    @button(label = 'Forward(10s)',style=discord.ButtonStyle.primary,custom_id='forward')
    async def button_forward(self,interaction:Interaction,button:Button):
        player: Player = cast(Player, interaction.guild.voice_client)
        pos:float = player.position/1000 # converting to seconds
        track = player.current
        total_length = track.length/1000
        pos = int(total_length) if pos+10>total_length else int(pos+10) 

        position= 'Live' if track.is_stream else get_duration(int(pos)) 
        duration = 'Live' if track.is_stream else get_duration(int(track.length/1000))
    
        embed = interaction.message.embeds[0]
        embed.description = f"{track.title} \n\n**{position}** {progress(pos,track.length/1000)} **{duration}**"
        await player.seek(pos*1000)  # converting to milli seconds
        await interaction.response.edit_message(embed=embed)
    
    #TODO lyrics

class QueueViewButtons(View):
    def __init__(self,interaction:Interaction,player:Player):
        super().__init__(timeout=60)
        self.interaction=interaction
        self.player = player
        self.page = 1
        self.item_count = player.queue.count
        self.items_per_page = 10
    
    async def update(self,interaction:Interaction,songs:str,page:int,pages:int):
        embed=discord.Embed(title=f'Queue {self.item_count} songs',description = songs,color=color.lava)
        embed=embed.set_footer(text=f'Viewing page {page}/{pages}')
        await interaction.response.edit_message(embed=embed)
        
    @discord.ui.button(label = 'First',style=discord.ButtonStyle.primary,custom_id='first',emoji=emoji.first)
    async def button_first(self,interaction:discord.Interaction,button):
        self.page = 1
        pages = ceil(self.item_count / self.items_per_page)
        start = (self.page - 1) * self.items_per_page
        end = start + self.items_per_page
        if self.page>pages or self.page<=0:
            await interaction.response.defer()
        else:  
            songs='```ml\n'
            for no,track in enumerate(self.player.queue._items[start:end],start=1):
                songs+=f'{no}. {track.title} \n\n'
            songs+='```'
            await self.update(interaction,songs,self.page,pages)

    @discord.ui.button(label = 'Previous',style=discord.ButtonStyle.primary,custom_id='prev',emoji=emoji.prev)
    async def button_prev(self,interaction:discord.Interaction,button):
        self.page -= 1
        pages = ceil(self.item_count / self.items_per_page)
        if self.page<=0:
            self.page=pages                    
        start = (self.page - 1) * self.items_per_page
        end = start + self.items_per_page                          
        songs='```ml\n'
        for no,track in enumerate(self.player.queue._items[start:end],start=1):
            songs+=f'{no+(self.page-1)*10}. {track.title} \n\n'
        songs+='```'
        await self.update(interaction,songs,self.page,pages)

    @discord.ui.button(label = 'Clear',style=discord.ButtonStyle.red,custom_id='clear',emoji='🗑')
    async def button_clear(self,interaction:discord.Interaction,button):
        self.player.queue.clear()
        await interaction.response.edit_message(embed=discord.Embed(description=f'🟩 | Queue cleared',color=discord.Color.random()),view=None)

    @discord.ui.button(label = 'Next',style=discord.ButtonStyle.primary,custom_id='next',emoji=emoji.next_)
    async def button_next(self,interaction:discord.Interaction,button):
        self.page += 1
        pages = ceil(self.item_count / self.items_per_page)
        if self.page>pages:
            self.page = 1                    
        start = (self.page - 1) * self.items_per_page
        end = start + self.items_per_page
        songs='```ml\n'
        for no,track in enumerate(self.player.queue._items[start:end],start=1):
            songs+=f'{no+(self.page-1)*10}. {track.title} \n\n'
        songs+='```'
        await self.update(interaction,songs,self.page,pages)

    @discord.ui.button(label = 'Last',style=discord.ButtonStyle.primary,custom_id='last',emoji=emoji.last)
    async def button_last(self,interaction:discord.Interaction,button):
        pages = ceil(self.item_count / self.items_per_page)
        self.page = pages
        start = (self.page - 1) * self.items_per_page
        end = start + self.items_per_page
        if self.page>pages or self.page<=0:
            await interaction.response.defer()
        else:  
            songs='```ml\n'
            for no,track in enumerate(self.player.queue._items[start:end],start=1):
                songs+=f'{no+(self.page-1)*10}. {track.title} \n\n'
            songs+='```'
            await self.update(interaction,songs,self.page,pages)

    async def on_timeout(self):
        if self.item_count <10:return
        for btn in self.children:
            btn.disabled = True     
        try:   
            await self.interaction.edit_original_response(view=self)
        except:pass



class SearchViewDropdown(View):

    class SearchDropDown(Select):
        def __init__(self,interaction:Interaction,options:list[SelectOption] ,player:Player,tracks:list[wavelink.Playable]|wavelink.Playlist):
            super().__init__(placeholder='Choose your songs...', min_values=1, max_values=len(options) if len(options)<25 else 25, options=options)    
            self.player = player
            self.interaction = interaction
            self.tracks = tracks

        async def callback(self, interaction: Interaction):
            await interaction.response.defer(thinking = True)
            selected_tracks = [self.tracks[int(index)] for index in self.values]
            if not self.player.playing:
                first_track = selected_tracks.pop(0)
                embed = create_embed('Now Playing',first_track)
                await self.player.play(first_track)
                await interaction.followup.send(embed=embed)
                
            added: int = await self.player.queue.put_wait(selected_tracks,atomic=False)
            if added >0:
                await interaction.followup.send(embed=discord.Embed(description=f"Queued {added} track{'s' if added>1 else ''}",color=discord.Color.random()))
            
            try:
                await self.interaction.delete_original_response()
            except:...

    def __init__(self, interaction:Interaction,options:list[SelectOption],tracks:list[wavelink.Playable]|wavelink.Playlist):
        super().__init__(timeout=120)
        self.interaction = interaction
        self.add_item(self.SearchDropDown(interaction,options,interaction.guild.voice_client,tracks))

    async def interaction_check(self, interaction:Interaction):
        if interaction.user.voice is None or not interaction.guild.voice_client or interaction.user.voice.channel != interaction.guild.voice_client.channel:
            return await interaction.response.send_message('You cannot perform this command',ephemeral=True)
        db:Database = interaction.client.db
        check = (await db.fetchall("SELECT roleid,mode FROM djdb WHERE gid=?",interaction.guild_id))[0]  #(1013481738216943737, 0)
        djrole,mode = check
        if mode and not djrole in [r.id for r in interaction.user.roles]:  # if djrole is not in list of roles of current user
            return await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.red_check} | DJ mode is `Enabled`. You need to have Admin permissions or <@&{djrole}> to perform this action.',color=discord.Color.red()),ephemeral=True)
        if interaction.user.id != self.interaction.user.id:
            await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.red_check} | This is only for <@{self.interaction.user.id}>'),ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        try:
            await self.interaction.delete_original_message()
        except:
            pass


class PlainLyricsButtons(View):
    def __init__(self,interaction:Interaction,title:str,lyrics:str,total_pages:int):
        super().__init__(timeout=None)
        self.interaction=interaction
        self.page = 1
        self.pages=total_pages
        self.title=title
        self.lyrics = lyrics
        self.item_count = len(lyrics)
        self.items_per_page = 3000

    async def update_embed(self,interaction:Interaction,title,lyrics,page,pages):
        embed=discord.Embed(title=title,description = lyrics,color=color.lava)
        embed=embed.set_footer(text='Viewing page {}/{}'.format(page, pages))
        await interaction.response.edit_message(embed=embed)           
    
    @button(style=discord.ButtonStyle.primary,custom_id='first',emoji= emoji.first)
    async def button_first(self,interaction:discord.Interaction,button):
        self.page = 1
        pages = self.pages
        start = (self.page - 1) * self.items_per_page
        end = start + self.items_per_page
        if self.page>pages or self.page<=0:
            await interaction.response.defer(ephemeral=True)
        else:  
            lyrics=self.lyrics[start:end]
            await self.update_embed(interaction,self.title,lyrics,self.page,pages)

    @button(style=discord.ButtonStyle.primary,custom_id='prev',emoji= emoji.prev)
    async def button_prev(self,interaction:discord.Interaction,button):
        self.page -= 1
        pages = self.pages
        if self.page<=0:
            self.page=pages                    
        start = (self.page - 1) * self.items_per_page
        end = start + self.items_per_page                          
        lyrics=self.lyrics[start:end]
        await self.update_embed(interaction,self.title,lyrics,self.page,pages)

    @button(style=discord.ButtonStyle.red,custom_id='stop',emoji= '🗑')
    async def button_stop(self,interaction:discord.Interaction,button):
        await interaction.message.delete()

    @button(style=discord.ButtonStyle.primary,custom_id='next',emoji= emoji.next_)
    async def button_next(self,interaction:discord.Interaction,button):
        self.page += 1 
        pages = self.pages
        if self.page>pages:
            self.page = 1                      
        start = (self.page - 1) * self.items_per_page
        end = start + self.items_per_page                          
        lyrics=self.lyrics[start:end]
        await self.update_embed(interaction,self.title,lyrics,self.page,pages)

    @button(style=discord.ButtonStyle.primary,custom_id='last',emoji= emoji.last)
    async def button_last(self,interaction:discord.Interaction,button):
        pages = self.pages
        self.page = pages
        start = (self.page - 1) * self.items_per_page
        end = start + self.items_per_page
        if self.page>pages or self.page<=0:
            await interaction.response.defer(ephemeral=True)
        else:  
            lyrics=self.lyrics[start:end]
            await self.update_embed(interaction,self.title,lyrics,self.page,pages)


class LyricsViewDropdown(View):

    class LyricsDropDown(Select):
        def __init__(self,interaction:Interaction,options:list[SelectOption], lrcdata:list[dict]):
            super().__init__(placeholder='Choose your lyrics...', min_values=1, max_values=1, options=options)    
            self.lrcdata = lrcdata
            self.interaction = interaction

        async def callback(self, interaction: Interaction):
            await interaction.response.defer(thinking = True)
            selected_lrc = self.lrcdata[int(self.values[0])]  # self.values[0] is the index
            if len(selected_lrc['plainLyrics'])<3000:
                return await interaction.followup.send(embed=discord.Embed(title=selected_lrc['trackName'],description=selected_lrc['plainLyrics'],color=discord.Color.random()))
            
            page = 1
            items_per_page = 3000 
            pages = ceil(len(selected_lrc['plainLyrics']) / items_per_page)
            start = (page - 1) * items_per_page
            end = start + items_per_page
            lyrics = selected_lrc['plainLyrics'][start:end]
            embed=discord.Embed(title=selected_lrc['trackName'],description = lyrics,color=color.lava)
            embed=embed.set_footer(text='Viewing page {}/{}'.format(page, pages))
            view = PlainLyricsButtons(interaction,embed.title,selected_lrc['plainLyrics'],pages)
            await interaction.followup.send(embed=embed,view=view)  

            try:
                await self.interaction.delete_original_response()
            except:...

    def __init__(self, interaction:Interaction,options:list[SelectOption], lrcdata:list[dict]):
        super().__init__(timeout=120)
        self.interaction = interaction
        self.add_item(self.LyricsDropDown(interaction,options,lrcdata))

    async def interaction_check(self, interaction:Interaction):
        if not interaction.user == self.interaction.user:
            await interaction.response.send_message(embed=discord.Embed(description=f'{emoji.red_check} | This is only for <@{self.interaction.user.id}>'),ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        try:
            await self.interaction.delete_original_message()
        except:
            pass


class SyncedLyrics(View):

    def __init__(self, interaction:Interaction):
        super().__init__(timeout=None)
        self.interaction = interaction
        self.add_item(NowPlayingButtons(interaction.user.id))
