def song_type(track:str):
    if (track.startswith(r'https://www.youtube.com/') or track.startswith('https://youtu.be/')):
        if '&list' in track or 'playlist' in track:
            return 'yt_playlist'
        else:
            return 'yt'
   
    elif track.startswith(r'https://open.spotify.com/'):
        return 'spotify'

    elif track.startswith('https://soundcloud'):
        return 'sc'
        
    elif track.startswith(r'https://www.deezer.com'):
        return 'deezer'
        
    elif 'https://' not in track:
        return 'yt'    