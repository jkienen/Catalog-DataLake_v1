#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import requests
import datetime
import pandas as pd
from falconpy import CloudSecurity

# ----------------------------------------->

# Results
PROJECT = "HealthCloudSec-Risks"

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

# Cloud risks FQL filter: open risks only (the status value is case sensitive)
RISKS_FILTER = "status:'Open'"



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
            falcon = CloudSecurity(client_id=CLIENT_ID, client_secret=SECRET_ID)



            #################################### Part 3: Obtaining Cloud Risks ->

            # Every open cloud risk, paginated by offset until the total
            risks, offset = [], 0
            while True:
                response = falcon.combined_cloud_risks(filter=RISKS_FILTER, limit=500, offset=offset)

                if response["status_code"] != 200:
                    print(f"API returned status code {response['status_code']}. Please validate your token (CLIENT_ID / SECRET_ID).")
                    raise SystemExit(1)

                page = response["body"]["resources"] or []
                risks += page
                offset = len(risks)
                if not page or offset >= response["body"]["meta"]["pagination"]["total"]: break



            #################################### Part 4: Extracting Fields ->

            empty = "-"
            records = []

            # Convert an ISO datetime (UTC) to local datetime (UTC-3)
            def local(value):
                return pd.to_datetime(value, utc=True) - pd.Timedelta(hours=3) if value else None

            # Local date (YYYY-MM-DD) of an ISO datetime
            def format_date(value):
                date = local(value)
                return date.strftime("%Y-%m-%d") if date is not None else empty

            # Risks silenced on purpose (disabled) are left out
            for risk in (r for r in risks if not r.get("disabled")):
                first_seen = local(risk.get("first_seen"))

                records.append({
                    "Cloud Provider": risk.get("provider") or empty,
                    "Account Name": risk.get("account_name") or empty,
                    "Account Id": risk.get("account_id") or empty,
                    "Rule Name": risk.get("rule_name") or empty,
                    "Risk Id": risk.get("id") or empty,
                    "Severity": risk.get("severity") or empty,
                    "Score": risk.get("score", empty),
                    "Risk Factors": ", ".join(f.get("insight_name") for f in (risk.get("risk_factors") or []) if f.get("insight_name")) or empty,
                    "Insight Categories": ", ".join(str(c) for c in (risk.get("insight_categories") or [])) or empty,
                    "Asset Type": risk.get("asset_type") or empty,
                    "Service Category": risk.get("service_category") or empty,
                    "Asset Region": risk.get("asset_region") or empty,
                    "First Seen": format_date(risk.get("first_seen")),
                    "Last Seen": format_date(risk.get("last_seen")),
                    # Days between the first sighting and the run date
                    "Days Open": (pd.Timestamp(current_date.date()) - pd.Timestamp(first_seen.date())).days if first_seen is not None else empty,
                    "Remediation": (risk.get("remediation_plan") or {}).get("summary") or empty,
                })

            # Highest score first
            records.sort(key=lambda r: r["Score"] if isinstance(r["Score"], (int, float)) else -1, reverse=True)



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
