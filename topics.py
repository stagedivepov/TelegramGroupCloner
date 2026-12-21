import hashlib
from telethon import functions as F, types as T

def topic_id(message):
    h = getattr(message, "reply_to", None)
    if not h or not getattr(h, "forum_topic", False):
        return 1
    return getattr(h, "reply_to_top_id", None) or getattr(h, "reply_to_msg_id", None) or 1

def stable_id(*parts):
    return int.from_bytes(hashlib.sha256(":".join(map(str,parts)).encode()).digest()[:8],
                          "little") & ((1 << 63)-1) or 1

async def prepare(client, src, dst, selected, store, source_id, dest_id, log):
    result = {1:1}
    if not getattr(src, "forum", False):
        return result
    if not getattr(dst, "forum", False):
        raise ValueError("O destino precisa ser um fórum para receber os tópicos.")
    from telegram_engine import Engine
    e = Engine()
    e.client = client
    topics = await e.topic_list(src)
    for t in topics:
        if t.id == 1:
            continue
        if selected is not None and t.id not in selected:
            continue
        old = store.topic(source_id,dest_id,t.id)
        if old:
            result[t.id] = old
            continue
        args = dict(peer=dst, title=t.title, random_id=stable_id(source_id,dest_id,t.id))
        if t.icon_color in (0x6FB9F0,0xFFD67E,0xCB86DB,0x8EEE98,0xFF93B2,0xFB6F5F):
            args["icon_color"] = t.icon_color
        if t.icon_emoji_id:
            args["icon_emoji_id"] = t.icon_emoji_id
        r = await client(F.messages.CreateForumTopicRequest(**args))
        ids = [u.id for u in getattr(r,"updates",[]) if isinstance(u,T.UpdateMessageID)]
        if not ids:
            ids = [u.message.id for u in getattr(r,"updates",[])
                   if hasattr(u,"message") and isinstance(getattr(u.message,"action",None),T.MessageActionTopicCreate)]
        if not ids:
            raise RuntimeError("Telegram não retornou o ID do tópico criado. Verifique o destino antes de repetir.")
        result[t.id] = ids[0]
        store.set_topic(source_id,dest_id,t.id,ids[0])
    return result

async def finish(client, src_topics, dst, mapping, log):
    for t in src_topics:
        dest = mapping.get(t.id)
        if not dest:
            continue
        try:
            if t.id == 1:
                if getattr(t,"hidden",False):
                    await client(F.messages.EditForumTopicRequest(dst, 1, hidden=True))
            elif getattr(t,"closed",False):
                await client(F.messages.EditForumTopicRequest(dst, dest, closed=True))
            if getattr(t,"pinned",False):
                await client(F.messages.UpdatePinnedForumTopicRequest(dst, dest, True))
        except Exception as ex:
            log("Estado do tópico " + t.title + ": " + type(ex).__name__)
