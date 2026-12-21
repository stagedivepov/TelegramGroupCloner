import asyncio
import io
import os
import time
from datetime import datetime, timezone
from telethon import functions as F, types as T, errors, utils
from config import data_dir
from report import Report
from storage import Checkpoint
import topics
import messages

class Cancelled(Exception):
    pass

class Control:
    def __init__(self):
        import threading
        self.running = threading.Event()
        self.running.set()
        self.cancelled = threading.Event()
    async def check(self):
        while not self.running.is_set():
            if self.cancelled.is_set(): raise Cancelled()
            await asyncio.sleep(.2)
        if self.cancelled.is_set(): raise Cancelled()
    async def wait(self, seconds):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            await self.check()
            await asyncio.sleep(min(.3, max(0,until-time.monotonic())))

def result_ids(result, random_ids=None):
    if isinstance(result,T.UpdateShortSentMessage) and random_ids and len(random_ids)==1:
        return {random_ids[0]:result.id}
    updates = getattr(result,"updates",[])
    return {u.random_id:u.id for u in updates if isinstance(u,T.UpdateMessageID)}

class Cloner:
    def __init__(self, engine, config, emit, control):
        self.e = engine
        self.client = engine.client
        self.c = config
        self.emit = emit
        self.control = control
        self.report = Report()
    def log(self, text):
        self.emit("log",text)
    async def call(self, req):
        for attempt in range(int(self.c["retries"])+1):
            await self.control.check()
            try:
                return await self.client(req)
            except errors.FloodWaitError as ex:
                self.log("Telegram solicitou pausa de " + str(ex.seconds) + " s.")
                await self.control.wait(ex.seconds + 1)
            except (OSError, asyncio.TimeoutError):
                if attempt >= int(self.c["retries"]): raise
                await self.control.wait(min(30,2**attempt))
        raise RuntimeError("Limite de tentativas atingido.")
    def eligible(self, m, selected):
        k = messages.kind(m)
        if k not in self.c["types"]: return False
        if selected is not None and topics.topic_id(m) not in selected: return False
        if self.c["min_id"] and m.id < self.c["min_id"]: return False
        if self.c["max_id"] and m.id > self.c["max_id"]: return False
        for key, op in (("start_date",lambda a,b:a<b),("end_date",lambda a,b:a>b)):
            if self.c[key]:
                d = datetime.fromisoformat(self.c[key]).replace(tzinfo=timezone.utc).date()
                if op(m.date.astimezone(timezone.utc).date(),d): return False
        return True
    async def upload_media(self, m):
        media = m.media
        if isinstance(media,T.MessageMediaPoll):
            import copy
            p = copy.copy(media.poll)
            p.id = 0
            p.closed = None
            p.close_date = None
            p.close_period = None
            correct = None
            if p.quiz:
                correct = [r.option for r in (media.results.results or []) if r.correct]
                if not correct: raise ValueError("Quiz sem resposta correta visível à conta.")
            return T.InputMediaPoll(poll=p,correct_answers=correct,
                solution=media.results.solution,solution_entities=media.results.solution_entities)
        if isinstance(media,(T.MessageMediaPhoto,T.MessageMediaDocument)):
            data = await self.client.download_media(m, file=bytes)
            if not data: raise ValueError("Mídia indisponível.")
            f = io.BytesIO(data)
            doc = getattr(media,"document",None)
            if doc:
                f.name = next((a.file_name for a in doc.attributes if isinstance(a,T.DocumentAttributeFilename)), "arquivo.bin")
            else:
                f.name = "foto.jpg"
            uploaded = await self.client.upload_file(f)
            if doc:
                return T.InputMediaUploadedDocument(uploaded, doc.mime_type, doc.attributes,
                                                    force_file=messages.kind(m)=="Documento")
            return T.InputMediaUploadedPhoto(uploaded, spoiler=getattr(media,"spoiler",None))
        return utils.get_input_media(media)
    async def send(self, batch, src, dst, topic, store, sid, did):
        pending = []
        for m in batch:
            target, rid = store.reserve(sid,did,m.id)
            if target:
                self.report.add(topic,"Já copiada")
            else:
                pending.append((m,rid))
        if not pending: return
        first = pending[0][0]
        reply = messages.reply_for(first, lambda i:store.mapped(sid,did,i), topic, self.c["replies"])
        if any(getattr(m,"noforwards",False) for m,_ in pending):
            for m,_ in pending: self.report.add(topic,"Pulada",f"{m.id}: conteúdo protegido")
            return
        ids = {}
        if self.c["mode"] != "Reupload completo" and not self.c["header"]:
            req = F.messages.ForwardMessagesRequest(from_peer=src, id=[m.id for m,_ in pending],
                to_peer=dst, random_id=[rid for _,rid in pending],
                drop_author=self.c["mode"]=="Fiel", reply_to=reply)
            try:
                ids = result_ids(await self.call(req))
            except errors.RPCError as ex:
                if self.c["mode"] == "Encaminhar" or isinstance(ex,errors.ChatForwardsRestrictedError):
                    raise
                self.log("Cópia no servidor indisponível. Tentando reupload.")
        if not ids and self.c["mode"] != "Encaminhar":
            media_batch = []
            for m,rid in pending:
                caption = m.message or ""
                entities = m.entities or []
                if self.c["header"]:
                    sender = await m.get_sender()
                    name = utils.get_display_name(sender) if sender else "Desconhecido"
                    prefix = f"{name} • {m.date:%d/%m/%Y %H:%M}\n"
                    caption = prefix + caption
                    import copy
                    shift = len(prefix.encode("utf-16-le")) // 2
                    entities = [copy.copy(e) for e in entities]
                    for entity in entities: entity.offset += shift
                if messages.kind(m) in ("Texto",):
                    r = await self.call(F.messages.SendMessageRequest(dst,caption,reply_to=reply,
                                           random_id=rid,entities=entities))
                    ids.update(result_ids(r,[rid]))
                else:
                    media = await self.upload_media(m)
                    media_batch.append(T.InputSingleMedia(media,caption,random_id=rid,entities=entities))
            if len(media_batch)>1:
                r = await self.call(F.messages.SendMultiMediaRequest(dst,media_batch,reply_to=reply))
                ids.update(result_ids(r,[x.random_id for x in media_batch]))
            elif media_batch:
                item = media_batch[0]
                r = await self.call(F.messages.SendMediaRequest(dst,item.media,item.message,
                         reply_to=reply,random_id=item.random_id,entities=item.entities))
                ids.update(result_ids(r,[item.random_id]))
        for m,rid in pending:
            target = ids.get(rid)
            if not target:
                self.report.add(topic,"Erro",f"{m.id}: Telegram não confirmou o ID de destino; verifique antes de repetir")
                continue
            store.complete(sid,did,m.id,target)
            self.report.add(topic,"Copiada")
            if self.c["pinned"] and getattr(m,"pinned",False):
                try:
                    await self.call(F.messages.UpdatePinnedMessageRequest(dst,target,silent=True))
                except errors.RPCError as ex:
                    self.log(f"Fixação {m.id}: {type(ex).__name__}")
        await self.control.wait(float(self.c["delay"]))
    async def run(self, source, destination, selected=None, dry=False):
        store = None
        started = time.monotonic()
        count = 0
        try:
            src = await self.e.resolve(source)
            dst = await self.e.resolve(destination) if destination else None
            sid = utils.get_peer_id(src)
            if dst and sid == utils.get_peer_id(dst): raise ValueError("Origem e destino devem ser diferentes.")
            if getattr(src,"noforwards",False): raise ValueError("A origem protege o conteúdo contra cópia.")
            if not dry:
                if not dst: raise ValueError("Destino ausente.")
                for note in (
                    "IDs, datas originais, visualizações e reações de terceiros não são transferidos.",
                    "O mesmo username não pode pertencer a dois grupos.",
                    "A autoria depende do modo de cópia e das regras do Telegram.",
                    "Membros não são adicionados automaticamente. Enquetes recriadas não preservam votos.",
                    "Mensagens de serviço e tipos não selecionados são ignorados."
                ): self.report.note(note)
                did = utils.get_peer_id(dst)
                store = Checkpoint(data_dir() / "checkpoint.sqlite")
                await self.e.preflight(src,dst,self.c.get("dest_mode","Criar novo")!="Mesclar existente",store)
                if self.c["structure"]:
                    about = self.c.get("dest_about") if self.c.get("dest_mode","Criar novo")=="Criar novo" else None
                    def structure_log(s):
                        self.log(s)
                        self.report.note(s)
                    await self.e.structure(src,dst,structure_log,about)
                src_topics = await self.e.topic_list(src)
                mapping = await topics.prepare(self.client,src,dst,selected,store,sid,did,self.log)
            else:
                mapping = {}
            limit = int(self.c["last"]) or None
            if limit:
                recent = [m async for m in self.client.iter_messages(src,limit=limit)]
                async def iterator():
                    for m in reversed(recent): yield m
                stream = iterator()
            else:
                stream = self.client.iter_messages(src,reverse=True)
            totals = {}
            if not dry:
                from collections import Counter
                totals = Counter()
                self.log("Contando mensagens elegíveis para calcular o progresso.")
                if limit:
                    for m in recent:
                        if self.eligible(m,selected): totals[topics.topic_id(m)] += 1
                else:
                    async for m in self.client.iter_messages(src,reverse=True):
                        await self.control.check()
                        if self.eligible(m,selected): totals[topics.topic_id(m)] += 1
            topic_counts = {}
            async for batch in messages.async_groups(stream):
                await self.control.check()
                batch = [m for m in batch if self.eligible(m,selected)]
                if not batch: continue
                topic = topics.topic_id(batch[0])
                count += len(batch)
                topic_counts[topic] = topic_counts.get(topic,0) + len(batch)
                if dry:
                    for m in batch: self.report.add(topic,"Simulada " + messages.kind(m))
                else:
                    if topic not in mapping:
                        for m in batch: self.report.add(topic,"Pulada","Tópico sem mapeamento")
                        continue
                    try:
                        await self.send(batch,src,dst,mapping[topic],store,sid,did)
                    except Cancelled: raise
                    except (errors.RPCError,ValueError,OSError) as ex:
                        for m in batch: self.report.add(topic,"Erro",f"{m.id}: {type(ex).__name__}")
                        self.log("Falha no lote: " + type(ex).__name__)
                elapsed = max(.1,time.monotonic()-started)
                self.emit("progress",(count,round(count/elapsed,2),topic,sum(totals.values()),
                                      topic_counts[topic],totals.get(topic,0)))
                if count % int(self.c["batch"]) == 0:
                    await self.control.wait(1)
            if not dry:
                await topics.finish(self.client,src_topics,dst,mapping,self.log)
            return self.report
        finally:
            if store: store.close()
            path = self.report.save(data_dir())
            self.emit("report",str(path))

    async def sync(self, source, destination, selected):
        from telethon import events
        src, dst = await self.e.resolve(source), await self.e.resolve(destination)
        sid, did = utils.get_peer_id(src), utils.get_peer_id(dst)
        store = Checkpoint(data_dir() / "checkpoint.sqlite")
        lock = asyncio.Lock()
        handlers = []
        async def incoming(batch):
            async with lock:
                try:
                    await self.control.check()
                    batch = [m for m in batch if self.eligible(m,selected)]
                    if not batch: return
                    tid=topics.topic_id(batch[0])
                    mapping=await topics.prepare(self.client,src,dst,selected,store,sid,did,self.log)
                    if tid in mapping:
                        await self.send(batch,src,dst,mapping[tid],store,sid,did)
                except Cancelled: pass
                except Exception as ex: self.log("Sincronização: " + type(ex).__name__)
        async def new(e):
            if not e.message.grouped_id: await incoming([e.message])
        async def album(e):
            await incoming(e.messages)
        async def edit(e):
            async with lock:
                try:
                    target=store.mapped(sid,did,e.message.id)
                    if target:
                        await self.control.check()
                        await self.client.edit_message(dst,target,e.message.message or "",
                                                       formatting_entities=e.message.entities or [])
                except Exception as ex: self.log("Edição: " + type(ex).__name__)
        async def delete(e):
            async with lock:
                try:
                    await self.control.check()
                    ids=[store.mapped(sid,did,i) for i in e.deleted_ids]
                    ids=[i for i in ids if i]
                    if ids: await self.client.delete_messages(dst,ids)
                except Exception as ex: self.log("Exclusão: " + type(ex).__name__)
        handlers.extend([(new,events.NewMessage(chats=src)),(album,events.Album(chats=src))])
        if self.c["edits"]: handlers.append((edit,events.MessageEdited(chats=src)))
        if self.c["deletes"]:
            if isinstance(src,T.Channel):
                handlers.append((delete,events.MessageDeleted(chats=src)))
            else:
                self.log("Exclusões não sincronizadas em grupos básicos, pois o evento pode não identificar o grupo.")
        for fn,ev in handlers: self.client.add_event_handler(fn,ev)
        self.log("Sincronização ativa. Use Cancelar para encerrar.")
        try:
            while True:
                await self.control.check()
                await asyncio.sleep(.3)
        finally:
            for fn,ev in handlers: self.client.remove_event_handler(fn,ev)
            async with lock:
                store.close()
            self.emit("report",str(self.report.save(data_dir())))
