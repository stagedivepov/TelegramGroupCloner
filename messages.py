from telethon import types as T
from topics import topic_id

TYPES = ["Texto","Foto","Vídeo","Documento","Áudio","Voz","Sticker","GIF","Enquete","Localização","Contato"]

def kind(m):
    if not isinstance(m,T.Message):
        return None
    media = m.media
    if isinstance(media,T.MessageMediaPhoto): return "Foto"
    if isinstance(media,T.MessageMediaDocument):
        attrs = getattr(media.document,"attributes",[]) or []
        for a in attrs:
            if isinstance(a,T.DocumentAttributeSticker): return "Sticker"
            if isinstance(a,T.DocumentAttributeAnimated): return "GIF"
            if isinstance(a,T.DocumentAttributeAudio): return "Voz" if a.voice else "Áudio"
            if isinstance(a,T.DocumentAttributeVideo): return "Vídeo"
        return "Documento"
    if isinstance(media,T.MessageMediaPoll): return "Enquete"
    if isinstance(media,(T.MessageMediaGeo,T.MessageMediaVenue)): return "Localização"
    if isinstance(media,T.MessageMediaContact): return "Contato"
    if media is None or isinstance(media,T.MessageMediaWebPage): return "Texto"
    return None

def groups(iterator):
    """Group adjacent album items in chronological input."""
    pending = []
    album = None
    for m in iterator:
        key = getattr(m,"grouped_id",None)
        if pending and (not key or key != album):
            yield pending
            pending = []
        pending.append(m)
        album = key
        if not key:
            yield pending
            pending = []
    if pending:
        yield pending

async def async_groups(iterator):
    pending, album = [], None
    async for m in iterator:
        key = getattr(m,"grouped_id",None)
        if pending and (not key or key != album):
            yield pending
            pending = []
        pending.append(m)
        album = key
        if not key:
            yield pending
            pending = []
    if pending:
        yield pending

def reply_for(m, mapping, topic, preserve):
    h = getattr(m,"reply_to",None)
    original = getattr(h,"reply_to_msg_id",None) if h else None
    dest = mapping(original) if preserve and original else None
    if dest:
        return T.InputReplyToMessage(dest, top_msg_id=topic if topic != 1 else None)
    if topic != 1:
        return T.InputReplyToMessage(topic)
    return None
