import logging
import sys
from config import data_dir

def main():
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("GroupCloner.Desktop.1")
    except (AttributeError,OSError): pass
    logging.basicConfig(filename=data_dir() / "groupcloner.log", encoding="utf-8",
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if sys.stdout is None or sys.stderr is None:
        stream = open(data_dir() / "interface.log", "a", encoding="utf-8", buffering=1)
        if sys.stdout is None: sys.stdout = stream
        if sys.stderr is None: sys.stderr = stream
    # Telethon debug output can contain message contents.
    logging.getLogger("telethon").setLevel(logging.WARNING)
    try:
        from gui import App
        App().mainloop()
        logging.info("Interface encerrada.")
    except Exception:
        logging.exception("Falha na inicialização")
        from tkinter import messagebox
        messagebox.showerror("Group Cloner","Falha ao iniciar. Consulte a pasta de dados do programa.")
        sys.exit(1)

if __name__ == "__main__":
    main()
