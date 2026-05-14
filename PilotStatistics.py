import pandas as pd
from pandas import *
import numpy as np
import string
import time
from jira import JIRA
from datetime import datetime, timedelta, date
import gspread
from google.oauth2.service_account import Credentials
import csv
import re
from cryptography.fernet import Fernet
import json
from zoneinfo import ZoneInfo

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

jira = JIRA(server=jira_server, basic_auth=(jira_email, jira_api_token))
jql_query = 'project = "RFLEET" AND type = "Field Incident" AND created >= -30d'
issues = jira.enhanced_search_issues(jql_query, maxResults=False, expand=None, fields=["customfield_10045","created", "description", "customfield_10319", "customfield_10251", "components"])
RAW_Jira = [{
    "Pilot": str(getattr(issue.fields, "customfield_10045", None)),
    "SAF": str(getattr(issue.fields, "customfield_10319", None)),
    "SOP": str(getattr(issue.fields, "components", None)),
    "Retraining": str(getattr(issue.fields, "customfield_10251", None)),
    "Creada": str(getattr(issue.fields, "created", None)),
    "Desc": str(getattr(issue.fields, "description", None)),
    } for issue in issues]

creds = Credentials.from_service_account_file("/home/Running/Data/credentials.json", scopes=SCOPES)
gc = gspread.authorize(creds)
sh1 = gc.open_by_key("1CsN62JX_yhrRwRMPgq-dA4MPXpWKLT3N7HdhP5-9I6s")
worksheet_Re = sh1.worksheet("Retraining_data")
Retraining_data = worksheet_Re.get_all_values()

sh3 = gc.open_by_key("1j4O7wwOuKbzytFaaHXuSQwc-LZRbi1Y_nzmPk2AKqBU")
worksheet_PLs = sh3.worksheet("Abril")
Trainers_DF = worksheet_PLs.get_all_values()

Retraining_data = pd.DataFrame(Retraining_data).iloc[1:, 1:-6]
Retraining_data = Retraining_data.drop(Retraining_data.index[0:249])
Retraining_data = Retraining_data[Retraining_data[1] != ""].drop([2,3,4,5,7,8,9,10,11], axis=1)
Retraining_data.columns = ["Piloto","Done","Warning"]
Retraining_data.loc[Retraining_data["Warning"].str.contains("Verbal", na=False), "Warning"] = "Verbal"
Retraining_data.loc[Retraining_data["Warning"].str.contains("Warning", na=False), "Warning"] = "Warning"
Retraining_data.loc[Retraining_data["Warning"].str.contains("Removed", na=False), "Warning"] = "Removed"
Retraining_data["Piloto"] = (Retraining_data["Piloto"].replace("", np.nan).fillna("Unknown").astype(str).str.title())
Retraining_data["Done"] = (Retraining_data["Done"].replace("", np.nan).fillna("Done").astype(str))
Retraining_data["Warning"] = (Retraining_data["Warning"].replace("", np.nan).fillna("Verbal").astype(str))

Trainers_DF = pd.DataFrame(Trainers_DF).iloc[13:510, 1:7]
Trainers_DF.columns = ["Nombre", "ServeID", "Oficina", "Squad", "PL", "Coordinador"]

Jira_Data = pd.DataFrame(RAW_Jira)
hace_30_dias = (pd.Timestamp.now(tz="America/Mexico_City") - pd.Timedelta(days=30)).strftime("%Y-%m-%d %H:%M")
regex_email = r'([a-zA-Z0-9._%+-]+@remotics\.io)'

mask_remotics = Jira_Data["Desc"].str.contains("remotics", case=False, na=False)
Jira_Data = Jira_Data[mask_remotics].copy()
Jira_Data["Creada"] = pd.to_datetime(Jira_Data["Creada"], utc=True, errors='coerce')
Jira_Data["Creada"] = Jira_Data["Creada"].dt.tz_convert("America/Mexico_City")
Jira_Data["Creada"] = Jira_Data["Creada"].dt.strftime("%Y-%m-%d %H:%M")
Jira_Data["Retraining"] = np.where(Jira_Data["Retraining"].str.contains("Retraining", na=False), 1, 0)
Jira_Data["SOP"] = np.where(Jira_Data["SOP"].str.contains("SOP Violation", na=False), 1, 0)
Jira_Data["Creada"] = np.where(Jira_Data["SOP"] == 1, Jira_Data["Creada"], hace_30_dias)
Jira_Data["SAF0"] = np.where(Jira_Data["SAF"].str.contains("Immediate", na=False), 1, 0)
Jira_Data["SAF0_SOP"] = np.where(Jira_Data["SAF0"] == 1, Jira_Data["SOP"], 0)
Jira_Data["SAF1"] = np.where(Jira_Data["SAF"].str.contains("Possible", na=False), 1, 0)
Jira_Data["SAF1_SOP"] = np.where(Jira_Data["SAF1"] == 1, Jira_Data["SOP"], 0)
Jira_Data["SAF2"] = np.where(Jira_Data["SAF"].str.contains("Public", na=False), 1, 0)
Jira_Data["SAF2_SOP"] = np.where(Jira_Data["SAF2"] == 1, Jira_Data["SOP"], 0)
Jira_Data["SAF3"] = np.where(Jira_Data["SAF"].str.contains("Supervisor", na=False), 1, 0)
Jira_Data["SAF3_SOP"] = np.where(Jira_Data["SAF3"] == 1, Jira_Data["SOP"], 0)
Jira_Data["SAF4"] = np.where(Jira_Data["SAF"].str.contains("Bot", na=False), 1, 0)
Jira_Data["SAF4_SOP"] = np.where(Jira_Data["SAF4"] == 1, Jira_Data["SOP"], 0)
Jira_Data["Email"] = Jira_Data['Desc'].str.extract(regex_email, expand=False).str.strip().fillna("No registrado")

PerUser = Jira_Data.groupby("Email").agg({
    "SAF0": "sum",
    "SAF1": "sum",
    "SAF2": "sum",
    "SAF3": "sum",
    "SAF4": "sum",
    "Creada": "max",
    "Retraining": "sum",
    "SOP": "sum",
    "Desc": "count",
    "SAF0_SOP": "sum",
    "SAF1_SOP": "sum",
    "SAF2_SOP": "sum",
    "SAF3_SOP": "sum",
    "SAF4_SOP": "sum"
}).reset_index()

PerUser.columns = ["Email","Immediate", "Possible", "PMI", "Supervisor", "Bot", "Last SOP", "Retraining", "Total SOP", "Total Tickets", "Immediate SOPs", "Possible SOPs", "PMI SOPs", "Supervisor SOPs", "Bot SOPs"]
PerUser.sort_values(by="Total Tickets", ascending=False, inplace=True)
PerUser = PerUser.merge(Trainers_DF[["ServeID", "PL"]], left_on="Email", right_on="ServeID", how="left").drop("ServeID", axis=1)
PerUser = PerUser.merge(Retraining_data[["Piloto", "Warning"]], left_on="Email", right_on="Piloto", how="left").drop("Piloto", axis=1)
PerUser = PerUser[["Email", "PL", "Immediate", "Possible", "PMI", "Supervisor", "Bot", "Total Tickets", "Retraining", "Immediate SOPs", "Possible SOPs", "PMI SOPs", "Supervisor SOPs", "Bot SOPs","Total SOP", "Last SOP"]].reset_index(drop=True)
PerUser = PerUser.fillna("Not Found")
PerUser["Last SOP"] = (pd.Timestamp.now(tz="America/Mexico_City") - (pd.to_datetime(PerUser["Last SOP"], errors='coerce').dt.tz_localize("America/Mexico_City"))).dt.days

resultados_f = [PerUser.columns.tolist()] + PerUser.values.tolist()
empty_data1 = [["" for _ in range(14)] for _ in range(900)]

sh2 = gc.open("Automated Jira Ticket Extractor")
worksheet = sh2.worksheet("Pilot Statistics")
worksheet.update(empty_data1, "A2")
worksheet.update(resultados_f, "A1", value_input_option="USER_ENTERED")
ahora = datetime.now()
worksheet.update([[ahora.strftime("%d %m")]],"Q2", value_input_option="USER_ENTERED")