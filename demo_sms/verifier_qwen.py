# Vérification du chatbot C (Qwen2.5 dans Ollama) : répond-il encore comme pendant la mesure officielle du 16 novembre ?
# On lui pose exactement la même question que dans le notebook, sur les mêmes SMS, et on compare.
# À lancer avec 3_verifier_qwen.bat (environ 3 minutes). Ferme la démo avant.
import os
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests
from sklearn.model_selection import train_test_split

URL_DONNEES = "https://raw.githubusercontent.com/justmarkham/pycon-2016-tutorial/master/data/sms.tsv"
OLLAMA = "http://localhost:11434"  # la même adresse que dans le notebook
NOM_LLM = "qwen2.5:0.5b"
NB_SMS = 50  # les 50 premiers des 200 SMS du poster
FICHIER = Path(__file__).resolve().parent / "verification_qwen.txt"
details = []


def demander(sms):
    """Exactement la fonction du notebook (cellule 31). Renvoie la réponse brute, le temps total et le temps dans Ollama."""
    donnees = {
        "model": NOM_LLM,
        "prompt": "Classify this SMS as spam or ham (normal message). "
                  "Answer with only one word: spam or ham.\nSMS: " + str(sms),
        "stream": False,
        "options": {"temperature": 0, "num_predict": 5},
    }
    debut = time.perf_counter()
    reponse = requests.post(OLLAMA + "/api/generate", json=donnees, timeout=120)
    reponse.raise_for_status()
    total = time.perf_counter() - debut
    resultat = reponse.json()
    return resultat["response"].strip().lower(), total, resultat.get("total_duration", 0) / 1e9


def fr(nombre):
    return f"{nombre:.2f}".replace(".", ",")


def lu(texte):
    return "spam" if "spam" in texte else "ham"  # même règle de lecture que le notebook


def ollama_repond():
    try:
        return requests.get(OLLAMA + "/api/version", timeout=10).ok
    except requests.RequestException:
        return False


def trouver_ollama():
    chemin = shutil.which("ollama")
    if chemin is None:
        defaut = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
        chemin = str(defaut) if defaut.exists() else None
    return chemin


print("VÉRIFICATION DU CHATBOT C (Qwen2.5 dans Ollama) : environ 3 minutes...")
print()
programme = trouver_ollama()
if not ollama_repond() and programme:
    subprocess.Popen([programme, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        time.sleep(0.5)
        if ollama_repond():
            break
if not ollama_repond():
    raise SystemExit("Ollama ne répond pas. Est-il bien installé ?")

# 0) Versions : Ollama et Qwen ont-ils changé depuis le 16 novembre ?
version = requests.get(OLLAMA + "/api/version", timeout=10).json().get("version", "?")
date_programme = datetime.fromtimestamp(os.path.getmtime(programme)).strftime("%Y-%m-%d") if programme else "?"
modeles = {m["name"]: m for m in requests.get(OLLAMA + "/api/tags", timeout=10).json()["models"]}
if NOM_LLM not in modeles:
    raise SystemExit(f"Qwen n'est pas installé : tape  ollama pull {NOM_LLM}")
qwen = modeles[NOM_LLM]
print(f"Ollama version {version} (programme du {date_programme})  |  "
      f"Qwen du {qwen.get('modified_at', '?')[:10]}, empreinte {qwen.get('digest', '?')[:12]}")

# 1) Le test rapide du notebook (cellule 35), avec Qwen fraîchement chargé comme le 16 novembre
requests.post(OLLAMA + "/api/generate", json={"model": NOM_LLM, "keep_alive": 0}, timeout=60)  # on décharge Qwen
time.sleep(2)
test = [("bibliothèque", "Hey, are we still meeting at the library at 6?"),
        ("colis", "URGENT! Your parcel is blocked. Pay 1.99 GBP now at this link to receive it")]
reponses = [demander(sms)[0] for _, sms in test]
details += [f"test du notebook | {nom} | réponse « {r} »" for (nom, _), r in zip(test, reponses)]
print()
print("1) Test du notebook   le 16 nov. : bibliothèque -> ham,  colis -> spam")
print(f"                      aujourd'hui : bibliothèque -> {lu(reponses[0])}, colis -> {lu(reponses[1])}")

# 2) Les 4 exemples de la page
exemples = [("Spam de 2011", "spam", "WINNER!! You have won a £1000 prize. Txt CLAIM to 81010 now"),
            ("Message normal", "ham", "Hey, are we still meeting at the library at 6?"),
            ("Arnaque récente", "spam", "URGENT! Your parcel is blocked. Pay 1.99 GBP now at this link to receive it"),
            ("Arnaque en français", "spam", "Votre colis est bloqué. Payez 1,99 € maintenant sur ce lien pour le recevoir.")]
print("2) Exemples de la page :")
for nom, vrai, sms in exemples:
    texte = demander(sms)[0]
    details.append(f"exemple | {nom} | vrai : {vrai} | réponse « {texte} »")
    print(f"     {nom:20} -> « {texte} »  ({'juste' if lu(texte) == vrai else 'faux'})")

# 3) Les 50 premiers SMS du poster (mêmes données, même découpage que le notebook)
data = pd.read_csv(URL_DONNEES, sep="\t", header=None, names=["label", "sms"], quoting=3)
data["label"] = (data["label"] == "spam").astype(int)
data = data.drop_duplicates(subset="sms").reset_index(drop=True)
_, x_test, _, y_test = train_test_split(data["sms"].tolist(), data["label"].tolist(),
                                        test_size=0.2, stratify=data["label"], random_state=42)
nb_ham = justes = 0
temps_total = temps_ollama = 0.0
for sms, vrai in zip(x_test[:NB_SMS], y_test[:NB_SMS]):
    texte, total, calcul = demander(sms)
    nb_ham += lu(texte) == "ham"
    justes += (lu(texte) == "spam") == (vrai == 1)
    temps_total += total
    temps_ollama += calcul
    details.append(f"poster | vrai : {'spam' if vrai else 'ham'} | réponse « {texte} » | {total:.2f} s | {sms}")
print(f"3) Les {NB_SMS} premiers SMS du poster : {nb_ham} x « ham », {NB_SMS - nb_ham} x « spam »"
      f"   (poster : 62 % de « ham »)")
print(f"     bonnes réponses : {round(100 * justes / NB_SMS)} %   (poster : 60 %)")

# 4) Le temps : calcul dans Ollama, ou connexion ?
connexion = []
for adresse in ("http://localhost:11434", "http://127.0.0.1:11434"):
    debut = time.perf_counter()
    for _ in range(3):
        requests.get(adresse + "/api/version", timeout=10)
    connexion.append((time.perf_counter() - debut) / 3)
print(f"4) Temps par SMS : {fr(temps_total / NB_SMS)} s, dont {fr(temps_ollama / NB_SMS)} s de calcul dans Ollama"
      f"   (poster : 2,40 s)")
print(f"     connexion à Ollama : localhost {fr(connexion[0])} s | 127.0.0.1 {fr(connexion[1])} s")

FICHIER.write_text("\n".join([f"Ollama {version} (programme du {date_programme}) | Qwen {qwen.get('digest', '?')[:12]}"] + details),
                   encoding="utf-8")
print()
print("Fini. Envoie une capture de cette fenêtre (et le fichier verification_qwen.txt si tu peux).")
