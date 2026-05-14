import pandas as pd
from pandas import *
import numpy as np
import time
from jira import JIRA
import re
from datetime import datetime, timedelta
import gspread
from google.oauth2.service_account import Credentials
from tqdm import tqdm
import matplotlib.pyplot as plt
import ssl
from cryptography.fernet import Fernet
import json
from zoneinfo import ZoneInfo

ssl._create_default_https_context = ssl.create_default_context

with open("/home/Running/Data/secret.key", "rb") as f:
    key = f.read()
    fernet = Fernet(key)
    with open("/home/Running/Data/jira_credentials.enc", "rb") as f:
        encrypted_data = f.read()
    decrypted_data = fernet.decrypt(encrypted_data)
    creds = json.loads(decrypted_data.decode())
    jira_server = creds["jira_server"]
    jira_email = creds["jira_email"]
    jira_api_token = creds["jira_api_token"]

SCOPES = ["https://www.googleapis.com/auth/spreadsheets",
          "https://www.googleapis.com/auth/drive"]

with open("/home/Running/Data/google_creedntials.enc", "rb") as f:
    encrypted_data = f.read()
decrypted_data = fernet.decrypt(encrypted_data)
google_creds = json.loads(decrypted_data.decode())
Google_Credentials_Loaded = Credentials.from_service_account_info(info=google_creds, scopes=SCOPES)

jira = JIRA(server=jira_server, basic_auth=(jira_email, jira_api_token))
jql_query = 'project = "RFLEET" AND type = "Field Incident" AND created >= -30d'
issues = jira.enhanced_search_issues(jql_query, maxResults=False, expand='changelog')

gc = gspread.authorize(Google_Credentials_Loaded)
sh = gc.open("Automated Jira Ticket Extractor")
worksheet1 = sh.worksheet("Last 30 days of Tickets")
tz_mx = ZoneInfo("America/Mexico_City")

jira_data_1 = []
for issue in tqdm(issues, desc="Procesando tickets"):
    last_status_change = None
    if hasattr(issue, "changelog"):
        for history in reversed(issue.changelog.histories):
            for item in history.items:
                if item.field == "status":
                    changed_by = history.author.displayName if hasattr(history.author, "displayName") else "Desconocido"
                    last_status_change = {"FechaCambio": history.created, "Por": changed_by}
                    break
            if last_status_change:
                break
    cambio_fecha = " "
    if last_status_change and last_status_change["FechaCambio"]:
        try:
            cambio_dt = datetime.strptime(last_status_change["FechaCambio"], "%Y-%m-%dT%H:%M:%S.%f%z")
        except ValueError:
            cambio_dt = datetime.strptime(last_status_change["FechaCambio"], "%Y-%m-%dT%H:%M:%S%z")
        cambio_dt = cambio_dt.astimezone(tz_mx)
        cambio_fecha = cambio_dt.strftime("%Y-%m-%d %H:%M")
    creado_dt = datetime.strptime(issue.fields.created, "%Y-%m-%dT%H:%M:%S.%f%z")
    creado_dt = creado_dt.astimezone(tz_mx)
    creado_str = creado_dt.strftime("%Y-%m-%d %H:%M")
    Severidad = str(getattr(issue.fields, "customfield_10319"))
    Descripcion = str(getattr(issue.fields, "description", "SEV3"))
    jira_data_1.append({
        "Ticket": f'=HYPERLINK("https://serverobotics.atlassian.net/browse/{issue.key}", "Ticket")',
        "FI": Severidad,
        "Creado": creado_str,
        "Last Update": cambio_fecha,
        "Status": issue.fields.status.name,
        "Desc": Descripcion
    })

jira_data = pd.DataFrame(jira_data_1)
mask_remotics = jira_data["Desc"].str.contains("remotics", case=False, na=False)
jira_data = jira_data[mask_remotics].copy()
now = (datetime.now(tz_mx)).strftime("%Y-%m-%d %H:%M")
jira_data["Last Update"] = jira_data["Last Update"].replace(["", " "], pd.NA)
jira_data["Last Update"] = jira_data["Last Update"].fillna(now)
jira_data["Creado"] = jira_data["Creado"].fillna(now)
jira_data["Creado"] = pd.to_datetime(jira_data["Creado"], format="%Y-%m-%d %H:%M", errors="coerce")
jira_data["Last Update"] = pd.to_datetime(jira_data["Last Update"], format="%Y-%m-%d %H:%M", errors="coerce")
jira_data["Tiempo"] = (jira_data["Last Update"] - jira_data["Creado"]).dt.total_seconds() / 3600
jira_data["Limite"] = jira_data["FI"].apply(lambda s: 0.5 if s == "Immediate Ground" else (1 if s == "Possible Ground" else 4))
jira_data["Resolucion"] = jira_data.apply(lambda row: "Resuelta a Tiempo" if row["Tiempo"] < row["Limite"] else "Resuelta Tarde", axis=1)
Promedio = f'{(np.mean(jira_data["Tiempo"])):.2f}'
#################################################
jira_data["TiempoHoras"] = (jira_data["Last Update"] - jira_data["Creado"]).dt.total_seconds() / 3600
jira_data["Fecha"] = jira_data["Creado"].dt.date
promedio_diario = jira_data.groupby("Fecha")["TiempoHoras"].mean()
ema_22 = promedio_diario.ewm(span=22, adjust=False).mean()
###################################################
jira_data["Tiempo"] = jira_data["Tiempo"].apply(lambda h: f"{int(h)}:{int((h % 1) * 60):02d}")
jira_data = jira_data[["Ticket", "FI", "Creado", "Last Update", "Status", "Resolucion", "Tiempo"]]

jira_data = jira_data.fillna("0").astype(str)
values = [jira_data.columns.tolist()] + jira_data.values.tolist()

worksheet1.clear()
worksheet1.update(values, "A1", value_input_option="USER_ENTERED")
worksheet1.update([["Promedio", Promedio]], "H2", value_input_option="USER_ENTERED")

plt.figure(figsize=(12,5))
plt.plot(promedio_diario.index, promedio_diario.values, label="Promedio diario (hrs)")
plt.plot(ema_22.index, ema_22.values, label="EMA 22", linewidth=2)
plt.legend()
plt.xlabel("Fecha")
plt.ylabel("Horas promedio de resolución")
plt.title("Promedio diario de tiempos de resolución")
plt.xticks(rotation=45)
plt.tight_layout()
plt.savefig('/home/Running/Data/graf.png')