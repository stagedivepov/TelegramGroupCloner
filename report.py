import csv
from collections import Counter
from datetime import datetime

class Report:
    def __init__(self):
        self.counts = Counter()
        self.issues = []
    def add(self, topic, status, detail=""):
        self.counts[(str(topic), status)] += 1
        if detail:
            self.issues.append((str(topic), status, detail))
    def note(self, detail):
        self.issues.append(("Geral","Limitação",detail))
    def save(self, folder):
        path = folder / ("relatorio-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".csv")
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Tópico","Status","Total"])
            for (topic,status), n in self.counts.items():
                w.writerow([topic,status,n])
            w.writerow([])
            w.writerow(["Tópico","Status","Detalhe"])
            w.writerows(self.issues)
        return path
