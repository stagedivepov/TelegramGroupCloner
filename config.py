import json
import os
from pathlib import Path

DEFAULTS = dict(api_id="", api_hash="", phone="", theme="Sistema", delay=1.5,
                retries=3, batch=100, mode="Fiel", header=False, structure=True,
                topics=True, replies=True, pinned=True, sync=False, edits=True,
                deletes=False, invite=False, admins=False, members_csv=False, start_date="", end_date="",
                min_id=0, max_id=0, last=0, types=["Texto","Foto","Vídeo","Documento",
                "Áudio","Voz","Sticker","GIF","Enquete","Localização","Contato"])

def data_dir():
    p = Path(os.environ.get("APPDATA", str(Path.home()))) / "GroupCloner"
    p.mkdir(parents=True, exist_ok=True)
    return p

def validate(c):
    if not str(c.get("api_id","")).isdigit() or int(c["api_id"]) <= 0:
        raise ValueError("Informe um api_id numérico válido.")
    if len(str(c.get("api_hash",""))) != 32 or any(x not in "0123456789abcdefABCDEF" for x in c["api_hash"]):
        raise ValueError("O api_hash deve conter 32 caracteres hexadecimais.")

def read_json(path, fallback):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return fallback

def write_json(path, value):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)

def crypt(value, decrypt=False):
    """Windows DPAPI binds credentials to the current Windows user."""
    import ctypes
    from ctypes import wintypes
    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_byte))]
    raw = bytes(value)
    buf = ctypes.create_string_buffer(raw)
    src = Blob(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    dst = Blob()
    dll = ctypes.windll.crypt32
    fn = dll.CryptUnprotectData if decrypt else dll.CryptProtectData
    fn.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                   ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):
        raise OSError("Não foi possível proteger as credenciais com o Windows.")
    try:
        return ctypes.string_at(dst.data, dst.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(dst.data, ctypes.c_void_p))

class Profiles:
    def __init__(self, root):
        self.path = Path(root) / "profiles.json"
        self.items = read_json(self.path, {})
    def save(self, name, config):
        import base64
        c = dict(config)
        secret = c.pop("api_hash", "")
        c["protected_hash"] = base64.b64encode(crypt(secret.encode())).decode() if secret else ""
        self.items[name] = c
        write_json(self.path, self.items)
    def load(self, name):
        import base64
        c = dict(DEFAULTS, **self.items.get(name, {}))
        secret = c.pop("protected_hash", "")
        c["api_hash"] = crypt(base64.b64decode(secret), True).decode() if secret else ""
        return c
    def delete(self, name):
        self.items.pop(name, None)
        write_json(self.path, self.items)
    def export(self, name, config, path):
        c = dict(config)
        c.pop("api_hash", None)
        c.pop("phone", None)
        write_json(path, {"name": name, "config": c})
