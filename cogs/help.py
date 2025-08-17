import discord
from discord.ext import commands
from discord import app_commands
from discord.ui import Button,View


#=========================================
class MyHelp(commands.MinimalHelpCommand):
    async def send_pages(self):
        destination = self.get_destination()
        for page in self.paginator.pages:
            emby = discord.Embed(title='__HELP MENU__',description=page)
            await destination.send(embed=emby)
#=========================================
class help(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.info = '<:info:964824278149238785>'

        guild = bot.get_guild(865459468665487381)
        self.emoji_right= discord.utils.get(guild.emojis,name='rightanimated')
        
        self.help_message = """
***__UTILITY__ [3]***  
**`help`** | **`ping`** | **`artist`** 

***__MUSIC__ [29]***
**`join`** | **`play`** | **`queue`** | **`skip`** | **`remove`** | **`nowplaying`** | **`autoplay`** | **`sort`** | **`reverse-queue`** |  **`move`** | **`skipto`** | **`live`** | **`stop`** | **`seek`** |**`swap`** | **`lyrics`** | **`lyricsdownload`** | **`volume`** |  **`filter`** | **`pause`** | **`replay`** | **`resume`** | **`save`** | **`shuffle`** | **`loop`** | **`clear`** | **`search`** | **`disconnect`** | **`related-tracks`** |

***__FILTERS__ [12]*** 
**`Speed`** | **`Earrape`** | **`Boost`** | **`Piano`** | **`Metal`** | **`Normal`** | **`Nightcore`** | **`8d`** | **`Karoke`** | **`Tremolo`** | **`Vibrato`** | **`Lowpass`** |

***__SETTINGS__ [5]*** 
 **`247`** | **`dj`** | **`clear-data`** | **`announce`** | **`buttons`** |

***__MISCELLANEOUS__ [2]***
**`support`** | **`vote`** |
"""

    @app_commands.command(name="help",description='Shows the list of all available commands')
    async def help_slash(self, interaction: discord.Interaction) -> None:
        support = Button(label='Support',url='https://discord.gg/FDhd5CXTmJ', emoji='<:support:966372388654690354>')
        fam = Button(label='Our family',url='https://discord.gg/DFBZcaWtmm',emoji='👪')
        addbot = Button(label='Invite Bot',url='https://discord.com/api/oauth2/authorize?client_id=938634468653170738&permissions=8&scope=bot%20applications.commands',emoji='<:invite:966372015663620147>')

        view= View(timeout=None)
        view.add_item(addbot)
        view.add_item(support)
        view.add_item(fam)        
        embed=discord.Embed(title=f'Help Menu',description=self.help_message, color=discord.Color.random())
        return await interaction.response.send_message(embed=embed,view=view)  
#=============================================================================================================

async def setup(bot):
    await bot.add_cog(help(bot))