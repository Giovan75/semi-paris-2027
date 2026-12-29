"""
sync.py — Withings → GitHub
Récupère les données des 8 derniers jours et écrit data/withings_raw.json.
Rotate le refresh_token dans les secrets GitHub à chaque exécution.

Variables d'environnement attendues (définies dans le workflow) :
  CID      = WITHINGS_CLIENT_ID
  CSECRET  = WITHINGS_CLIENT_SECRET
  RTOKEN   = WITHINGS_REFRESH_TOKEN
  GH_TOKEN = GH_PAT (optionnel mais fortement recommandé : sans lui,
             le refresh_token n'est pas roté et la synchro mourra)
"""

import os
import json
import subprocess
import datetime as dt

import requests

API = "https://wbsapi.withings.net"

CID = os.environ["CID"]
CSECRET = os.environ["CSECRET"]
RTOKEN = os.environ["RTOKEN"]
GH_TOKEN = os.environ.get("GH_TOKEN", "")


def rotate_refresh_token(new_rt: str) -> None:
    """Réécrit WITHINGS_REFRESH_TOKEN dans les secrets du repo."""
    if not GH_TOKEN:
        print("⚠ GH_TOKEN absent : refresh_token NON roté — la prochaine "
              "exécution échouera. Ajoute GH_PAT aux secrets et au workflow.")
        return
    env = {**os.environ, "GH_TOKEN": GH_TOKEN}
    r = subprocess.run(
        ["gh", "secret", "set", "WITHINGS_REFRESH_TOKEN", "--body", new_rt],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if r.returncode == 0:
        print("refresh_token rotaté et réécrit dans les secrets OK")
    else:
        print("⚠ Échec de la rotation du secret :", r.stderr.strip())


def main() -> None:
    os.makedirs("data", exist_ok=True)

    # 1) Rafraîchir le token (l'access_token ne vit que 3 h)
    resp = requests.post(
        f"{API}/v2/oauth2",
        data={
            "action": "requesttoken",
            "grant_type": "refresh_token",
            "client_id": CID,
            "client_secret": CSECRET,
            "refresh_token": RTOKEN,
        },
        timeout=30,
    ).json()

    if resp.get("status") != 0:
        raise SystemExit(f"Erreur OAuth : {resp}")

    tok = resp["body"]
    access = tok["access_token"]
    rotate_refresh_token(tok["refresh_token"])

    # Fenêtre : 8 derniers jours
    end = int(dt.datetime.now().timestamp())
    start = end - 8 * 24 * 3600
    d_start = dt.datetime.fromtimestamp(start).strftime("%Y-%m-%d")
    d_end = dt.datetime.fromtimestamp(end).strftime("%Y-%m-%d")
    auth = {"Authorization": f"Bearer {access}"}

    out = {"generated_at": dt.datetime.now().isoformat(timespec="seconds")}

    # 2) Mesures corporelles (poids ; meastype 6 = % graisse, 9 = FC repos)
    out["measures"] = requests.post(
        f"{API}/measure",
        headers=auth,
        data={"action": "getmeas", "meastype": 1,
              "startdate": start, "enddate": end},
        timeout=30,
    ).json()

    # 3) Activités quotidiennes (pas, distance, calories)
    out["activities"] = requests.post(
        f"{API}/v2/measure",
        headers=auth,
        data={"action": "getactivity",
              "startdateymd": d_start, "enddateymd": d_end},
        timeout=30,
    ).json()

    # 4) Séances enregistrées (running : durée, distance, allure, FC)
    out["workouts"] = requests.post(
        f"{API}/v2/measure",
        headers=auth,
        data={"action": "getworkouts",
              "startdateymd": d_start, "enddateymd": d_end},
        timeout=30,
    ).json()

    with open("data/withings_raw.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)

    n_act = len(out["activities"].get("body", {}).get("activities", []))
    n_wk = len(out["workouts"].get("body", {}).get("series", []))
    print(f"OK — data/withings_raw.json écrit "
          f"({n_act} activités, {n_wk} séances)")


if __name__ == "__main__":
    main()
