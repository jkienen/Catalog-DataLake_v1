#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import time
import requests
import datetime
import pandas as pd
from falconpy import ContainerImages

# ----------------------------------------->

# Results
PROJECT = "CVulnerabilities-Images"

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

# Retries of a call the API rejects for too many requests (429), and the wait between them in seconds
RETRIES, RETRY_WAIT = 5, 10

# Page size of the image assessment calls
PAGE_SIZE = 1000

# Fixed sort of the pages (offset pagination without one repeats some records and skips others)
SORT = "image_id.asc"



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
            falcon = ContainerImages(client_id=CLIENT_ID, client_secret=SECRET_ID)



            #################################### Part 3: Obtaining Assessed Images ->

            # Every image the platform assessed in the connected registries, paginated by offset until the total
            items, offset = [], 0
            while True:
                # A page rejected for too many requests (429) is asked again after a pause
                for attempt in range(RETRIES):
                    response = falcon.get_combined_images(limit=PAGE_SIZE, offset=offset, sort=SORT)
                    if response["status_code"] != 429: break
                    time.sleep(RETRY_WAIT)

                if response["status_code"] != 200:
                    print(f"API returned status code {response['status_code']}. Please validate your token (CLIENT_ID / SECRET_ID).")
                    raise SystemExit(1)

                page = response["body"]["resources"] or []
                items += page
                offset = len(items)
                if not page or offset >= response["body"]["meta"]["pagination"]["total"]: break



            #################################### Part 4: Extracting Fields ->

            empty = "-"
            records = []

            # Convert an ISO datetime (UTC) to local date (UTC-3)
            def format_date(value):
                if not value: return empty
                return (pd.to_datetime(value, utc=True) - pd.Timedelta(hours=3)).strftime("%Y-%m-%d")

            for item in items:
                records.append({
                    "Registry": item.get("registry") or empty,
                    "Repository": item.get("repository") or empty,
                    "Tag": item.get("tag") or empty,
                    "Image Id": item.get("image_id") or empty,
                    "Image Digest": item.get("image_digest") or empty,
                    "Base OS": item.get("base_os") or empty,
                    "Architecture": item.get("architecture") or empty,
                    "First Seen": format_date(item.get("first_seen")),
                    "Last Seen": format_date(item.get("last_seen")),
                    "Containers": item.get("containers", empty),
                    "Packages": item.get("packages", empty),
                    "Vulnerable Layers": item.get("layers_with_vulnerabilities", empty),
                    "Highest Vulnerability Severity": item.get("highest_vulnerability_severity") or empty,
                    "Vulnerabilities": item.get("vulnerabilities", empty),
                    "Highest Detection Severity": item.get("highest_detection_severity") or empty,
                    "Detections": item.get("detections", empty),
                })

            # Most vulnerable images first
            records.sort(key=lambda r: r["Vulnerabilities"] if isinstance(r["Vulnerabilities"], int) else -1, reverse=True)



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
