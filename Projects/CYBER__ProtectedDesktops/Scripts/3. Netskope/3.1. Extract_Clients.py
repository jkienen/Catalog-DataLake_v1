#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import requests
import datetime
import pandas as pd

# ----------------------------------------->

# Getting current date in format (MM-YYYY)
current_date = datetime.datetime.now()
formatted_date = current_date.strftime("%m-%Y")

# Getting current path for file saving
current_dir = os.path.dirname(os.path.realpath(__file__))
env_path = os.path.join(current_dir, f"../.env")

# Define saving directories
dir_to_save_csv = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/Netskope/desktops-netskope-{formatted_date}.csv")
dir_to_save_json = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/Netskope/desktops-netskope-{formatted_date}.json")

# Auto create DIR
if not os.path.exists(os.path.dirname(dir_to_save_csv)):
    os.makedirs(os.path.dirname(dir_to_save_csv))

# Netskope clients per page (the API accepts less than 5000)
QUERY_LIMIT = 4000

# Readable labels of the Netskope enums (the API sends the label; the documented numbers are kept as a fallback)
CLIENT_STATUS = {0: "Disabled", 1: "Enabled", 2: "Uninstalled"}
CLIENT_EVENTS = {0: "Installed", 1: "Tunnel Up", 2: "Tunnel Down", 3: "Tunnel Down (Secure Forwarder)", 4: "Tunnel Down (Config Error)", 5: "Tunnel Down (Error)", 6: "User Disabled", 7: "User Enabled", 8: "Admin Disabled", 9: "Admin Enabled", 10: "Uninstalled", 11: "Installation Failure"}
CLIENT_OS = {0: "Windows", 1: "Mac", 3: "Android", 4: "Windows Server"}

# Only desktops are inventoried
DESKTOP_OS = {"Windows", "Mac"}

# Module statuses of the client: "status" is Internet Security (Web Filter), "npa_status" is Private Access,
# "status_v2" is the client as a whole (it is "Uninstalled" once the client is removed)



#################################### Part 1: Obtaining Authorization Token ->

# Data obtained from project file
from dotenv import load_dotenv
if os.path.exists(env_path):

    load_dotenv(env_path)

    # Get .env variables
    BASE_URL = os.getenv("BASE_URL")
    CLIENT_ID = os.getenv("CLIENT_ID")
    SECRET_ID = os.getenv("SECRET_ID")
    IDENTITY = "netskope_sample"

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

            # Define local variables (tenant URL and REST API v1 token)
            API_URL = secret["TENANT_URL"].rstrip("/")
            # The tenant URL may be stored without the scheme
            if not API_URL.startswith("http"): API_URL = f"https://{API_URL}"
            API_TOKEN = secret["TOKEN"]



            #################################### Part 3: Obtaining Netskope Clients ->

            # Every client device, paginated by skip until a page comes back short (the token goes in the body, not in the URL)
            clients, skip = [], 0
            while True:
                response = requests.post(f"{API_URL}/api/v1/clients", json={"token": API_TOKEN, "limit": QUERY_LIMIT, "skip": skip})

                if response.status_code != 200:
                    print(f"API returned status code {response.status_code}. Please validate your token (TOKEN).")
                    raise SystemExit(1)

                body = response.json()
                if body.get("status") != "success":
                    print(f"Netskope errors: {body.get('errors')}")
                    raise SystemExit(1)
                page = body.get("data") or []
                # Each client comes wrapped in "attributes"
                clients += [item.get("attributes", item) for item in page]
                skip += len(page)
                if len(page) < QUERY_LIMIT: break



            #################################### Part 4: Extracting Fields ->

            empty = "-"

            # Readable label of an enum value, sent as a number or already as a label
            def label(value, labels):
                if value is None or value == "": return empty
                try: return labels.get(int(value), empty)
                except (TypeError, ValueError): return str(value)

            # Convert an epoch (seconds or milliseconds) or ISO timestamp to local date (UTC-3)
            def format_date(value):
                if not value: return empty
                try:
                    seconds = float(value)
                    date = datetime.datetime.fromtimestamp(seconds / 1000 if seconds > 1e11 else seconds, tz=datetime.timezone.utc)
                except (TypeError, ValueError): date = datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
                return (date - datetime.timedelta(hours=3)).strftime("%Y-%m-%d")

            # Highest client version among the device users ("-" when none is informed)
            def client_version(users):
                versions = [u.get("client_version") for u in (users or []) if u.get("client_version")]
                return max(versions, key=lambda v: [int(p) if p.isdigit() else 0 for p in str(v).split(".")]) if versions else empty

            records = []
            for client in clients:
                host = client.get("host_info") or {}
                event = client.get("last_event") or {}
                system = label(host.get("os"), CLIENT_OS)
                if system not in DESKTOP_OS: continue

                web_filter = label(event.get("status"), CLIENT_STATUS)
                private_access = event.get("npa_status") or empty
                client_status = label(event.get("status_v2"), CLIENT_STATUS)
                records.append({
                    "Name": client.get("hostname") or host.get("hostname") or empty,
                    "Platform": system,
                    "System": f"{system} {host['os_version']}" if host.get("os_version") else system,
                    "Client Version": client.get("client_version") or client_version(client.get("users")),
                    "Web Filter Status": web_filter,
                    "Private Access Status": private_access,
                    "Last Event": label(event.get("event"), CLIENT_EVENTS),
                    "Last Event Service": event.get("service_name") or empty,
                    "Last Event Date": format_date(event.get("timestamp")),
                    # Installed unless the client (or its Internet Security service) was uninstalled
                    "Installed": "Uninstalled" not in (client_status, web_filter),
                    # Each module counts as active when Netskope reports it enabled
                    "Web Filter": web_filter == "Enabled",
                    "Private Access": private_access == "Enabled",
                })



            #################################### Part 5: Saving the information ->

            dataframe = pd.DataFrame(records).fillna(empty)
            dataframe.to_csv(dir_to_save_csv, index=False, encoding="utf-8-sig")
            dataframe.to_json(dir_to_save_json, orient="records")


        except Exception as err: print(err)

    else: print(".env file exists but is missing some variables!")
else: print(".env file does not exist!")
