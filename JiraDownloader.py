import pandas as pd
import numpy as np
import time
from jira import JIRA
import re
from datetime import datetime, timedelta
import gspread
from google.oauth2.service_account import Credentials
from tqdm import tqdm
import unicodedata
import os
from cryptography.fernet import Fernet
import json

os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"
class UpdateTickets():
    def __init__(self):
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
        self.jira = JIRA(server=jira_server, basic_auth=(jira_email, jira_api_token))
        self.jql_query = 'project = "RFLEET" AND status IN ("Initial Report", Vetting) AND type = "Field Incident" AND created >= -30d'

        SCOPES = ["https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive"]
        
        with open("/home/Running/Data/google_creedntials.enc", "rb") as f:
            encrypted_data = f.read()
        decrypted_data = fernet.decrypt(encrypted_data)
        google_creds = json.loads(decrypted_data.decode())
        Google_Credentials_Loaded = Credentials.from_service_account_info(info=google_creds, scopes=SCOPES)
        gc = gspread.authorize(Google_Credentials_Loaded)
        sh1 = gc.open_by_key("1Nx-_zTf9-FHyjD2Upi9hef1iw8PLxfYZQ4W4jMl8gz8")
        self.worksheet1 = sh1.worksheet("AllData")

        sh2 = gc.open_by_key("1j4O7wwOuKbzytFaaHXuSQwc-LZRbi1Y_nzmPk2AKqBU")
        worksheet_PLs = sh2.worksheet("Abril")
        Trainers_DF = worksheet_PLs.get_all_values()
        Trainers_DF = pd.DataFrame(Trainers_DF).iloc[13:510, 1:7]
        Trainers_DF.columns = ["Nombre", "ServeID", "Oficina", "Squad", "PL", "Coordinador"]
        Trainers_DF["ServeID"] = (Trainers_DF["ServeID"].str.lower().str.extract(r"^([^@]+)")[0].fillna("Unknown"))
        self.Squad_Diccionario = dict(zip(Trainers_DF['ServeID'].str.lower(), Trainers_DF['Squad'].str.lower()))
        self.Location_Diccionario = dict(zip(Trainers_DF['ServeID'].str.lower(), Trainers_DF['Oficina']))
        self.PL_Diccionario = dict(zip(Trainers_DF['ServeID'].str.lower(), Trainers_DF['PL']))

    def Descargar(self):
        jira_data = []
        try:
            self.issues = self.jira.enhanced_search_issues(self.jql_query, maxResults=False, expand='changelog')
            base_url = "https://serverobotics.atlassian.net/browse/"
            for issue in self.issues:
                fields = issue.fields
                last_change_date = ""
                last_change_by = ""
                if hasattr(issue, "changelog") and issue.changelog.histories:
                    for hist in reversed(issue.changelog.histories):
                        status_changes = [it for it in hist.items if it.field.lower() == "status"]
                        if status_changes:
                            last_change_date = hist.created
                            last_change_by = getattr(hist.author, "displayName", "Desconocido")
                            break
                jira_data.append({
                    "ID": str(issue.key),
                    "URL": f'=HYPERLINK("{str(getattr(fields, "customfield_10610"))}", "Video")',
                    "Ticket": f'=HYPERLINK("{base_url}{str(issue.key)}", "Ticket")',
                    "Escalation": str(getattr(fields, "customfield_10059")),
                    "Severity": str(getattr(fields, "customfield_10319")),
                    "SEV": str(getattr(fields, "customfield_11171")),
                    "Creado": str(getattr(fields, "created")),
                    "PilotID": str(getattr(fields, "customfield_10045")),
                    "Status": str(fields.status.name),
                    "Last Update": str(last_change_date),
                    "By": str(last_change_by),
                    "Contact": str(getattr(fields, "summary")),
                    "Desc": str(getattr(fields, "description"))
                })
        except Exception as e1:
            try:
                self.worksheet1.update([[f"Error e1: {e1} at {self.ahora}"]],"P3", value_input_option="USER_ENTERED")
            except Exception as e11:
                print(f"Error e11: {e11}")
            print(e1)
        self.Ticket_Data = pd.DataFrame(jira_data)
        self.Jira_data = pd.DataFrame(jira_data)
        try:
            self.cache_new = pd.DataFrame(self.Ticket_Data["ID"])
            self.cache = pd.read_csv("/home/Running/Generated/TicketsAbiertos.csv")
        except Exception as e12:
            print(f"Error e12: {e12}")

    def Preparar(self):
        try:
            ahora = pd.Timestamp.now(tz="America/Mexico_City")
            mask_remotics = self.Ticket_Data["Desc"].str.contains("remotics", case=False, na=False)
            self.Ticket_Data = self.Ticket_Data[mask_remotics].copy()
            self.Ticket_Data["Company"] = "remotics"
            self.Ticket_Data["Contact"] = np.where(self.Ticket_Data["Contact"].str.lower().str.contains("contact", na=False), "1", "0")
            self.Ticket_Data["Creado"] = pd.to_datetime(self.Ticket_Data["Creado"], utc=True, errors='coerce')
            self.Ticket_Data["Creado"] = self.Ticket_Data["Creado"].dt.tz_convert("America/Mexico_City")
            diff = ahora - self.Ticket_Data["Creado"]
            total_minutes = (diff.dt.total_seconds() / 60).fillna(0).astype(int)
            self.Ticket_Data["SLA"] = (total_minutes // 60).astype(str) + ":" + (total_minutes % 60).astype(str).str.zfill(2)
            self.Ticket_Data["Creado"] = self.Ticket_Data["Creado"].dt.strftime("%Y-%m-%d %H:%M")
            dt_last = pd.to_datetime(self.Ticket_Data["Last Update"], errors="coerce", utc=True)
            self.Ticket_Data["Last Update"] = (dt_last.dt.tz_convert("America/Mexico_City").dt.strftime("%Y-%m-%d %H:%M").fillna(""))
            self.Ticket_Data["PilotID"] = (self.Ticket_Data["PilotID"].astype(str).str.lower().str.extract(r"\(([^@]+)@")[0].fillna("No registrado"))
            self.Ticket_Data["Office"] = self.Ticket_Data["PilotID"].map(self.Location_Diccionario).fillna("No disponible")
            self.Ticket_Data["SQUAD"] = self.Ticket_Data["PilotID"].map(self.Squad_Diccionario).fillna("No asignado")
            self.Ticket_Data["PL"] = self.Ticket_Data["PilotID"].map(self.PL_Diccionario).fillna("No asignado")
            self.Ticket_Data["N"] = np.arange(1 , len(self.Ticket_Data) + 1)
            self.Ticket_Data["Video Disponible"] = [f'=SI(IFNA(COINCIDIR($B{i},Videos!$A$1:$A$2000,0)),"Listo","Esperando...")' for i in range(9, 9 + len(self.Ticket_Data))]
            self.Ticket_Data["Plot"] = self.Ticket_Data["Creado"].str.extract(r"^([^\s]+)")[0]
            self.Ticket_Data["Escalation"] = np.where(self.Ticket_Data["Escalation"].str.contains("Mischief", case=False, na=False), "Mischief", self.Ticket_Data["Escalation"])
            self.Ticket_Data["Escalation"] = np.where(self.Ticket_Data["Escalation"].str.contains("Safety", case=False, na=False), "Safety", self.Ticket_Data["Escalation"])
            self.Ticket_Data["Escalation"] = np.where(self.Ticket_Data["Escalation"].str.contains("Collision", case=False, na=False), "Collision", self.Ticket_Data["Escalation"])
            self.Ticket_Data = self.Ticket_Data[["N", "ID", "URL", "Ticket", "Escalation", "Severity","Creado", "SLA","PilotID", "Company", "Office", "PL", "SQUAD", "Status", "Last Update", "By", "Video Disponible", "Contact", "Plot"]]
            self.resultados_f = [self.Ticket_Data.columns.tolist()] + self.Ticket_Data.values.tolist()
        except Exception as e2:
            try:
                self.worksheet1.update([[f"Error e2: {e2} at {self.ahora}"]],"P3", value_input_option="USER_ENTERED")
            except Exception as e21:
                print(f"Error e21: {e21}")
            self.resultados_f = [self.Ticket_Data.columns.tolist()] + self.Ticket_Data.values.tolist()
            print(e2)

    def Subir(self):
        try:
            empty_data1 = [["" for _ in range(20)] for _ in range(200)]
            self.worksheet1.update(empty_data1, "A9", value_input_option="USER_ENTERED")
            self.worksheet1.update(self.resultados_f, "A8", value_input_option="USER_ENTERED")
            self.worksheet1.update([[self.ahora]],"B3", value_input_option="USER_ENTERED")
            self.worksheet1.update([[len(self.Ticket_Data)]],"C3", value_input_option="USER_ENTERED")
            try:
                self.Filtro = pd.DataFrame(self.Jira_data["ID"])
                self.Filtro.to_csv("/home/Running/Generated/TicketsAbiertos.csv", header=True, index=False)
            except Exception as e31:
                print(f"Error e31: {e31}")
        except Exception as e3:
            try:
                self.worksheet1.update([[f"Error e3: {e3} at {self.ahora}"]],"P3", value_input_option="USER_ENTERED")
            except Exception as e32:
                print(f"Error e32: {e32}")
            print(e3)

    def Comparar(self):
        try:
            self.ahora = datetime.now().time().strftime("%H:%M")
            if self.cache["ID"].reset_index(drop=True).equals(self.cache_new["ID"].reset_index(drop=True)):
                return True
            else:
                print(f"{self.ahora}")
                return False
        except Exception as e4:
            try:
                self.worksheet1.update([[f"Error e4: {e4} at {self.ahora}"]],"P3", value_input_option="USER_ENTERED")
            except Exception as e41:
                print(f"Error e21: {e41}")
            print(f"Error e4: {e4}")

    def Stopped(self):
        self.worksheet1.update([[f"Critical Error - Contact to ngel Contreras"]],"P3", value_input_option="USER_ENTERED")

Iniciar = UpdateTickets()
while True:
    Iniciar.Descargar()
    if Iniciar.Comparar() == False:
        Iniciar.Preparar()
        Iniciar.Subir()
    time.sleep(10)