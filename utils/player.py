import discord
import wavelink

class Player(wavelink.Player):
    _chat: discord.TextChannel | discord.VoiceChannel | discord.Thread 
    _dj: discord.Member 
    _response_msg : discord.InteractionMessage

    def __init__(self,*args,**kwargs)->None:
        super().__init__(*args,**kwargs)

    @property
    def chat(self):
        return self._chat
    
    @chat.setter
    def chat(self,channel):
        self._chat = channel

    @property
    def dj(self):
        return self._dj
    
    @dj.setter
    def dj(self,user:discord.Member):
        self._dj = user

    @property
    def response_msg(self)->discord.InteractionMessage:
        return self._response_msg

    @response_msg.setter
    def response_msg(self,msg:discord.InteractionMessage)->None:
        self._response_msg = msg
    

        