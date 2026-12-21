import asyncio
import hashlib
from telethon import TelegramClient, functions as F, types as T, utils, errors
from config import validate, data_dir

class Engine:
    def __init__(self):
        self.client = None
        self.key = None
        self.sent = None
    async def connect(self, c):
        validate(c)
        profile=c.get("_profile","Padrão")
        key = (int(c["api_id"]), c["api_hash"], profile)
        if self.client and self.key != key:
            await self.client.disconnect()
            self.client = None
        if not self.client:
            name="account-" + hashlib.sha256(profile.encode()).hexdigest()[:20]
            self.client = TelegramClient(str(data_dir() / name), *key[:2],
                                         flood_sleep_threshold=0)
            self.key = key
        await self.client.connect()
        return await self.account()
    async def account(self):
        if self.client and await self.client.is_user_authorized():
            u = await self.client.get_me()
            return " ".join(x for x in (u.first_name, u.last_name) if x) or str(u.id)
        return ""
    async def code(self, phone):
        self.sent = await self.client.send_code_request(phone)
    async def login(self, phone, code, password):
        try:
            if password:
                await self.client.sign_in(password=password)
            else:
                await self.client.sign_in(phone, code, phone_code_hash=self.sent.phone_code_hash)
        except errors.SessionPasswordNeededError:
            return "2FA"
        return await self.account()
    async def logout(self):
        if self.client:
            await self.client.log_out()
            self.client = None
    async def dialogs(self):
        out = []
        async for d in self.client.iter_dialogs():
            e = d.entity
            if isinstance(e, (T.Channel, T.Chat)):
                kind = "Fórum" if getattr(e, "forum", False) else (
                    "Canal" if getattr(e, "broadcast", False) else "Grupo")
                out.append(dict(id=d.id, title=d.name or str(d.id), kind=kind,
                                members=getattr(e, "participants_count", None)))
        return out
    async def resolve(self, value):
        s = str(value).strip()
        if not s:
            raise ValueError("Selecione um grupo ou informe um identificador.")
        if "t.me/" in s:
            parts = s.split("t.me/",1)[1].split("?")[0].strip("/").split("/")
            if len(parts)>1 and parts[0]=="c" and parts[1].isdigit():
                s = "-100" + parts[1]
            else:
                s = parts[0]
        try:
            return await self.client.get_entity(int(s) if s.lstrip("-").isdigit() else s)
        except (ValueError, TypeError):
            raise ValueError("Não foi possível localizar o grupo. Verifique o link ou ID e seu acesso.")
    async def topic_list(self, e):
        if not getattr(e, "forum", False):
            return []
        peer = await self.client.get_input_entity(e)
        out, seen = [], set()
        date, mid, tid = None, 0, 0
        while True:
            r = await self.client(F.messages.GetForumTopicsRequest(peer, date, mid, tid, 100))
            page = [t for t in r.topics if hasattr(t, "title") and t.id not in seen]
            if not page:
                break
            out.extend(page)
            seen.update(t.id for t in page)
            last = page[-1]
            msgs = {m.id:m for m in r.messages}
            m = msgs.get(last.top_message)
            date, mid, tid = getattr(m, "date", None) or last.date, last.top_message, last.id
            if len(out) >= r.count:
                break
        return out
    async def summary(self, value):
        e = await self.resolve(value)
        if isinstance(e, T.User):
            raise ValueError("Selecione um grupo ou canal.")
        if isinstance(e, T.Channel):
            full = (await self.client(F.channels.GetFullChannelRequest(e))).full_chat
        else:
            full = (await self.client(F.messages.GetFullChatRequest(e.id))).full_chat
        topics = await self.topic_list(e)
        count = (await self.client.get_messages(e, limit=1)).total
        return dict(id=utils.get_peer_id(e), title=e.title, about=full.about or "",
                    members=getattr(full, "participants_count", None),
                    count=count, topics=[dict(id=t.id,title=t.title) for t in topics])
    async def photo(self):
        return await self.client.download_profile_photo("me", file=bytes)
    async def available(self, username):
        return await self.client(F.account.CheckUsernameRequest(username))
    async def preflight(self, src, dst, empty, store):
        if not isinstance(dst,(T.Channel,T.Chat)) or getattr(dst,"broadcast",False):
            raise ValueError("O destino precisa ser um grupo ou supergrupo.")
        if getattr(src,"forum",False) and not getattr(dst,"forum",False):
            raise ValueError("O destino precisa ter tópicos habilitados.")
        me=await self.client.get_me()
        perm=await self.client.get_permissions(dst,me)
        if not (getattr(perm,"is_admin",False) or getattr(perm,"is_creator",False)):
            raise ValueError("É necessário administrar o grupo de destino.")
        if empty and not store.has_pair(utils.get_peer_id(src),utils.get_peer_id(dst)):
            async for m in self.client.iter_messages(dst):
                if isinstance(m,T.Message):
                    raise ValueError("O destino contém mensagens. Escolha Mesclar existente para continuar.")
    async def create(self, title, about, forum, username=""):
        r = await self.client(F.channels.CreateChannelRequest(title=title, about=about,
                               megagroup=True, forum=forum))
        e = r.chats[0]
        return utils.get_peer_id(e)
    async def structure(self, src, dst, log, about_override=None):
        if not isinstance(src, T.Channel) or not isinstance(dst, T.Channel):
            log("Configurações avançadas exigem supergrupos.")
            return
        full = (await self.client(F.channels.GetFullChannelRequest(src))).full_chat
        async def attempt(label, req):
            try:
                await self.client(req)
            except errors.RPCError as ex:
                log(label + ": " + type(ex).__name__)
        try:
            photo = await self.client.download_profile_photo(src, file=bytes)
            if photo:
                import io
                file = io.BytesIO(photo)
                file.name = "photo.jpg"
                uploaded = await self.client.upload_file(file)
                await attempt("Foto", F.channels.EditPhotoRequest(dst, T.InputChatUploadedPhoto(file=uploaded)))
        except errors.RPCError as ex:
            log("Foto: " + type(ex).__name__)
        about = (full.about or "") if about_override is None else about_override
        await attempt("Descrição", F.messages.EditChatAboutRequest(dst, about))
        if getattr(src, "default_banned_rights", None):
            await attempt("Permissões", F.messages.EditChatDefaultBannedRightsRequest(dst, src.default_banned_rights))
        if getattr(full, "slowmode_seconds", None):
            await attempt("Modo lento", F.channels.ToggleSlowModeRequest(dst, full.slowmode_seconds))
        if getattr(full, "available_reactions", None):
            await attempt("Reações", F.messages.SetChatAvailableReactionsRequest(dst, full.available_reactions))
        await attempt("Proteção", F.messages.ToggleNoForwardsRequest(dst, bool(getattr(src,"noforwards",False))))
        if hasattr(full, "requests_pending"):
            await attempt("Aprovação", F.channels.ToggleJoinRequestRequest(dst, bool(getattr(src,"join_request",False))))
        if hasattr(full, "hidden_prehistory"):
            await attempt("Histórico", F.channels.TogglePreHistoryHiddenRequest(dst, bool(full.hidden_prehistory)))
    async def after_copy(self, source, destination, c, log):
        src, dst = await self.resolve(source), await self.resolve(destination)
        if c["members_csv"]:
            import csv
            from datetime import datetime
            p = data_dir() / ("membros-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".csv")
            try:
                with p.open("w",encoding="utf-8-sig",newline="") as f:
                    w=csv.writer(f,delimiter=";")
                    w.writerow(["ID","Nome","Username","Administrador"])
                    async for u in self.client.iter_participants(src):
                        role=type(getattr(u,"participant",None)).__name__
                        w.writerow([u.id,utils.get_display_name(u),u.username or "", "Admin" in role or "Creator" in role])
                log("Lista de membros salva em " + str(p))
            except errors.RPCError as ex:
                log("Lista de membros incompleta: " + type(ex).__name__)
        if c["invite"]:
            try:
                link = await self.client(F.messages.ExportChatInviteRequest(dst))
                log("Convite do destino: " + link.link)
            except errors.RPCError as ex:
                log("Convite: " + type(ex).__name__)
        if not c["admins"]: return
        if not isinstance(src,T.Channel) or not isinstance(dst,T.Channel):
            log("Promoção de administradores exige supergrupos ou canais.")
            return
        async for u in self.client.iter_participants(src,filter=T.ChannelParticipantsAdmins()):
            p = getattr(u,"participant",None)
            rights = getattr(p,"admin_rights",None)
            if not rights or u.id == (await self.client.get_me()).id: continue
            try:
                # Only promote users already present in the destination.
                perm = await self.client.get_permissions(dst,u)
                if getattr(perm,"is_banned",False) or getattr(perm,"is_left",False): continue
                await self.client(F.channels.EditAdminRequest(dst,u,rights,getattr(p,"rank",None) or ""))
            except errors.RPCError as ex:
                log("Administrador " + str(u.id) + ": " + type(ex).__name__)
