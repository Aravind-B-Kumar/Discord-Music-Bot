import os
import discord
from discord.ext import commands,tasks

import sys, time, io, contextlib, textwrap, asyncio
from traceback import format_exception
from utils import clean_code, paginator, get_duration , createDB
import sys
from config import lava,lavalink,emoji
from discord.ui import Button,View
from db import Database
from wavelink import Pool, Node
import logging

start_time = time.time()

if sys.platform=='linux':
    import uvloop
    asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())


discord.utils.setup_logging(level=logging.INFO)
bot = commands.Bot(
    command_prefix=commands.when_mentioned_or(lava.prefix),        
    strip_after_prefix=True,
    owner_ids=lava.owner_ids,
    case_insensitive=True,
    intents=lava.intents,
    help_command = None,
    chunk_guilds_at_startup=True,
)

bot.db = Database()

@tasks.loop(seconds=60)
async def statusbar():
    await bot.change_presence(activity=discord.Activity(
        type=discord.ActivityType.listening,
        name=f"{len(bot.users)} members in {len(bot.guilds)} servers"))
                              
    await asyncio.sleep(30)
    await bot.change_presence(activity=discord.Activity(
        type=discord.ActivityType.listening, name="/play"))


@bot.event
async def on_ready():
    print( "Starting Bot...")
    statusbar.start()

@bot.event
async def setup_hook():
    for extension in lava.initial_extensions:
        try:
            await bot.load_extension(extension)
        except Exception as e:
            print(e)
    await bot.load_extension('jishaku')

    nodes = [Node(identifier=f"Node-{i}",uri=node["uri"],password=node["password"],inactive_player_timeout=node["inactive_player_timeout"]) for i,node in enumerate(lavalink.nodes,start=1)]

    await Pool.connect(nodes=nodes, client=bot,cache_capacity=15)

    # DB
    await createDB(bot.db)

    print("Startup Complete")


@bot.command(name='restart',hidden=True)
@commands.is_owner()
async def restart(ctx):
    await ctx.message.add_reaction(emoji.green_tick)
    os.system("clear")
    os.execv(sys.executable, ['python'] + sys.argv)

@bot.command(name='load',hidden=True)
@commands.is_owner()
async def load(ctx, extension):
    try:
        await bot.load_extension(f'cogs.{extension}')
        await ctx.message.add_reaction(emoji.green_tick)
    except Exception as e:
        await ctx.send(f'```py\n{e}```')

@bot.command(name='unload',hidden=True)
@commands.is_owner()
async def unload(ctx, extension):
    try:
        await bot.unload_extension(f'cogs.{extension}')
        await ctx.message.add_reaction(emoji.green_tick)
    except Exception as e:
        await ctx.send(f'```py\n{e}```')

@bot.command(name='reload',hidden=True)
@commands.is_owner()
async def reload(ctx, extension):
    try:
        await bot.reload_extension(f'cogs.{extension}')
        await ctx.message.add_reaction(emoji.green_tick)
    except Exception as e:
        await ctx.send(f'```py\n{e}```')

bot.remove_command('ping')


@bot.command('ping',description='Shows latency of bot')
async def ping(ctx):
    current_time = time.time()
    duration = int(round(current_time - start_time))
    value = get_duration(duration)
    embed = discord.Embed(color=discord.Color.random())
    embed.add_field(
        name="Ping",
        value=":ping_pong: | <@" + str(ctx.author.id) +
        f"> ```elixir\nPong: {round((bot.latency)*1000)}ms \nUptime: {value}```",
        inline=True)
    embed.set_thumbnail(url='https://images-ext-2.discordapp.net/external/R9FD4LtWkz0Tstc6_GN0bp8A-6i5BCtQHsxbhjBeAt4/https/cdn.jeyy.xyz/image/pingpong_8f881f.gif')
    await ctx.send(embed=embed)


@bot.tree.command(name='ping',description="Show the latency of the bot")
async def ping_slash(interaction: discord.Interaction):
    current_time = time.time()
    duration = int(round(current_time - start_time))
    value = get_duration(duration)
    embed = discord.Embed(color=discord.Color.random())
    embed.add_field(
        name="Ping",
        value=":ping_pong: | <@" + str(interaction.user.id) +
        f"> ```elixir\nPong: {round((bot.latency)*1000)}ms \nUptime: {value}```",
        inline=True)
    embed.set_thumbnail(url='https://images-ext-2.discordapp.net/external/R9FD4LtWkz0Tstc6_GN0bp8A-6i5BCtQHsxbhjBeAt4/https/cdn.jeyy.xyz/image/pingpong_8f881f.gif')
    await interaction.response.send_message(embed=embed)
    
#========================================================================================
@bot.command(name="e", aliases=["eval", 'aval'],description='Evalue code. Only for owner',hidden=True)
@commands.is_owner()
async def _eval(ctx, *, code):
    if code.startswith("```") and code.endswith("```"):
        code = clean_code(code)
        local_variables = {
            "discord": discord,
            "commands": commands,
            "bot": bot,
            "ctx": ctx,
            "channel": ctx.channel,
            "author": ctx.author,
            "guild": ctx.guild,
            "message": ctx.message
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
        try:await pager.start(ctx)
        except:pass

    else:
        try:
            await ctx.send(embed=discord.Embed(description=eval(code),
                                               color=discord.Color.random()))
        except Exception as e:
            await ctx.send(e)

# SLASH

class eval_class(discord.ui.Modal,title='Evaluate'):
    
    code = discord.ui.TextInput(
        label='Code',
        style=discord.TextStyle.paragraph,
        placeholder='input code here',
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)        
        code = '```py\n'+self.code.value+'\n```'
        code = clean_code(code)
        local_variables = {
            "discord": discord,
            "commands": commands,
            "bot": bot,
            "interaction": interaction,
            "channel": interaction.channel,
            "user": interaction.user,
            "guild": interaction.guild,
            "message": interaction.message,
            "player": interaction.guild.voice_client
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
            colour=0xff1493, 
            embed=True,
            timeout=100,
            entries=[result[i:i + 2000] for i in range(0, len(result), 2000)],
            length=1,
            prefix="```py\n",
            suffix="```")
        await pager.start_slash(interaction)

@bot.tree.command(name='eval',description="Evaluate code.Only for owner")
async def eval_slash(interaction: discord.Interaction):
    if interaction.user.id in bot.owner_ids:
        await interaction.response.send_modal(eval_class())
    else:
        await interaction.response.defer(ephemeral=True)

@bot.command(name='support',description='Need any help? Reach out to our support server')
async def support(ctx):
    await ctx.send(embed=discord.Embed(title='Support',description=f'Experiencing any issue? Join our support server by clicking [here](https://discord.gg/FDhd5CXTmJ)',color=discord.Color.random()))

@bot.tree.command(name='support',description="Need any help? Reach out to our support server")
async def eval_slash(interaction: discord.Interaction):
    await interaction.response.send_message(embed=discord.Embed(title='Support',description=f'Experiencing any issue? Join our support server by clicking [here](https://discord.gg/FDhd5CXTmJ)',color=discord.Color.random()))

class SlashUseChey(commands.CommandError):pass

@bot.before_invoke
async def use_slash(ctx):
    if not ctx.author.id in bot.owner_ids:
        owner = bot.get_user(758681854424514561) or await bot.fetch_user(758681854424514561)
        embed=discord.Embed(title='__Please use Slash Commands__',description=f'{bot.user.mention} completely works on *Slash Commands*.\nType `/` and click on our bot\'s icon to see all the available commands.\n\nEnjoy the music 😊').set_image(url=bot.user.avatar.url).set_footer(text=f'Made by {owner}')
        await ctx.send(embed=embed)
        raise SlashUseChey('Please use slash')

# @bot.event
# async def on_command_error(ctx, error):
#     if isinstance(error,SlashUseChey) or isinstance(error,commands.errors.NotOwner) or isinstance(error,commands.errors.CommandNotFound):
#         return 
#     else:
#         channel= bot.get_channel(865497334347333642) 
#         await channel.send(f'<@758681854424514561> Ignoring exception in COMMAND :{ctx.command}',embed=discord.Embed(description=f'```py\n{type(error)} \n {error} \n {error.__traceback__}```',color=discord.Color.random()))

@bot.command('info',hidden=True)
@commands.is_owner()
async def info(ctx):
    glds= vc = len(bot.guilds)
    vc = len(bot.voice_clients)
    pl = 0
    for i in bot.voice_clients:
        if i.is_playing():
            pl+=1
    mem = len(bot.users)
    await ctx.send(embed=discord.Embed(title='Info',description=f'> vcs: {vc} \n> playing: {pl} \n> guilds: {glds} \n> members: {mem}',color=discord.Color.random()))

@bot.command(name='vote',description='Upvote our bot')
async def vote(ctx):
    dbl = Button(label='dbl',url='https://discordbotlist.com/bots/lava/upvote',emoji='<:dbl:961667394416295946>')
    topgg= Button(label='topgg', url='https://top.gg/bot/938634468653170738/vote',emoji = '<:topgg:963802430452158504>')

    view= View(timeout=None)
    view.add_item(dbl)
    view.add_item(topgg)
    embed=discord.Embed(title='Upvote Our Bot',description=f'> Please show your love and support by upvoting {bot.user.mention}.\n > It will give us a lot of happiness 😊',color=discord.Color.random()).set_footer(text='Thank you')
    await ctx.send(embed=embed,view=view)

@bot.tree.command(name='vote',description="upvote for our bot")
async def vote_slash(interaction:discord.Interaction):
    dbl = Button(label='dbl',url='https://discordbotlist.com/bots/lava/upvote',emoji='<:dbl:961667394416295946>')
    topgg= Button(label='topgg', url='https://top.gg/bot/938634468653170738/vote',emoji = '<:topgg:963802430452158504>')

    view= View(timeout=None)
    view.add_item(dbl)
    view.add_item(topgg)
    embed=discord.Embed(title='Upvote Our Bot',description=f'> Please show your love and support by upvoting {bot.user.mention}.\n > It will give us a lot of happiness 😊',color=discord.Color.random()).set_footer(text='Thank you')
    await interaction.response.send_message(embed=embed,view=view)

@bot.tree.command(name='clear-data',description="Clear any data related to server(if any)")
async def clear_data(interaction:discord.Interaction):
    await bot.db.execute("DELETE FROM tfs WHERE gid=?",interaction.guild_id)
    await bot.db.execute("DELETE FROM djdb WHERE gid=?",interaction.guild_id)
    await bot.db.execute("DELETE FROM announce WHERE gid=?",interaction.guild_id)
    await bot.db.execute("DELETE FROM buttons WHERE gid=?",interaction.guild_id)
    await interaction.response.send_message("Any data (if stored) of this server has been deleted.")

async def starter():
    await bot.start(lava.RESO,reconnect=False)

try:
    asyncio.run(starter())
except KeyboardInterrupt:
    pass


# TODO
# setting so send only to text channel of voice
# delete all embeds