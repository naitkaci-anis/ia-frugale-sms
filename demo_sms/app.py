# Démo de la soutenance : on écrit un SMS, et les 3 IA disent si c'est un spam, avec le temps et l'énergie.
# Lancer : double-clic sur 2_lancer_la_demo.bat (ou « python app.py »). La page s'ouvre toute seule,
# et Ollama (pour l'IA C) est démarré automatiquement s'il n'est pas déjà ouvert.
# Avant : avoir lancé entrainer_modeles.py une fois.
# Rien à installer en plus : seulement la bibliothèque standard de Python et les paquets du notebook.
import ctypes
import json
import os
import shutil
import subprocess
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

if os.name == "nt":  # Windows : l'écran et le PC ne se mettent pas en veille tant que la démo est ouverte
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000002)

DOSSIER = Path(__file__).resolve().parent
MODELES = DOSSIER / "modeles"
OLLAMA = "http://127.0.0.1:11434"  # pas « localhost » : sous Windows, il ajoute ≈ 2 s d'attente à chaque question
NOM_LLM = "qwen2.5:0.5b"
PUISSANCE_W = 25                    # puissance moyenne du PC mesurée par CodeCarbon (la même pour les 3 IA)
CO2_G_PAR_KWH = 56                  # électricité française
REPETITIONS = {"A": 100, "B": 3, "C": 1}  # A et B sont très rapides : on répète et on garde la moyenne

if not (MODELES / "regression_logistique.joblib").exists() or not (MODELES / "distilbert_sms").exists():
    print("Les IA A et B ne sont pas encore enregistrées.")
    print("Lance d'abord 1_entrainer_les_modeles.bat (une seule fois, environ 25 minutes).")
    raise SystemExit(1)

print("Chargement des IA (environ 30 secondes)...")
import joblib  # noqa: E402  (chargés après le contrôle ci-dessus, car ils sont longs à importer)
import requests  # noqa: E402
import torch  # noqa: E402
from transformers import AutoModelForSequenceClassification, AutoTokenizer  # noqa: E402
from transformers.utils import logging as journal_transformers  # noqa: E402

journal_transformers.set_verbosity_error()  # cache les messages techniques normaux de Transformers
journal_transformers.disable_progress_bar()

vect, logreg = joblib.load(MODELES / "regression_logistique.joblib")
tok = AutoTokenizer.from_pretrained(MODELES / "distilbert_sms")
bert = AutoModelForSequenceClassification.from_pretrained(MODELES / "distilbert_sms", dtype=torch.float32)
bert.eval()


# ---------- Les 3 IA : chacune renvoie 1 (spam) ou 0 (normal) ----------
def ia_a(sms):
    return int(logreg.predict(vect.transform([sms]))[0]), {}


def ia_b(sms):
    with torch.no_grad():
        entree = tok([sms], padding=True, truncation=True, max_length=64, return_tensors="pt")
        return int(bert(**entree).logits.argmax(dim=1)[0]), {}


def ia_c(sms):
    # exactement la même question que dans le notebook
    donnees = {
        "model": NOM_LLM,
        "prompt": "Classify this SMS as spam or ham (normal message). "
                  "Answer with only one word: spam or ham.\nSMS: " + sms,
        "stream": False,
        "keep_alive": "2h",  # garde Qwen en mémoire pendant la soutenance
        "options": {"temperature": 0, "num_predict": 5},
    }
    reponse = requests.post(OLLAMA + "/api/generate", json=donnees, timeout=120)
    reponse.raise_for_status()
    resultat = reponse.json()
    texte = resultat["response"].strip().lower()
    calcul_s = resultat.get("total_duration", 0) / 1e9  # temps passé dans Ollama lui-même
    return (1 if "spam" in texte else 0), {"reponse_brute": texte, "calcul_ollama_s": calcul_s}


IA = {"A": ia_a, "B": ia_b, "C": ia_c}


def analyser(code, sms):
    """Pose la question à une IA, mesure le temps et en déduit l'énergie et le CO2."""
    debut = time.perf_counter()
    for _ in range(REPETITIONS[code]):
        classe, details = IA[code](sms)
    duree_s = (time.perf_counter() - debut) / REPETITIONS[code]
    energie_wh = duree_s * PUISSANCE_W / 3600        # énergie = puissance x temps
    co2_g = energie_wh / 1000 * CO2_G_PAR_KWH        # CO2 = énergie (kWh) x facteur carbone
    verdict = "spam" if classe == 1 else "ham"
    ligne = f"{code} : {verdict:4} en {duree_s * 1000:9.2f} ms"
    if code == "C":
        ligne += f"  (dont {details['calcul_ollama_s'] * 1000:.0f} ms de calcul dans Ollama)"
    print(ligne)
    return {"verdict": verdict, "temps_ms": duree_s * 1000, "energie_wh": energie_wh, "co2_g": co2_g, **details}


# ---------- Ollama : la démo le démarre toute seule, puis charge Qwen ----------
verrou_ollama = threading.Lock()
reveil = threading.Lock()
ollama_demo = None      # le « ollama serve » lancé par la démo : il s'arrête quand on ferme la fenêtre noire
qwen_reveille = False


def ollama_repond():
    try:
        return requests.get(OLLAMA + "/api/version", timeout=10).ok
    except requests.RequestException:
        return False


def trouver_ollama():
    """Chemin du programme Ollama (installé avec l'application Ollama), ou None s'il n'est pas installé."""
    chemin = shutil.which("ollama")
    if chemin is None:
        defaut = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
        chemin = str(defaut) if defaut.exists() else None
    return chemin


def demarrer_ollama():
    """Si Ollama n'est pas déjà ouvert, on le lance en arrière-plan, sans fenêtre. Renvoie True s'il répond."""
    global ollama_demo
    with verrou_ollama:
        if ollama_repond():
            return True
        programme = trouver_ollama()
        if programme is None:
            return False
        if ollama_demo is None or ollama_demo.poll() is not None:
            ollama_demo = subprocess.Popen([programme, "serve"], stdin=subprocess.DEVNULL,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        limite = time.time() + 30
        while time.time() < limite:
            time.sleep(0.5)
            if ollama_repond():
                return True
        return False


def reveiller_qwen():
    """Le 1er appel à Qwen est lent (il se charge en mémoire) : on le fait avant la démo."""
    global qwen_reveille
    with reveil:
        try:
            ia_c("See you at the library at 6")
            qwen_reveille = True
        except (requests.RequestException, ValueError, KeyError):
            pass
    return qwen_reveille


def etat_c(lancer=True):
    """Où en est C ? prete, chargement (Qwen se charge), demarrage (Ollama démarre), ollama_absent ou modele_absent.
    Avec lancer=True, on démarre Ollama ou on charge Qwen si besoin (en arrière-plan)."""
    try:
        installes = [m["name"] for m in requests.get(OLLAMA + "/api/tags", timeout=10).json()["models"]]
    except (requests.RequestException, ValueError, KeyError):
        if trouver_ollama() is None:
            return "ollama_absent"
        if lancer and not verrou_ollama.locked():
            threading.Thread(target=demarrer_ollama, daemon=True).start()
        return "demarrage"
    if NOM_LLM not in installes:
        return "modele_absent"
    try:
        en_memoire = NOM_LLM in [m["name"] for m in requests.get(OLLAMA + "/api/ps", timeout=10).json()["models"]]
    except (requests.RequestException, ValueError, KeyError):
        en_memoire = qwen_reveille  # vieille version d'Ollama : on se fie au réveil
    if en_memoire:
        return "prete"
    if lancer and not reveil.locked():
        threading.Thread(target=reveiller_qwen, daemon=True).start()
    return "chargement"


# ---------- Le petit serveur web : il envoie la page et répond aux questions de la page ----------
class Serveur(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.envoyer(200, (DOSSIER / "page.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/etat":
            self.envoyer_json(200, {"A": "prete", "B": "prete", "C": etat_c()})
        else:
            self.envoyer(404, "Page introuvable".encode("utf-8"), "text/plain; charset=utf-8")

    def do_POST(self):
        corps = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        code = self.path.removeprefix("/analyser/")
        if code not in IA:
            return self.envoyer_json(404, {"erreur": "IA inconnue."})
        try:
            sms = str(json.loads(corps or b"{}").get("sms", "")).strip()
        except (ValueError, AttributeError):
            sms = ""
        if not sms:
            return self.envoyer_json(400, {"erreur": "Le SMS est vide."})
        try:
            self.envoyer_json(200, analyser(code, sms))
        except requests.HTTPError as erreur:
            if erreur.response is not None and erreur.response.status_code == 404:
                message = f"Qwen manque : tapez « ollama pull {NOM_LLM} »."
            else:
                message = "Ollama a renvoyé une erreur : réessayez, et si ça continue, relancez la démo."
            self.envoyer_json(503, {"erreur": message})
        except requests.RequestException:
            if trouver_ollama() is None:
                message = "Ollama n'est pas installé sur ce PC (ollama.com)."
            else:
                threading.Thread(target=demarrer_ollama, daemon=True).start()
                message = "Ollama ne répondait pas : la démo le redémarre. Réessayez dans quelques secondes."
            self.envoyer_json(503, {"erreur": message})

    def envoyer_json(self, statut, donnees):
        self.envoyer(statut, json.dumps(donnees).encode("utf-8"), "application/json")

    def envoyer(self, statut, contenu, type_contenu):
        self.send_response(statut)
        self.send_header("Content-Type", type_contenu)
        self.send_header("Content-Length", str(len(contenu)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(contenu)

    def log_message(self, *args):  # pas de ligne technique à chaque requête dans la fenêtre noire
        pass


class ServeurWeb(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"  # sous Windows, cette option laisserait deux démos prendre le même port


if __name__ == "__main__":
    ia_a("warm up")
    ia_b("warm up")  # le 1er calcul est toujours plus lent : on le fait maintenant
    print(f"A prête ({logreg.coef_.size + logreg.intercept_.size:,} paramètres)".replace(",", " "))
    print(f"B prête ({sum(p.numel() for p in bert.parameters()):,} paramètres)".replace(",", " "))
    if not ollama_repond():
        print("Démarrage d'Ollama (pas besoin de l'ouvrir : la démo le lance toute seule)...")
    if not demarrer_ollama():
        print("C : Ollama n'a pas pu démarrer. Est-il bien installé ? (ollama.com)")
    else:
        etat = etat_c(lancer=False)
        if etat == "modele_absent":
            print(f"C : Qwen n'est pas installé. Tape : ollama pull {NOM_LLM}")
        else:
            print("Chargement de C (Qwen2.5) dans Ollama...")
            print("C prête" if etat == "prete" or reveiller_qwen() else "C : pas encore prête (la page te le dira)")

    for port in range(5000, 5010):
        try:
            serveur = ServeurWeb(("127.0.0.1", port), Serveur)
            break
        except OSError:
            continue
    else:
        raise SystemExit("Aucun port libre entre 5000 et 5009.")
    adresse = f"http://127.0.0.1:{port}"
    print()
    print("Démo prête :", adresse, " (la page s'ouvre toute seule)")
    print("Pour arrêter la démo : ferme cette fenêtre.")
    print()
    threading.Timer(1, webbrowser.open, [adresse]).start()
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        print("Démo arrêtée.")
    finally:
        if ollama_demo is not None:  # on arrête l'Ollama que la démo a lancé
            ollama_demo.terminate()
