import asyncio
import io
import logging
import queue
import threading
import sys
import os
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
import customtkinter as C
from PIL import Image
from branding import make_mark, line_icon
from config import DEFAULTS, Profiles, data_dir, validate, read_json, write_json
from telegram_engine import Engine
from cloner import Cloner, Control, Cancelled
from messages import TYPES

BG=("#FFFFFF","#191A1E")
SIDE=("#F5F5F7","#202126")
CARD=("#FFFFFF","#191A1E")
EDGE=("#E1E2E6","#383A42")
INK=("#202126","#F2F2F4")
MUTED=("#626570","#A4A6B0")
ACCENT="#6255C7"
HOVER="#5144B2"
SOFT=("#EAE8F5","#30303F")
PURPLE=("#5145A6","#C0B7FF")
INPUT=("#FAFAFB","#222329")
TITLES=("Configurações","Origem","Destino","Opções","Revisão")
SUBTITLES=("Conecte sua conta e personalize o aplicativo.",
           "Escolha o grupo ou canal de onde o conteúdo será copiado.",
           "Defina para onde o conteúdo será enviado.",
           "Ajuste o conteúdo e as regras da cópia.",
           "Confira os detalhes antes de iniciar a operação.")

def font(size=14,weight="normal"):
    return C.CTkFont(family="Segoe UI",size=size,weight=weight)

class Worker:
    def __init__(self, events):
        self.events = events
        self.loop = asyncio.new_event_loop()
        self.engine = Engine()
        threading.Thread(target=self.run, daemon=True).start()
    def run(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()
    def submit(self, coro, tag):
        f = asyncio.run_coroutine_threadsafe(coro, self.loop)
        def done(f):
            try: self.events.put((tag, f.result()))
            except Cancelled: self.events.put(("cancelled",None))
            except Exception as ex:
                # Do not include request contents or credentials in logs.
                msg = str(ex) if isinstance(ex,ValueError) else type(ex).__name__
                self.events.put(("failure",msg))
        f.add_done_callback(done)
    def close(self):
        async def shutdown():
            if self.engine.client: await self.engine.client.disconnect()
        f = asyncio.run_coroutine_threadsafe(shutdown(),self.loop)
        f.add_done_callback(lambda _:self.loop.call_soon_threadsafe(self.loop.stop))

class App(C.CTk):
    def report_callback_exception(self, exc, value, tb):
        logging.error("Erro na interface", exc_info=(exc,value,tb))
    def __init__(self):
        super().__init__()
        self.title("Group Cloner")
        self.geometry("1120x780")
        self.minsize(900,620)
        self.rootdir = data_dir()
        self.profiles = Profiles(self.rootdir)
        self.profile = read_json(self.rootdir / "active.json",{}).get("profile","Padrão")
        try: self.c = self.profiles.load(self.profile)
        except OSError: self.c = dict(DEFAULTS)
        C.set_appearance_mode({"Sistema":"System","Claro":"Light","Escuro":"Dark"}.get(self.c["theme"],"System"))
        self.configure(fg_color=BG)
        self.mark=C.CTkImage(light_image=make_mark(),dark_image=make_mark(),size=(42,42))
        self.nav_icons={}
        for name in ("settings","source","target","options","review"):
            self.nav_icons[name]=C.CTkImage(light_image=line_icon(name,"#626570"),
                dark_image=line_icon(name,"#A4A6B0"),size=(19,19))
            self.nav_icons[name+"_active"]=C.CTkImage(light_image=line_icon(name,"#5145A6"),
                dark_image=line_icon(name,"#C0B7FF"),size=(19,19))
        try:
            icon=Path(getattr(sys,"_MEIPASS",Path(__file__).parent)) / "app.ico"
            self.iconbitmap(str(icon))
        except (OSError,tk.TclError): pass
        self.events = queue.Queue()
        self.worker = Worker(self.events)
        self.control = None
        self.busy = False
        self.step = 0
        self.groups = []
        self.origin = None
        self.dest_info = None
        self.selected = {}
        self.account = ""
        self.auth_stage="phone"
        self.vars = {}
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.grid_columnconfigure(1,weight=1)
        self.grid_rowconfigure(0,weight=1)
        self.sidebar=C.CTkFrame(self,fg_color=SIDE,corner_radius=0)
        self.sidebar.grid(row=0,column=0,sticky="nsew")
        self.sidebar.grid_rowconfigure(2,weight=1)
        brand=C.CTkFrame(self.sidebar,fg_color="transparent")
        brand.grid(row=0,column=0,sticky="ew",padx=18,pady=(25,34))
        C.CTkLabel(brand,text="",image=self.mark).pack(side="left",padx=(0,9))
        names=C.CTkFrame(brand,fg_color="transparent")
        names.pack(side="left")
        C.CTkLabel(names,text="Group Cloner",font=font(16,"bold"),text_color=INK).pack(anchor="w")
        self.nav=C.CTkFrame(self.sidebar,fg_color="transparent")
        self.nav.grid(row=1,column=0,sticky="ew",padx=12)
        self.account_box=C.CTkFrame(self.sidebar,fg_color="transparent",corner_radius=8)
        self.account_box.grid(row=3,column=0,sticky="ew",padx=14,pady=18)
        C.CTkFrame(self.account_box,height=1,fg_color=EDGE).pack(fill="x",padx=4,pady=(0,12))
        C.CTkLabel(self.account_box,text="Conta",font=font(12),text_color=MUTED).pack(anchor="w",padx=5,pady=(0,1))
        self.status=C.CTkLabel(self.account_box,text="Desconectado",font=font(13,"bold"),text_color=PURPLE,
                               anchor="w",wraplength=170)
        self.status.pack(fill="x",padx=5,pady=(0,5))
        self.main=C.CTkFrame(self,fg_color="transparent",corner_radius=0)
        self.main.grid(row=0,column=1,sticky="nsew")
        self.main.grid_columnconfigure(0,weight=1)
        self.main.grid_rowconfigure(1,weight=1)
        self.header=C.CTkFrame(self.main,fg_color="transparent")
        self.header.grid(row=0,column=0,sticky="ew",padx=38,pady=(30,10))
        self.body=C.CTkScrollableFrame(self.main,fg_color="transparent",corner_radius=0,
                                       scrollbar_button_color=EDGE,scrollbar_button_hover_color=MUTED)
        self.body.grid(row=1,column=0,sticky="nsew",padx=28,pady=0)
        self.panel=self.body
        self.footer=C.CTkFrame(self.main,fg_color="transparent")
        self.footer.grid(row=2,column=0,sticky="ew",padx=38,pady=(8,20))
        self.render()
        self.after(100,self.poll)
    def label(self, text, **kw):
        kw.setdefault("font",font(13))
        kw.setdefault("text_color",MUTED)
        kw.setdefault("wraplength",650)
        w=C.CTkLabel(self.panel,text=text,anchor="w",justify="left",**kw)
        w.pack(fill="x",padx=12,pady=5)
        return w
    def card(self,title,subtitle=""):
        box=C.CTkFrame(self.body,fg_color="transparent",corner_radius=0)
        box.pack(fill="x",padx=5,pady=(4,12))
        self.panel=box
        C.CTkFrame(box,height=1,fg_color=EDGE).pack(fill="x",padx=12,pady=(2,12))
        C.CTkLabel(box,text=title,font=font(17,"bold"),text_color=INK,anchor="w").pack(fill="x",padx=12,pady=(0,2))
        if subtitle:
            C.CTkLabel(box,text=subtitle,font=font(12),text_color=MUTED,anchor="w",justify="left",
                       wraplength=620).pack(fill="x",padx=12,pady=(0,8))
        return box
    def field(self,key,label,secret=False,default=None):
        self.label(label)
        v = tk.StringVar(value=str(self.c.get(key,"") if default is None else default))
        self.vars[key]=v
        w=C.CTkEntry(self.panel,textvariable=v,show="*" if secret else "",height=40,
                     corner_radius=9,fg_color=INPUT,border_color=EDGE,text_color=INK,font=font(14))
        w.pack(fill="x",padx=12,pady=(0,9))
        return v
    def button(self,text,fn,parent=None):
        primary=text in ("Clonar agora","Entrar","Enviar código","Consultar origem","Consultar destino")
        w=C.CTkButton(parent or self.panel,text=text,command=fn,height=36,corner_radius=9,
                      fg_color=ACCENT if primary else SOFT,hover_color=HOVER if primary else EDGE,
                      text_color="white" if primary else PURPLE,font=font(13,"bold"))
        w.pack(padx=12,pady=5,anchor="w")
        return w
    def check(self,key,label,initial=None):
        v=tk.BooleanVar(value=self.c.get(key,False) if initial is None else initial)
        self.vars[key]=v
        C.CTkCheckBox(self.panel,text=label,variable=v,font=font(13),text_color=INK,
                      fg_color=ACCENT,hover_color=HOVER,border_color=MUTED,corner_radius=5).pack(anchor="w",padx=12,pady=5)
        return v
    def go(self,n):
        if self.busy: return
        self.save()
        self.step=n
        self.render()
    def render(self):
        for p in (self.nav,self.header,self.body,self.footer):
            for w in p.winfo_children(): w.destroy()
        self.vars={}
        self.panel=self.body
        C.CTkLabel(self.nav,text="Etapas",font=font(12),text_color=MUTED,
                   anchor="w").pack(fill="x",padx=12,pady=(2,9))
        icons=("settings","source","target","options","review")
        for i,title in enumerate(TITLES):
            active=i==self.step
            C.CTkButton(self.nav,text=title,image=self.nav_icons[icons[i]+("_active" if active else "")],
                        compound="left",height=39,corner_radius=8,
                        anchor="w",font=font(14,"bold" if active else "normal"),
                        fg_color=SOFT if active else "transparent",text_color=PURPLE if active else INK,
                        hover_color=SOFT,border_width=0,
                        command=lambda n=i:self.navigate(n)).pack(fill="x",padx=3,pady=2)
        heading=C.CTkFrame(self.header,fg_color="transparent")
        heading.pack(side="left",fill="x",expand=True)
        C.CTkLabel(heading,text=TITLES[self.step],font=font(28,"bold"),text_color=INK,
                   anchor="w").pack(fill="x")
        C.CTkLabel(heading,text=SUBTITLES[self.step],font=font(14),text_color=MUTED,
                   anchor="w").pack(fill="x",pady=(3,4))
        C.CTkButton(self.header,text="Preferências",width=105,height=34,corner_radius=8,
                    fg_color="transparent",hover_color=SOFT,text_color=MUTED,font=font(13),
                    command=self.preferences).pack(side="right",anchor="n",pady=3)
        [self.login_page,self.source_page,self.dest_page,self.options_page,self.review_page][self.step]()
        C.CTkLabel(self.footer,text=f"Etapa {self.step+1} de 5",font=font(12),text_color=MUTED).pack(side="left",padx=2)
        if self.step:
            C.CTkButton(self.footer,text="Voltar",width=86,height=39,corner_radius=10,
                        fg_color=SOFT,text_color=PURPLE,hover_color=EDGE,font=font(13,"bold"),
                        command=lambda:self.go(self.step-1)).pack(side="right",padx=(8,0))
        if 0<self.step<4 or (self.step==0 and self.account):
            C.CTkButton(self.footer,text="Avançar  →",width=122,height=39,corner_radius=10,
                        fg_color=ACCENT,hover_color=HOVER,font=font(13,"bold"),
                        command=lambda:self.navigate(self.step+1)).pack(side="right")
    def navigate(self,n):
        if self.busy: return
        if n>0 and not self.account:
            messagebox.showwarning("Conta","Conecte sua conta primeiro.")
            return
        if n>1 and not self.origin:
            messagebox.showwarning("Origem","Selecione a origem primeiro.")
            return
        self.go(n)
    def login_page(self):
        self.card("Credenciais da API","Use o API ID e o API hash da sua conta de desenvolvedor.")
        self.field_row([("api_id","API ID",False),("api_hash","API hash",True)])
        self.button("Obter credenciais ↗",lambda:webbrowser.open("https://my.telegram.org"))
        self.card("Conta do Telegram")
        self.codevar=tk.StringVar()
        self.passvar=tk.StringVar()
        if self.account:
            C.CTkLabel(self.panel,text=self.account,image=getattr(self,"account_image",None),
                       text_color=INK,font=font(15,"bold")).pack(anchor="w",padx=12,pady=8)
            self.button("Sair da conta",self.logout)
        elif self.auth_stage=="code":
            self.label("Informe o código enviado pelo Telegram.")
            self.auth_entry("Código recebido",self.codevar)
            self.button("Entrar",self.login)
            self.button("Alterar telefone",self.reset_auth)
        elif self.auth_stage=="2fa":
            self.label("Sua conta usa verificação em duas etapas.")
            self.auth_entry("Senha de duas etapas",self.passvar,True)
            self.button("Entrar",self.login)
            self.button("Voltar",self.reset_auth)
        else:
            self.label("Entre com seu telefone para continuar.")
            self.field("phone","Telefone com código do país")
            actions=C.CTkFrame(self.panel,fg_color="transparent")
            actions.pack(fill="x",padx=8,pady=(0,10))
            self.button("Enviar código",self.send_code,actions).pack_configure(side="left",padx=4)
            self.button("Conectar sessão salva",self.connect,actions).pack_configure(side="left",padx=4)
        self.label("As credenciais e a sessão permanecem neste computador.")
    def auth_entry(self,label,var,secret=False):
        self.label(label)
        C.CTkEntry(self.panel,textvariable=var,show="*" if secret else "",height=40,
                   fg_color=INPUT,border_color=EDGE,text_color=INK,corner_radius=8,
                   font=font(14)).pack(fill="x",padx=12,pady=(0,9))
    def reset_auth(self):
        self.save()
        self.auth_stage="phone"
        self.render()
    def preferences(self):
        if self.busy: return
        self.save()
        win=C.CTkToplevel(self)
        win.title("Preferências"); win.geometry("390x260"); win.resizable(False,False)
        win.configure(fg_color=BG); win.transient(self)
        C.CTkLabel(win,text="Preferências",font=font(21,"bold"),text_color=INK).pack(anchor="w",padx=20,pady=(18,10))
        C.CTkLabel(win,text="Aparência",font=font(13),text_color=MUTED).pack(anchor="w",padx=20)
        v=tk.StringVar(value=self.c["theme"])
        def theme(s):
            self.c["theme"]=s
            C.set_appearance_mode({"Sistema":"System","Claro":"Light","Escuro":"Dark"}[s])
            self.profiles.save(self.profile,self.c)
        self.menu(win,["Sistema","Claro","Escuro"],v,theme)
        def profiles():
            win.destroy(); self.profile_dialog()
        for title,fn in [("Perfis e arquivos",profiles),("Abrir pasta de dados",lambda:os.startfile(str(self.rootdir)))]:
            C.CTkButton(win,text=title,fg_color=SOFT,text_color=PURPLE,hover_color=EDGE,
                        font=font(13),command=fn).pack(fill="x",padx=20,pady=4)
    def field_row(self,fields):
        panel=self.panel
        row=C.CTkFrame(panel,fg_color="transparent")
        row.pack(fill="x",padx=4)
        for i,(key,label,secret) in enumerate(fields):
            row.grid_columnconfigure(i,weight=1)
            cell=C.CTkFrame(row,fg_color="transparent")
            cell.grid(row=0,column=i,sticky="ew")
            self.panel=cell
            self.field(key,label,secret)
        self.panel=panel
    def menu(self,parent,values,variable,command=None):
        w=C.CTkOptionMenu(parent,values=values,variable=variable,command=command,
                          fg_color=SOFT,button_color=ACCENT,button_hover_color=HOVER,
                          text_color=INK,dropdown_fg_color=CARD,dropdown_text_color=INK,
                          dropdown_hover_color=SOFT,corner_radius=9,height=36,font=font(13))
        w.pack(anchor="w",padx=12,pady=5)
        return w
    def connect(self):
        self.save()
        try: validate(self.c)
        except ValueError as ex: messagebox.showwarning("Configuração",str(ex)); return
        self.submit(self.worker.engine.connect(self.connection_config()),"connected")
    def connection_config(self):
        return dict(self.c,_profile=self.profile)
    def restore_selection(self):
        sid=self.c.get("origin_id")
        did=self.c.get("destination_id")
        async def restore():
            a=await self.worker.engine.summary(sid) if sid else None
            b=await self.worker.engine.summary(did) if did else None
            return a,b
        if sid: self.submit(restore(),"restored")
    def send_code(self):
        self.save()
        if not self.c["phone"].startswith("+"):
            messagebox.showwarning("Telefone","Inclua o código do país."); return
        try: validate(self.c)
        except ValueError as ex: messagebox.showwarning("Configuração",str(ex)); return
        c=self.connection_config()
        async def send():
            await self.worker.engine.connect(c)
            await self.worker.engine.code(self.c["phone"])
        self.submit(send(),"code_sent")
    def login(self):
        self.save()
        if not self.passvar.get() and not self.codevar.get():
            messagebox.showwarning("Login","Informe o código ou a senha solicitada."); return
        pw=self.passvar.get()
        self.passvar.set("")
        if not self.worker.engine.client:
            messagebox.showwarning("Login","Solicite o código primeiro."); return
        self.submit(self.worker.engine.login(self.c["phone"],self.codevar.get(),pw),"logged")
    def logout(self):
        if self.busy: return
        if messagebox.askyesno("Sair","Encerrar a sessão desta conta?"):
            self.submit(self.worker.engine.logout(),"logged_out")
    def profile_dialog(self):
        self.save()
        win=C.CTkToplevel(self); win.title("Perfis"); win.geometry("370x340"); win.transient(self)
        v=tk.StringVar(value=self.profile)
        C.CTkOptionMenu(win,variable=v,values=list(self.profiles.items) or [self.profile]).pack(pady=10)
        def load():
            try: self.c=self.profiles.load(v.get())
            except OSError: messagebox.showerror("Perfil","Não foi possível abrir as credenciais."); return
            self.profile=v.get(); self.account=""; self.account_image=None
            self.origin=None; self.dest_info=None
            win.destroy(); self.step=0; self.render()
        def duplicate():
            n=simpledialog.askstring("Perfil","Nome do novo perfil",parent=win)
            if n:
                self.profiles.save(n,self.c); self.profile=n; self.account=""; self.account_image=None
                self.origin=None; self.dest_info=None
                win.destroy(); self.step=0; self.render()
        def delete():
            if messagebox.askyesno("Excluir","Excluir o perfil selecionado?",parent=win):
                self.profiles.delete(v.get()); win.destroy()
                self.profile="Padrão"; self.c=self.profiles.load(self.profile); self.render()
        def export():
            p=filedialog.asksaveasfilename(defaultextension=".json",parent=win)
            if p: self.profiles.export(self.profile,self.c,p)
        def imp():
            p=filedialog.askopenfilename(filetypes=[("JSON","*.json")],parent=win)
            if p:
                obj=read_json(p,{})
                c=obj.get("config",{})
                self.c={k:c.get(k,v) for k,v in DEFAULTS.items() if k!="api_hash"}
                self.c["api_hash"]=""
                self.profile=obj.get("name","Importado")
                self.profiles.save(self.profile,self.c); win.destroy(); self.render()
        for s,fn in [("Carregar",load),("Salvar como / duplicar",duplicate),("Excluir",delete),("Exportar sem segredos",export),("Importar",imp)]:
            C.CTkButton(win,text=s,command=fn).pack(pady=4)
    def submit(self,coro,tag):
        self.busy=True
        self.status.configure(text="Aguarde…")
        self.worker.submit(coro,tag)
    def source_page(self):
        self.card("Consultar origem","Cole um link, username ou ID para localizar um grupo.")
        self.button("Atualizar todos os grupos e canais",lambda:self.submit(self.worker.engine.dialogs(),"dialogs"))
        self.field("source_input","Ou cole um link, @username ou ID")
        self.button("Consultar origem",lambda:self.lookup("source_input","source"))
        if self.origin:
            self.card("Origem selecionada")
            self.label(f"Selecionado: {self.origin['title']} · {len(self.origin['topics'])} tópicos · {self.origin['count']} mensagens")
            self.label(self.origin["about"] or "Sem descrição")
        self.list_groups("source")
    def list_groups(self,role):
        self.card("Diretório de conversas","Atualize a lista e pesquise pelo nome ou ID.")
        self.label("Pesquisar grupos e canais")
        search=tk.StringVar()
        C.CTkEntry(self.panel,textvariable=search,placeholder_text="Nome ou ID",height=38,
                   fg_color=INPUT,border_color=EDGE,text_color=INK,corner_radius=9).pack(fill="x",padx=12)
        box=C.CTkScrollableFrame(self.panel,height=200,fg_color=INPUT,corner_radius=10)
        box.pack(fill="x",padx=12,pady=10)
        def draw(*_):
            for w in box.winfo_children(): w.destroy()
            term=search.get().casefold()
            for g in self.groups:
                if term not in (g["title"]+" "+str(g["id"])).casefold(): continue
                members=f" · {g['members']} membros" if g["members"] is not None else ""
                C.CTkButton(box,text=f"{g['title']}   ·   {g['kind']}{members}",anchor="w",
                    fg_color=CARD,hover_color=SOFT,text_color=INK,font=font(13),height=38,corner_radius=8,
                    command=lambda x=g:self.pick(x,role)).pack(fill="x",pady=3)
            if not box.winfo_children():
                C.CTkLabel(box,text="Nenhuma conversa encontrada.",font=font(13),text_color=MUTED).pack(pady=18)
        search.trace_add("write",draw)
        draw()
    def pick(self,g,role):
        self.submit(self.worker.engine.summary(g["id"]),role)
    def lookup(self,key,role):
        val=self.vars[key].get()
        self.submit(self.worker.engine.summary(val),role)
    def dest_page(self):
        self.card("Tipo de destino","Crie um supergrupo ou reutilize uma conversa existente.")
        mode=tk.StringVar(value=self.c.get("dest_mode","Criar novo"))
        self.vars["dest_mode"]=mode
        self.menu(self.panel,["Criar novo","Existente vazio","Mesclar existente"],mode,lambda _:self.refresh())
        if mode.get()=="Criar novo":
            self.card("Dados do supergrupo")
            self.field("dest_title","Nome do novo supergrupo",default=self.c.get("dest_title") or self.origin["title"])
            self.field("dest_about","Descrição",default=self.c.get("dest_about") or self.origin["about"])
            self.label("Visibilidade")
            vis=tk.StringVar(value=self.c.get("visibility","Privado"))
            self.vars["visibility"]=vis
            self.menu(self.panel,["Privado","Público"],vis)
            self.field("username","Username público opcional, sem @")
            self.button("Verificar disponibilidade",self.check_username)
            self.label("Sem username, o grupo será privado.")
        else:
            self.card("Consultar destino")
            if mode.get()=="Mesclar existente":
                self.label("A mesclagem pode duplicar conteúdo já existente no destino.")
            self.field("dest_input","Link, @username ou ID do destino")
            self.button("Consultar destino",lambda:self.lookup("dest_input","destination"))
            self.button("Atualizar lista",lambda:self.submit(self.worker.engine.dialogs(),"dialogs"))
            if self.dest_info: self.label("Selecionado: "+self.dest_info["title"])
            self.list_groups("destination")
    def refresh(self):
        self.save()
        self.render()
    def check_username(self):
        name=self.vars["username"].get().strip().lstrip("@")
        if not name:
            messagebox.showinfo("Username","Informe um username."); return
        self.submit(self.worker.engine.available(name),"available")
    def options_page(self):
        self.topicvars={}
        self.card("Conteúdo e estrutura","Escolha quais recursos serão preservados.")
        for k,label in [("structure","Copiar foto e configurações do grupo"),("topics","Copiar todos os tópicos"),
                        ("replies","Preservar respostas"),("pinned","Fixar mensagens correspondentes"),
                        ("header","Adicionar autor e data ao texto"),("invite","Gerar link de convite"),
                        ("admins","Promover administradores já presentes no destino"),
                        ("members_csv","Exportar membros e administradores em CSV"),
                        ("sync","Sincronizar novas mensagens após a cópia"),
                        ("edits","Sincronizar edições"),("deletes","Sincronizar exclusões")]:
            if k=="invite": self.card("Pessoas e sincronização")
            v=self.check(k,label)
            if k=="topics":
                v.trace_add("write",lambda *_:self.after_idle(self.refresh) if self.step==3 else None)
        self.label("Nenhum membro será adicionado automaticamente.")
        self.card("Mensagens","Defina o modo e os tipos de conteúdo.")
        self.label("Modo de cópia")
        v=tk.StringVar(value=self.c["mode"]); self.vars["mode"]=v
        self.menu(self.panel,["Fiel","Encaminhar","Reupload completo"],v)
        self.label("Tipos de mensagem")
        self.typevars={}
        for t in TYPES:
            v=tk.BooleanVar(value=t in self.c["types"])
            self.typevars[t]=v
            self.check_option(t,v)
        if self.origin and self.origin["topics"] and not self.c["topics"]:
            self.card("Tópicos selecionados")
            self.topicvars={}
            for t in self.origin["topics"]:
                v=tk.BooleanVar(value=self.selected.get(t["id"],True))
                self.topicvars[t["id"]]=v
                self.check_option(t["title"],v)
            self.button("Selecionar todos",lambda:[v.set(True) for v in self.topicvars.values()])
            self.button("Selecionar nenhum",lambda:[v.set(False) for v in self.topicvars.values()])
        self.button("Atualizar seleção de tópicos",self.refresh)
        self.card("Filtros e velocidade","Limites opcionais para o histórico e os envios.")
        for k,label in [("start_date","Data inicial AAAA-MM-DD (opcional)"),("end_date","Data final AAAA-MM-DD (opcional)"),
                        ("min_id","ID mínimo (0 = sem limite)"),("max_id","ID máximo (0 = sem limite)"),
                        ("last","Últimas N mensagens (0 = todas)"),("delay","Intervalo entre envios em segundos"),
                        ("batch","Tamanho do lote"),("retries","Tentativas")]:
            self.field(k,label)
    def check_option(self,label,v):
        C.CTkCheckBox(self.panel,text=label,variable=v,font=font(13),text_color=INK,
                      fg_color=ACCENT,hover_color=HOVER,border_color=MUTED,corner_radius=5).pack(anchor="w",padx=12,pady=4)
    def review_page(self):
        self.card("Resumo da operação","Verifique os grupos e as opções escolhidas.")
        self.label("Origem: "+self.origin["title"])
        self.label("Destino: "+(self.c.get("dest_title","") if self.c.get("dest_mode","Criar novo")=="Criar novo"
                              else (self.dest_info or {}).get("title","Não selecionado")))
        self.label(f"Modo: {self.c['mode']} · {len(self.c['types'])} tipos de mensagem")
        if self.origin["topics"]:
            names=[t["title"] for t in self.origin["topics"] if self.c["topics"] or self.selected.get(t["id"],True)]
            self.label("Tópicos de destino: " + ", ".join(names),wraplength=850)
        self.label("O Telegram não preserva IDs, datas originais, visualizações ou reações de terceiros.",wraplength=850)
        self.label("A simulação lê o histórico e não envia mensagens. A cópia exige sua confirmação.")
        self.card("Execução","Simule a operação ou confirme o envio.")
        self.button("Simular",lambda:self.execute(True))
        self.button("Clonar agora",lambda:self.execute(False))
        self.progress=C.CTkProgressBar(self.panel,mode="determinate",progress_color=ACCENT,
                                       fg_color=INPUT,height=10)
        self.progress.pack(fill="x",padx=12,pady=8)
        self.progress.set(0)
        self.counter=self.label("Aguardando execução")
        row=C.CTkFrame(self.panel,fg_color="transparent"); row.pack(fill="x")
        for name,fn in [("Pausar",self.pause),("Retomar",self.resume),("Cancelar",self.cancel)]:
            C.CTkButton(row,text=name,width=90,height=34,corner_radius=8,fg_color=SOFT,
                        text_color=PURPLE,hover_color=EDGE,command=fn).pack(side="left",padx=4)
        self.card("Registro ao vivo")
        self.logbox=C.CTkTextbox(self.panel,height=180,fg_color=INPUT,text_color=INK,
                                 border_color=EDGE,border_width=1,corner_radius=10,font=font(12))
        self.logbox.pack(fill="x",padx=12,pady=10)
    def save(self):
        for k,v in self.vars.items():
            val=v.get()
            if k=="delay":
                try: val=float(val)
                except ValueError: continue
            if k in ("retries","batch","min_id","max_id","last"):
                try: val=int(val)
                except ValueError: continue
            self.c[k]=val
        if self.step==3 and hasattr(self,"typevars"):
            self.c["types"]=[k for k,v in self.typevars.items() if v.get()]
            if hasattr(self,"topicvars"):
                self.selected={k:v.get() for k,v in self.topicvars.items()}
                if self.topicvars:
                    self.c["selected_topics"]=[k for k,v in self.selected.items() if v]
        self.profiles.save(self.profile,self.c)
        write_json(self.rootdir / "active.json",{"profile":self.profile})
    def execute(self,dry):
        if self.busy: return
        self.save()
        from datetime import date
        try:
            for k in ("start_date","end_date"):
                if self.c[k]: date.fromisoformat(self.c[k])
            if self.c["delay"]<0 or self.c["retries"]<0 or self.c["batch"]<1:
                raise ValueError("Intervalo, tentativas ou lote inválidos.")
            if self.c["min_id"]<0 or self.c["max_id"]<0 or self.c["last"]<0:
                raise ValueError("IDs e quantidade devem ser positivos.")
            if not self.c["types"]: raise ValueError("Selecione pelo menos um tipo.")
            if self.c["mode"]=="Encaminhar" and self.c["header"]:
                raise ValueError("Desmarque o cabeçalho para usar o modo Encaminhar.")
        except ValueError as ex:
            messagebox.showwarning("Opções",str(ex)); return
        new=self.c.get("dest_mode","Criar novo")=="Criar novo"
        if not dry and not new and not self.dest_info:
            messagebox.showwarning("Destino","Selecione o destino."); return
        if not dry and new and not self.c.get("dest_title","").strip():
            messagebox.showwarning("Destino","Informe o nome do novo grupo."); return
        if not dry and new and self.c.get("visibility","Privado")=="Público" and not self.c.get("username","").strip():
            messagebox.showwarning("Destino","Informe um username para o grupo público."); return
        destname=self.c.get("dest_title","") if new else (self.dest_info or {}).get("title","")
        if not dry and not messagebox.askyesno("Confirmar envio",
            f"Copiar de «{self.origin['title']}» para «{destname}»?\nConfirme que você tem permissão para copiar este conteúdo." +
            ("\nExclusões na origem serão aplicadas ao destino." if self.c["sync"] and self.c["deletes"] else "")):
            return
        self.control=Control()
        c=dict(self.c)
        selected=None if c["topics"] else {k for k,v in self.selected.items() if v} | {1}
        src=self.origin["id"]
        dst=(self.dest_info or {}).get("id")
        async def run():
            if not dry and new:
                dstid=await self.worker.engine.create(c["dest_title"],c.get("dest_about",""),
                    bool(self.origin["topics"]),c.get("username","").strip().lstrip("@"))
                self.events.put(("created",dstid))
                if c.get("visibility","Privado")=="Público" and c.get("username","").strip():
                    try:
                        from telethon import functions as F
                        ent=await self.worker.engine.resolve(dstid)
                        await self.worker.engine.client(F.channels.UpdateUsernameRequest(ent,c["username"].strip().lstrip("@")))
                    except Exception as ex:
                        self.events.put(("log","Username não definido: "+type(ex).__name__))
            else: dstid=dst
            cl=Cloner(self.worker.engine,c,lambda tag,val:self.events.put((tag,val)),self.control)
            await cl.run(src,dstid,selected,dry)
            if not dry:
                await self.worker.engine.after_copy(src,dstid,c,lambda s:self.events.put(("log",s)))
                if c["sync"]:
                    await cl.sync(src,dstid,selected)
            return dry
        self.progress.configure(mode="indeterminate")
        self.progress.start()
        self.submit(run(),"finished")
    def pause(self):
        if self.control: self.control.running.clear()
    def resume(self):
        if self.control: self.control.running.set()
    def cancel(self):
        if self.control:
            self.control.cancelled.set(); self.control.running.set()
    def poll(self):
        try:
            while True:
                tag,val=self.events.get_nowait()
                if tag not in ("log","progress","report","created"):
                    self.busy=False
                    self.status.configure(text=self.account or "Desconectado")
                if tag in ("connected","logged"):
                    if val=="2FA":
                        self.auth_stage="2fa"
                        self.render()
                    elif val:
                        self.account=val
                        self.auth_stage="connected"
                        self.status.configure(text=val)
                        self.worker.submit(self.worker.engine.photo(),"photo")
                        self.render()
                        self.restore_selection()
                    else: self.status.configure(text="Sessão não autenticada")
                elif tag=="photo":
                    if val:
                        try:
                            self.account_image=C.CTkImage(Image.open(io.BytesIO(val)),size=(56,56))
                            if self.step==0: self.render()
                        except (OSError,ValueError): pass
                elif tag=="code_sent":
                    self.auth_stage="code"
                    self.render()
                elif tag=="logged_out":
                    self.account=""; self.origin=None; self.dest_info=None; self.groups=[]
                    self.auth_stage="phone"
                    self.account_image=None; self.step=0; self.render()
                elif tag=="dialogs":
                    self.groups=val; self.render()
                elif tag in ("source","destination"):
                    if tag=="source":
                        self.origin=val; self.selected={t["id"]:True for t in val["topics"]}; self.dest_info=None
                        self.c.pop("selected_topics",None)
                        self.c["origin_id"]=val["id"]; self.c.pop("destination_id",None)
                        self.c["dest_title"]=val["title"]; self.c["dest_about"]=val["about"]
                    else:
                        self.dest_info=val
                        self.c["destination_id"]=val["id"]
                    self.render()
                elif tag=="restored":
                    self.origin,self.dest_info=val
                    if self.origin:
                        saved=self.c.get("selected_topics")
                        self.selected={t["id"]:saved is None or t["id"] in saved for t in self.origin["topics"]}
                    self.render()
                elif tag=="available":
                    messagebox.showinfo("Username","Disponível." if val else "Indisponível.")
                elif tag=="created":
                    self.c["dest_mode"]="Existente vazio"; self.c["dest_input"]=str(val)
                    self.dest_info={"id":val,"title":self.c["dest_title"]}
                    self.c["destination_id"]=val
                    self.profiles.save(self.profile,self.c)
                elif tag in ("log","report"):
                    line=val if tag=="log" else "Relatório salvo em "+val
                    logging.info("%s",line)
                    if self.step==4:
                        self.logbox.insert("end",line+"\n"); self.logbox.see("end")
                elif tag=="progress" and self.step==4:
                    n,s,t,total,tn,tt=val
                    if total:
                        self.progress.stop()
                        self.progress.configure(mode="determinate")
                        self.progress.set(min(1,n/total))
                    eta=f" · restante ~{int(max(0,total-n)/s)} s" if total and s else ""
                    self.counter.configure(text=f"{n}/{total or '?'} mensagens · {s}/s · tópico {t}: {tn}/{tt or '?'}{eta}")
                elif tag in ("finished","cancelled","failure"):
                    if self.step==4:
                        self.progress.stop(); self.progress.set(1 if tag=="finished" else 0)
                    if tag=="failure":
                        logging.error("Falha: %s",val)
                        messagebox.showerror("Falha",val)
                    elif tag=="finished":
                        messagebox.showinfo("Concluído","Simulação concluída." if val else "Cópia concluída. Consulte o relatório.")
        except queue.Empty: pass
        self.after(100,self.poll)
    def close(self):
        if self.busy:
            messagebox.showwarning("Em andamento","Cancele ou aguarde a operação antes de fechar.")
            return
        try:
            self.save()
        except Exception:
            logging.exception("Falha ao salvar configurações")
        try:
            self.worker.close()
        finally:
            self.destroy()
