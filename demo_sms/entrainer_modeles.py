# Entraîne et enregistre les 2 IA qui ont besoin d'un entraînement : A (régression logistique) et B (DistilBERT).
# Tout est fait exactement comme dans le notebook final (mêmes données, même découpage, même graine de hasard),
# donc les modèles enregistrés sont les mêmes que ceux de la mesure officielle.
# À lancer UNE seule fois, PC branché : environ 25 minutes (surtout DistilBERT).
# Le chatbot C (Qwen2.5 avec Ollama) n'a pas besoin d'entraînement.
import ctypes
import os
import time
from pathlib import Path

if os.name == "nt":  # Windows : empêche la mise en veille du PC pendant l'entraînement
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)

import joblib
import pandas as pd
import torch
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score
from sklearn.model_selection import train_test_split
from transformers import AutoModelForSequenceClassification, AutoTokenizer
from transformers.utils import logging as journal_transformers

URL_DONNEES = "https://raw.githubusercontent.com/justmarkham/pycon-2016-tutorial/master/data/sms.tsv"
NOM_BERT = "distilbert-base-uncased"
DOSSIER = Path(__file__).resolve().parent / "modeles"
torch.manual_seed(42)  # même graine que le notebook : DistilBERT sera le même que pendant la mesure
DOSSIER.mkdir(exist_ok=True)
journal_transformers.set_verbosity_error()  # cache les messages techniques normaux de Transformers
journal_transformers.disable_progress_bar()
debut_total = time.perf_counter()

# ---------- Les données (comme dans le notebook) ----------
data = pd.read_csv(URL_DONNEES, sep="\t", header=None, names=["label", "sms"], quoting=3)
data["label"] = (data["label"] == "spam").astype(int)
data = data.drop_duplicates(subset="sms").reset_index(drop=True)
x_train, x_test, y_train, y_test = train_test_split(
    data["sms"].tolist(), data["label"].tolist(), test_size=0.2, stratify=data["label"], random_state=42
)
print(len(x_train), "SMS pour entraîner,", len(x_test), "SMS pour tester")

# ---------- IA A : régression logistique (quelques secondes) ----------
vect = TfidfVectorizer()
logreg = LogisticRegression(max_iter=1000, class_weight="balanced")
logreg.fit(vect.fit_transform(x_train), y_train)
joblib.dump((vect, logreg), DOSSIER / "regression_logistique.joblib")
exactitude_a = accuracy_score(y_test, logreg.predict(vect.transform(x_test)))
print(f"A enregistrée : exactitude {exactitude_a * 100:.1f} % (mesure officielle : 97,6 %)".replace(".", ",", 1))


# ---------- IA B : DistilBERT (environ 25 minutes) ----------
def lots(liste, taille):
    return [liste[i:i + taille] for i in range(0, len(liste), taille)]


tok = AutoTokenizer.from_pretrained(NOM_BERT)
bert = AutoModelForSequenceClassification.from_pretrained(NOM_BERT, num_labels=2, dtype=torch.float32)
optim = torch.optim.AdamW(bert.parameters(), lr=5e-5)
bert.train()
print("Entraînement de DistilBERT : environ 25 minutes, ne ferme pas cette fenêtre...")
for e in range(2):
    total = 0
    for xb, yb in zip(lots(x_train, 32), lots(y_train, 32)):
        entree = tok(xb, padding=True, truncation=True, max_length=64, return_tensors="pt")
        perte = bert(**entree, labels=torch.tensor(yb)).loss
        perte.backward()
        optim.step()
        optim.zero_grad()
        total += perte.item()
    print("epoch", e + 1, "perte moyenne", round(total / len(lots(x_train, 32)), 4))
bert.eval()

predictions = []
with torch.no_grad():
    for xb in lots(x_test, 32):
        entree = tok(xb, padding=True, truncation=True, max_length=64, return_tensors="pt")
        predictions += bert(**entree).logits.argmax(dim=1).tolist()
bert.save_pretrained(DOSSIER / "distilbert_sms")
tok.save_pretrained(DOSSIER / "distilbert_sms")
print(f"B enregistrée : exactitude {accuracy_score(y_test, predictions) * 100:.1f} % (mesure officielle : 98,6 %)".replace(".", ",", 1))

print(f"Terminé en {(time.perf_counter() - debut_total) / 60:.0f} min. Tu peux maintenant lancer la démo : 2_lancer_la_demo.bat")
