#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import re
import requests
import datetime
import pandas as pd
from falconpy import Alerts

# ----------------------------------------->

# Results
PROJECT = "HealthMobiles-Detections"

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

# Alerts FQL filter: mobile detections created inside the window; Informational detections are left out
WINDOW_FILTER = f"product:'mobile'+severity_name:!'Informational'+created_timestamp:>='{window_start_utc}'+created_timestamp:<'{window_end_utc}'"

# Severities, in the order their columns are written
SEVERITIES = ["Critical", "High", "Medium", "Low"]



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

            # Define falcon request
            falcon = Alerts(client_id=CLIENT_ID, client_secret=SECRET_ID)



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



            #################################### Part 4: Extracting Fields ->

            empty = "-"
            records = []

            # Convert alert ISO datetime (UTC) to local date (UTC-3)
            def format_date(value):
                if not value: return empty
                date = datetime.datetime.fromisoformat(value.replace("Z", "+00:00")) - datetime.timedelta(hours=3)
                return date.strftime("%Y-%m-%d")

            # Mobile detection name as readable text: the display name split into words ("LockScreenNotSet" -> "Lock Screen Not Set")
            def detection_name(alert):
                name = alert.get("display_name")
                return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name) if name else empty

            # Group detections by detection pattern, newest first inside each group (the details call returns them in no particular order)
            window_by_pattern = {}
            for alert in sorted(window_alerts, key=lambda a: a["created_timestamp"], reverse=True): window_by_pattern.setdefault(alert["pattern_id"], []).append(alert)

            # One row per detection pattern seen in the window
            for pattern_id, in_window in window_by_pattern.items():

                latest = in_window[0]

                records.append({
                    "Pattern Id": pattern_id,
                    "Detection": detection_name(latest),
                    "Tactic": latest.get("tactic") or empty,
                    "Technique": latest.get("technique") or empty,
                    "Detections": len(in_window),
                    "Devices": len({a.get("agent_id") for a in in_window}),
                    **{f"{severity} Severity": sum(a.get("severity_name") == severity for a in in_window) for severity in SEVERITIES},
                    "Last Detection": format_date(latest.get("created_timestamp")),
                })

            # Most frequent detections first
            records.sort(key=lambda r: r["Detections"], reverse=True)



            #################################### Part 5: Saving the information ->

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
