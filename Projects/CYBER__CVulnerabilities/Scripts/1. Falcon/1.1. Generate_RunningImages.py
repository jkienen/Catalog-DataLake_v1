#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import time
import requests
from urllib.parse import urlparse
import datetime
import pandas as pd
from falconpy import OAuth2, KubernetesProtection, FalconContainer

# ----------------------------------------->

# Results
PROJECT = "CVulnerabilities-RunningImages"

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

# Page size of the running images calls
PAGE_SIZE = 1000

# Fixed sort of the pages (offset pagination without one repeats some records and skips others)
SORT = "image_digest.asc"

# Host names of the same registry (Docker Hub answers under several), all compared as the first one
REGISTRY_ALIASES = {"index.docker.io": "docker.io", "registry-1.docker.io": "docker.io", "registry.hub.docker.com": "docker.io"}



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
            falcon = KubernetesProtection(auth_object=auth)
            falcon_container = FalconContainer(auth_object=auth)



            #################################### Part 3: Obtaining Running Images ->

            # Every image running in a cluster or container host, paginated by offset until the total
            items, offset = [], 0
            while True:
                # A page rejected for too many requests (429) is asked again after a pause
                for attempt in range(RETRIES):
                    response = falcon.read_running_images(limit=PAGE_SIZE, offset=offset, sort=SORT)
                    if response["status_code"] != 429: break
                    time.sleep(RETRY_WAIT)

                if response["status_code"] != 200:
                    print(f"API returned status code {response['status_code']}. Please validate your token (CLIENT_ID / SECRET_ID).")
                    raise SystemExit(1)

                page = response["body"]["resources"] or []
                items += page
                offset = len(items)
                if not page or offset >= response["body"]["meta"]["pagination"]["total"]: break



            # --------------------------------- Part 3.1: Obtaining Connected Registries ->

            # Host name of a registry address, lowercase and with its aliases folded ("https://index.docker.io" -> "docker.io")
            def registry_host(address):
                address = str(address or "").strip().lower()
                host = urlparse(address if "://" in address else f"//{address}").hostname or address
                return REGISTRY_ALIASES.get(host, host)

            response = falcon_container.read_registry_entities(limit=500)
            registries_read = response["status_code"] == 200
            if not registries_read: print(f"Registries returned status code {response['status_code']}. The registry check is left empty.")
            registry_ids = (response["body"].get("resources") or []) if registries_read else []
            registries = (falcon_container.read_registry_entities_by_uuid(ids=registry_ids)["body"].get("resources") or []) if registry_ids else []
            connected = {registry_host(r.get("url")) for r in registries if r.get("url")}



            #################################### Part 4: Extracting Fields ->

            empty = "-"
            records = []

            # Convert an ISO datetime (UTC) to local date (UTC-3)
            def format_date(value):
                if not value: return empty
                return (pd.to_datetime(value, utc=True) - pd.Timedelta(hours=3)).strftime("%Y-%m-%d")

            # Running images change while the pages are read, so an image can still come twice: the first one is kept
            items = list({item["id"]: item for item in reversed(items)}.values())[::-1]

            for item in items:
                clusters = list(dict.fromkeys(c.get("cluster_name") for c in (item.get("cluster_info") or []) if c.get("cluster_name")))
                records.append({
                    "Registry": item.get("image_registry") or empty,
                    "Repository": item.get("image_repository") or empty,
                    "Tag": item.get("image_tag") or empty,
                    "Image Name": item.get("image_name") or empty,
                    "Image Id": item.get("image_id") or empty,
                    "Image Digest": item.get("image_digest") or empty,
                    # Images running on standalone container hosts belong to no cluster
                    "Cluster Name": ", ".join(clusters) or empty,
                    "Hosts": len(item.get("hosts") or []),
                    "Containers": item.get("container_count", empty),
                    "Running Containers": item.get("running_container_count", empty),
                    "Last Seen": format_date(item.get("last_seen")),
                    "Vulnerabilities": item.get("image_vulnerability_count", empty),
                    "Detections": item.get("image_detection_count", empty),
                    # Ok when the platform assessed the image; an unassessed image runs with unknown vulnerabilities
                    "Item: Image Assessed": "Ok" if item.get("image_has_been_assessed") else "Attention",
                    # Ok when the registry the image comes from is connected to the platform (only a connected registry has its images assessed)
                    "Item: Registry Connected": empty if not registries_read else ("Ok" if registry_host(item.get("image_registry")) in connected else "Attention"),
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
