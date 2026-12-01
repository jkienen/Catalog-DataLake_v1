#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import requests
import datetime
import pandas as pd
from falconpy import CloudSecurityAssets

# ----------------------------------------->

# Results
PROJECT = "HealthCloudSec-ExposedAssets"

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

# Cloud assets FQL filter: resources the platform marks as publicly exposed
ASSETS_FILTER = "publicly_exposed:true"

# Cloud providers as the console names them (any other value is capitalized)
PROVIDERS = {"gcp": "GCP", "aws": "AWS", "azure": "Azure", "oci": "OCI"}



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
            falcon = CloudSecurityAssets(client_id=CLIENT_ID, client_secret=SECRET_ID)



            #################################### Part 3: Obtaining Exposed Assets ->

            # Every publicly exposed asset id, paginated by offset until the total
            ids, offset = [], 0
            while True:
                response = falcon.cloud_security_assets_queries(filter=ASSETS_FILTER, limit=1000, offset=offset)

                if response["status_code"] != 200:
                    print(f"API returned status code {response['status_code']}. Please validate your token (CLIENT_ID / SECRET_ID).")
                    raise SystemExit(1)

                page = response["body"]["resources"] or []
                ids += page
                offset = len(ids)
                if not page or offset >= response["body"]["meta"]["pagination"]["total"]: break

            # Asset details, 100 ids per call
            assets = []
            for start in range(0, len(ids), 100):
                response = falcon.cloud_security_assets_entities_get(ids=ids[start:start + 100])
                if response["status_code"] != 200: print(f"Asset details returned status code {response['status_code']}. Those assets are left out."); continue
                assets += response["body"]["resources"] or []



            #################################### Part 4: Extracting Fields ->

            empty = "-"
            records = []

            # Convert an ISO datetime to local date (UTC-3)
            def format_date(value):
                if not value: return empty
                return (pd.to_datetime(value, utc=True) - pd.Timedelta(hours=3)).strftime("%Y-%m-%d")

            for asset in assets:
                context = asset.get("cloud_context") or {}
                # Exposure details exist only for the assets whose exposure the platform has analyzed; the others are marked exposed without them
                details = (context.get("insights") or {}).get("details") or {}
                detections = context.get("detections") or {}
                exposure = lambda key: (details.get(key) or {}).get("value")

                records.append({
                    "Cloud Provider": PROVIDERS.get(asset.get("cloud_provider"), str(asset.get("cloud_provider") or empty).capitalize()),
                    "Account Name": asset.get("account_name") or empty,
                    "Account Id": asset.get("account_id") or empty,
                    "Region": asset.get("region") or empty,
                    "Service": asset.get("service") or empty,
                    "Service Category": asset.get("service_category") or empty,
                    "Resource Type": asset.get("resource_type_name") or empty,
                    "Resource Id": asset.get("resource_id") or empty,
                    "Asset Id": asset.get("id") or empty,
                    "Exposed To Internet": empty if exposure("publiclyExposedToTheInternet") is None else exposure("publiclyExposedToTheInternet"),
                    "Access Range": exposure("publiclyExposedAccessRange") or empty,
                    "Exposure Method": exposure("publiclyExposedExposureMethod") or empty,
                    "Highest Severity": str(detections.get("highest_severity") or empty).capitalize(),
                    "Misconfigurations": empty if detections.get("iom_counts") is None else detections["iom_counts"],
                    "First Seen": format_date(asset.get("first_seen")),
                    "Created At": format_date(asset.get("creation_time")),
                })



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
