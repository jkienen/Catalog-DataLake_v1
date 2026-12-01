#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import re
import requests
import datetime
import pandas as pd
from falconpy import OAuth2, Alerts, ContainerDetections

# ----------------------------------------->

# Results
PROJECT = "HealthCloudSec-Detections"

# Getting current date in format (MM-YYYY)
current_date = datetime.datetime.now()
formatted_date = current_date.strftime("%m-%Y")

# Getting current path for file saving
current_dir = os.path.dirname(os.path.realpath(__file__))
env_path = os.path.join(current_dir, f"../.env")

# Define saving directory
dir_to_save_csv = os.path.join(current_dir, f"../../Datas/{formatted_date}")

# Auto create DIR
if not os.path.exists(dir_to_save_csv):
    os.makedirs(dir_to_save_csv)

# Define time window: the previous calendar month, from 00:00 local time (UTC-3) of its first day to 00:00 of the current month's first day
local_tz = datetime.timezone(datetime.timedelta(hours=-3))
window_end = datetime.datetime.now(local_tz).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
window_start = (window_end - datetime.timedelta(days=1)).replace(day=1)

# Alert timestamps are UTC -> the window bounds are converted to UTC
window_start_utc = window_start.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
window_end_utc = window_end.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

# Alerts FQL filter: cloud workload detections created inside the window; the Kubernetes misconfiguration alerts are left out (they are the misconfigurations dataset)
WINDOW_FILTER = f"product:'cwpp'+type:!'cwpp-k8s-ioms'+created_timestamp:>='{window_start_utc}'+created_timestamp:<'{window_end_utc}'"

# Detection types, as the console groups them (any other type is shown without its "cwpp-" prefix)
DETECTION_TYPES = {"cwpp-image-scan-detections": "Image Scan", "cwpp-drift-indicators": "Drift", "cwpp-runtime-detections": "Runtime"}



#################################### Part 1: Obtaining Authorization Token ->

# Data obtained from project file
from dotenv import load_dotenv
if os.path.exists(env_path):

    load_dotenv(env_path)

    # Get .env variables
    BASE_URL = os.getenv("BASE_URL")
    CLIENT_ID = os.getenv("CLIENT_ID")
    SECRET_ID = os.getenv("SECRET_ID")
    IDENTITY = "crowdstrike_sample"

    # If valid itens
    if BASE_URL and CLIENT_ID and SECRET_ID:

        url = f"{BASE_URL}/api/oauth2/token"

        payload = {
            "grant_type": "client_credentials",
            "client_id": CLIENT_ID,
            "client_secret": SECRET_ID
        }

        headers_auth = {"Content-Type": "application/x-www-form-urlencoded"}

        response_auth = requests.post(url, data=payload, headers=headers_auth).json()
        TOKEN = response_auth["access_token"]



        #################################### Part 2: Obtaining Authorization Secrets ->

        url = f"{BASE_URL}/iso/dapp/application"

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {TOKEN}"
        }

        secret = {}
        secrets = requests.get(url, headers=headers).json()["application"]["secrets"]
        for i in secrets:
            if i["identity"] == IDENTITY: secret = i["data"][0]



        # Init extract data
        try:

            # Define local variables
            CLIENT_ID = secret["CLIENT_ID"]
            SECRET_ID = secret["SECRET_ID"]

            # Define falcon requests (one token shared by both services)
            auth = OAuth2(client_id=CLIENT_ID, client_secret=SECRET_ID)
            falcon = Alerts(auth_object=auth)
            falcon_container = ContainerDetections(auth_object=auth)



            #################################### Part 3: Obtaining Detections ->

            # Alert ids matching a filter (paginated by offset until the total), then their details, 500 ids per call
            def get_alerts(fql):
                ids, offset = [], 0
                while True:
                    response = falcon.query_alerts_v2(filter=fql, limit=1000, offset=offset, sort="created_timestamp.desc")

                    if response["status_code"] != 200:
                        print(f"API returned status code {response['status_code']}. Please validate your token (CLIENT_ID / SECRET_ID).")
                        raise SystemExit(1)

                    page = response["body"]["resources"] or []
                    ids += page
                    offset = len(ids)
                    if not page or offset >= response["body"]["meta"]["pagination"]["total"]: break

                alerts = []
                for start in range(0, len(ids), 500):
                    response = falcon.get_alerts_v2(composite_ids=ids[start:start + 500])
                    if response["status_code"] != 200: print(f"Alert details returned status code {response['status_code']}. Those detections are left out."); continue
                    alerts += response["body"]["resources"] or []
                return alerts

            window_alerts = get_alerts(WINDOW_FILTER)



            #################################### Part 4: Obtaining Detection Catalog ->

            # Severity of each container detection, by detection name (the image scan alerts all arrive as Informational; the catalog carries the real severity)
            response = falcon_container.read_combined_detections(limit=500)
            if response["status_code"] != 200: print(f"Detection catalog returned status code {response['status_code']}. The alert severity is used.")
            catalog = {d.get("detection_name"): d for d in (response["body"].get("resources") or [])} if response["status_code"] == 200 else {}



            #################################### Part 5: Extracting Fields ->

            empty = "-"
            records = []

            # Convert alert ISO datetime (UTC) to local date (UTC-3)
            def format_date(value):
                if not value: return empty
                return (pd.to_datetime(value, utc=True) - pd.Timedelta(hours=3)).strftime("%Y-%m-%d")

            # Detection name as readable text ("GCPCredsFoundInImage" -> "GCP Creds Found In Image")
            def readable(name):
                return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", name) if name else empty

            # Detections the sensor blocked, for the types that can block ("-" when the type carries no prevention flag)
            def prevented(alerts):
                flags = [a.get("prevented") for a in alerts if "prevented" in a]
                return sum(1 for flag in flags if flag) if flags else empty

            # Distinct non-empty values of a field across alerts ("-" when the field never appears)
            def distinct(alerts, field):
                values = {a.get(field) for a in alerts if a.get(field)}
                return len(values) if values else empty

            # Group detections by name, newest first inside each group (the details call returns them in no particular order)
            by_name = {}
            for alert in sorted(window_alerts, key=lambda a: a["created_timestamp"], reverse=True): by_name.setdefault(alert.get("name"), []).append(alert)

            # One row per detection name seen in the window
            for name, in_window in by_name.items():
                latest = in_window[0]
                entry = catalog.get(name) or {}

                records.append({
                    "Detection": readable(name),
                    "Detection Type": DETECTION_TYPES.get(latest.get("type"), str(latest.get("type") or empty).replace("cwpp-", "")),
                    "Severity": str(entry.get("detection_severity") or latest.get("severity_name") or empty).capitalize(),
                    "Detections": len(in_window),
                    "Prevented": prevented(in_window),
                    "Images": distinct(in_window, "image_digest"),
                    "Containers": distinct(in_window, "container_id"),
                    "Last Detection": format_date(latest.get("created_timestamp")),
                })

            # Most frequent detections first
            records.sort(key=lambda r: r["Detections"], reverse=True)



            #################################### Part 6: Saving the information ->

            # Save a list of records to a CSV (adds the reference stamp columns last)
            def save_csv(records, project):
                if not records: return
                dataframe = pd.DataFrame(records).fillna(empty)

                # Reference stamp columns — always last
                dataframe["Reference Month"] = current_date.strftime("%m")
                dataframe["Reference Year"] = current_date.strftime("%Y")
                dataframe["Reference Date"] = current_date.strftime("%Y-%m-%d")

                dataframe.to_csv(os.path.join(dir_to_save_csv, f"{project}.csv"), index=False, encoding="utf-8-sig")

            # Saving data
            save_csv(records, PROJECT)


        except Exception as err: print(err)

    else: print(".env file exists but is missing some variables!")
else: print(".env file does not exist!")
