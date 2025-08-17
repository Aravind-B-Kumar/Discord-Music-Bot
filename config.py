from discord import Intents,Color

class lava:
    RESO = "bot token"
    MONGODB = 'mongodb url'
    TOPGG = 'topgg url'
    prefix  = "+"
    owner_ids=(758681854424514561, 844086740401520690)
    initial_extensions = ('cogs.lava', 'cogs.help','cogs.music',)
    intents = Intents.all() ; intents.members = True # needed for status of bot

class lavalink:
    nodes = (
        {"uri":"http://127.0.0.1:2333", "password":"youshallnotpass","inactive_player_timeout":600},
    )

class color:
    success = green = Color.green()
    danger = red = Color.red()
    lava = Color.from_str("#FF8E3B") ##EBA15A

class emoji:
    first = '<:first:959014001264705576>'
    prev = '<:prev:959013753217773591>'
    next_ = _play = '<:next:959013883778056192>'
    last = _skip = '<:last:959014162518904852>'
    stop = _pause ='<:stop:959015026226790441>'

    queue = "<:queue_iconremovebgpreview:1057204665349062716>"
    pause_new = "<:pauseremovebgpreview:1057204660437532742>"
    play_new = "<:resumeremovebgpreview:1057204646273359923>"
    skip_new = "<:next_skip_icon:1057205854719451156>"
    clear = "<:clear:1057207037622231101>"
    replay = "<:replayremovebgpreview:1057204642846609530>"

    loop_disp = "<:loopremovebgpreview:1057209113668505680>"
    no_loop = "<:no_loopremovebgpreview:1057204656843006023>"
    loop_current = "<:loop_currentremovebgpreview:1057204649465233518>"
    loop_queue = "<:loop_queueremovebgpreview:1057204652980056065>"

    green_tick= "<a:green_tick:957565222837686322>"
    red_check = "<a:red_check:957565291636863037>"

    redline = "<:redline:931931606858473573>"
    gryline = "<:greyline:932118681675264020>"
    redcircle = "<:redcircle:961549495370416160>"

    bruh = "<:bruh:1329474836262813708>"