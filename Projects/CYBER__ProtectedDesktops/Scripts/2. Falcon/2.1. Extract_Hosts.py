#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import requests
import datetime
import pandas as pd
from falconpy import Hosts

# ----------------------------------------->

# Getting current date in format (MM-YYYY)
current_date = datetime.datetime.now()
formatted_date = current_date.strftime("%m-%Y")

# Getting current path for file saving
current_dir = os.path.dirname(os.path.realpath(__file__))
env_path = os.path.join(current_dir, f"../.env")

# Define saving directories
dir_to_save_csv = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/Falcon/desktops-falcon-{formatted_date}.csv")
dir_to_save_json = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/Falcon/desktops-falcon-{formatted_date}.json")

# Auto create DIR
if not os.path.exists(os.path.dirname(dir_to_save_csv)):
    os.makedirs(os.path.dirname(dir_to_save_csv))

# Falcon filter: every workstation with a sensor (Windows and Mac)
HOSTS_FILTER = "product_type_desc:'Workstation'"

# Host ids per query page (scroll) and per details call
QUERY_LIMIT = 5000
DETAILS_BATCH = 1000

# Logins that are not a person: the machine account (ends with "$") and the built-in service accounts
SYSTEM_LOGINS = {"system", "local service", "network service"}

# A sensor seen in the last 3 days is online
ONLINE_SINCE = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=3)



#################################### Part 1: Obtaining Authorization Token ->

# Data obtained from project file
from dotenv import load_dotenv
if os.path.exists(env_path):

    load_dotenv(env_path)

    # Get .env variables
    BASE_URL = os.getenv("BASE_URL")
    CLIENT_ID = os.getenv("CLIENT_ID")
    SECRET_ID = os.getenv("SECRET_ID")
    IDENTITY = "crowdstrike_infra_sample"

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
            falcon = Hosts(client_id=CLIENT_ID, client_secret=SECRET_ID)



            #################################### Part 3: Obtaining Falcon Hosts ->

            # Every workstation id, paginated by the scroll offset until the total
            ids, offset = [], None
            while True:
                response = falcon.query_devices_by_filter_scroll(limit=QUERY_LIMIT, filter=HOSTS_FILTER, offset=offset)

                if response["status_code"] != 200:
                    print(f"API returned status code {response['status_code']}. Please validate your token (CLIENT_ID / SECRET_ID).")
                    raise SystemExit(1)

                page = response["body"]["resources"] or []
                ids += page
                pagination = response["body"]["meta"]["pagination"]
                offset = pagination.get("offset")
                if not page or len(ids) >= pagination.get("total", 0): break

            # Host details, in batches
            hosts = []
            for start in range(0, len(ids), DETAILS_BATCH):
                response = falcon.get_device_details(ids=ids[start:start + DETAILS_BATCH])
                # 404 is a partial result: some ids no longer exist, the others are still returned
                if response["status_code"] not in (200, 404): print(f"Hosts API returned status code {response['status_code']}. Those hosts are left out.")
                hosts += response["body"].get("resources") or []



            #################################### Part 4: Extracting Fields ->

            empty = "-"

            # Convert Falcon ISO datetime (UTC) to local date (UTC-3)
            def format_date(value):
                if not value: return empty
                date = datetime.datetime.fromisoformat(value.replace("Z", "+00:00")) - datetime.timedelta(hours=3)
                return date.strftime("%Y-%m-%d")

            # True when the sensor was seen inside the online window
            def is_online(seen):
                return bool(seen) and datetime.datetime.fromisoformat(seen.replace("Z", "+00:00")) >= ONLINE_SINCE

            # Last user logged in to the host, lowercase ("-" for a machine or service account, or when none is informed)
            def last_login_user(item):
                user = (item.get("last_login_user") or "").strip().lower()
                return empty if not user or user.endswith("$") or user in SYSTEM_LOGINS else user

            records = []
            for item in hosts:
                records.append({
                    "Name": item.get("hostname") or empty,
                    "AID": item.get("device_id") or empty,
                    "Platform": item.get("platform_name") or empty,
                    "System": item.get("os_version") or empty,
                    "IP": item.get("local_ip") or empty,
                    "Sensor Version": item.get("agent_version") or empty,
                    "Last Login User": last_login_user(item),
                    "Last Seen": format_date(item.get("last_seen")),
                    "Online": is_online(item.get("last_seen")),
                })



            #################################### Part 5: Saving the information ->

            dataframe = pd.DataFrame(records).fillna(empty)
            dataframe.to_csv(dir_to_save_csv, index=False, encoding="utf-8-sig")
            dataframe.to_json(dir_to_save_json, orient="records")


        except Exception as err: print(err)

    else: print(".env file exists but is missing some variables!")
else: print(".env file does not exist!")
