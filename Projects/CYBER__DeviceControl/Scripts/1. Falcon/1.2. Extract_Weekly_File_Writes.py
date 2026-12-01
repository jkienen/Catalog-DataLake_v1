#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import time
import datetime
import requests
import pandas as pd
from falconpy import NGSIEM

# ----------------------------------------->

# Define base name
BASE = "Device-Control-USB-File-Writes"

# Getting current date
current_date = datetime.datetime.now()

# Getting current path for file saving
current_dir = os.path.dirname(os.path.realpath(__file__))
env_path = os.path.join(current_dir, f"../.env")

# Define time filter to events from last 7 days
end_ms = int((end_time := datetime.datetime.now(datetime.timezone.utc)).timestamp() * 1000)
start_ms = int((start_time := end_time - datetime.timedelta(days=7)).timestamp() * 1000)

# Define saving directories
start_date_str = start_time.strftime("%Y-%m-%d")
end_date_str = end_time.strftime("%Y-%m-%d")
datas_dir = os.path.join(current_dir, "../../Datas/Entry")

# Define auto create DIR
if not os.path.exists(datas_dir):
    os.makedirs(datas_dir)

# NGSIEM query: every file written to a USB device (egress events on the usb channel), with the file, the device, the user and the site the file came from
NGSIEM_QUERY = """
#repo=base_sensor #event_simpleName=DataEgressEnriched Destination.Channel=usb
| DeviceId := format(format="%s_%s_%s", field=[Destination.USBVendorID, Destination.USBProductID, Destination.USBSerialNumber])
| FileOrigin := rename(field="OriginWebLocations[0].Hostname")
| Date := formatTime("%Y-%m-%d %H:%M:%S", field=@timestamp, locale="pt_BR", timezone="America/Sao_Paulo")
| table([Date, DataEgressID, ComputerName, UserName, UserDepartment, event_platform, File.Name, File.Extension, File.FileTypeName, File.FileTypeCategoryName, File.AbsolutePath, DataSize, ContentSHA256HashData, FileOrigin, Destination.USBVendorName, Destination.USBProductName, Destination.USBVendorID, Destination.USBProductID, Destination.USBSerialNumber, DeviceId, Destination.RemovableMediaStorageKindName], sortby=@timestamp, order=desc, limit=max)
""".strip()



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



        #################################### Part 3: Obtaining Falcon Authorization Token ->

        # Init extract data
        try:

            # Define local variables
            CLIENT_ID = secret["CLIENT_ID"]
            SECRET_ID = secret["SECRET_ID"]

            falcon = NGSIEM(client_id=CLIENT_ID, client_secret=SECRET_ID)



            #################################### Part 4: Executing NGSIEM Query ->

            # Start the search job
            response_start = falcon.start_search(repository="search-all", query_string=NGSIEM_QUERY, start=start_ms, end=end_ms)

            if response_start["status_code"] != 200:
                print(f"API returned status code {response_start['status_code']}. Please validate your token (CLIENT_ID / SECRET_ID).")
                raise SystemExit(1)

            # Poll until the job is complete
            while True:
                response_status = falcon.get_search_status(repository="search-all", id=response_start["resources"]["id"])
                body = response_status["body"]
                if body.get("cancelled"): raise RuntimeError(f"NGSIEM search cancelled: {body}")
                if body.get("done"): raw_events = body.get("events", []); break
                time.sleep(3)



            #################################### Part 5: Data Processing ->

            records = []
            empty = "-"

            # Normalize each event returned by NGSIEM
            for event in raw_events:

                device = " ".join(part for part in [event.get("Destination.USBVendorName"), event.get("Destination.USBProductName")] if part)

                record = {
                    "Date":               event.get("Date", empty),
                    "Platform":           event.get("event_platform", empty),
                    "Computer Name":      event.get("ComputerName", empty),
                    "User Name":          event.get("UserName", empty),
                    "User Department":    event.get("UserDepartment", empty),
                    "File Name":          event.get("File.Name", empty),
                    "File Extension":     event.get("File.Extension", empty),
                    "File Type":          event.get("File.FileTypeName", empty),
                    "File Category":      event.get("File.FileTypeCategoryName", empty),
                    "File Path":          event.get("File.AbsolutePath", empty),
                    "File Size (Bytes)":  event.get("DataSize", empty),
                    "File Hash":          event.get("ContentSHA256HashData", empty),
                    "File Origin":        event.get("FileOrigin", empty),
                    "Device Name":        device or empty,
                    "Device Vendor Id":   event.get("Destination.USBVendorID", empty),
                    "Device Product Id":  event.get("Destination.USBProductID", empty),
                    "Device Serial Id":   event.get("Destination.USBSerialNumber", empty),
                    "Device Combined Id": event.get("DeviceId", empty),
                    "Storage Kind":       event.get("Destination.RemovableMediaStorageKindName", empty),
                    "Egress Id":          event.get("DataEgressID", empty),
                    "Reference Month":    current_date.strftime("%m"),
                    "Reference Year":     current_date.strftime("%Y"),
                    "Reference Date":     current_date.strftime("%Y-%m-%d")
                }

                records.append(record)



            #################################### Part 6: Data Saving ->

            df_new = pd.DataFrame(records)

            # Find existing accumulated file (any Device-Control-USB-File-Writes_*.csv)
            existing_file = None
            for f in os.listdir(datas_dir):
                if f.startswith(f"{BASE}_") and f.endswith(".csv"):
                    existing_file = os.path.join(datas_dir, f)
                    break

            # A write already saved by a previous run (overlapping windows) keeps its first record
            if existing_file:
                df_existing = pd.read_csv(existing_file, encoding="utf-8-sig", dtype=str)
                df = pd.concat([df_existing, df_new.astype(str)], ignore_index=True)
                df = df.drop_duplicates(subset=["Egress Id"], keep="first")
            else: df = df_new

            if df.empty:
                print("No USB file writes found in the window.")
                raise SystemExit(0)

            # The history grows run after run and is never cut; newest writes first
            df = df.sort_values("Date", ascending=False)
            df = df.fillna(empty)

            # Filename covers the whole history range
            actual_start = df["Date"].min()[:10] if not df.empty else start_date_str
            new_csv = os.path.join(datas_dir, f"{BASE}_{actual_start}-to-{end_date_str}.csv")
            df.to_csv(new_csv, index=False, encoding="utf-8-sig")

            # Remove old file if filename changed
            if existing_file and existing_file != new_csv: os.remove(existing_file)


        except Exception as err: print(err)

    else: print(".env file exists but is missing some variables!")
else: print(".env file does not exist!")
