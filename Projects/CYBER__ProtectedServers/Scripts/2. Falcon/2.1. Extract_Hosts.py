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
dir_to_save_csv = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/Falcon/hosts-falcon-{formatted_date}.csv")
dir_to_save_json = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/Falcon/hosts-falcon-{formatted_date}.json")

# Auto create DIR
if not os.path.exists(os.path.dirname(dir_to_save_csv)):
    os.makedirs(os.path.dirname(dir_to_save_csv))

# Falcon filter: servers and domain controllers seen in the last day, in the servers host group
LAST_SEEN_DAYS = 1
HOST_GROUP = "0f1e2d3c4b5a69788796a5b4c3d2e1f0"
QUERY_LIMIT = 1000
last_seen = (current_date - datetime.timedelta(days=LAST_SEEN_DAYS)).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
HOSTS_FILTER = f'last_seen:> "{last_seen}" + product_type_desc: "Server", product_type_desc: "Domain Controller", groups:*"{HOST_GROUP}"'

# A sensor on an older major, or this many minor versions behind the newest version found, is outdated
OUTDATED_MINORS = 4

# Hardware vendor / product fragments of a virtual machine (any other hardware reported is a physical host)
VIRTUAL_HARDWARE = ["vmware", "qemu", "openstack", "rdo", "kvm", "virtual", "xen", "innotek", "parallels"]

# A host seen in the last 3 days is on ("Ligada")
STATE_SINCE = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=3)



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

            response = falcon.query_devices_by_filter(limit=QUERY_LIMIT, filter=HOSTS_FILTER)

            if response["status_code"] != 200:
                print(f"API returned status code {response['status_code']}. Please validate your token (CLIENT_ID / SECRET_ID).")
                raise SystemExit(1)

            response = falcon.get_device_details(ids=response["body"]["resources"])
            hosts = response["body"]["resources"]



            #################################### Part 4: Extracting Fields ->

            empty = "-"

            # Virtual or physical host, from the hardware the sensor reports ("-" when it reports none)
            def machine_type(item):
                hardware = f"{item.get('system_manufacturer') or ''} {item.get('system_product_name') or ''}".strip().lower()
                if not hardware: return empty
                return "Virtual" if any(fragment in hardware for fragment in VIRTUAL_HARDWARE) else "Física"

            # "Ligada" when last seen inside the state window, "Desligada" before it, "-" without a date
            def host_state(seen):
                if not seen: return empty
                return "Ligada" if pd.to_datetime(seen, utc=True) >= STATE_SINCE else "Desligada"

            records = []

            for item in hosts:
                tags = item.get("tags", [])
                policies = item["device_policies"]
                prevention = policies.get("prevention", {}).get("applied", False)
                update = policies.get("sensor_update", {}).get("applied", False)

                records.append({
                    "Name": item["hostname"],
                    "Macs": [item.get("mac_address", "").replace("-", ":"), item.get("connection_mac_address", "").replace("-", ":")],
                    "EndLife": "SensorGroupingTags/EndOfSupport" in tags,
                    "RFM": item["reduced_functionality_mode"] == "yes",
                    "Sensor": ".".join(item["agent_version"].split(".")[:2]),
                    # True when the prevention policy is not applied
                    "Prevention": prevention == False,
                    # True when the prevention or the sensor update policy is not applied
                    "Policies": False in [prevention, update],
                    "IP": item.get("local_ip") or empty,
                    "System": item.get("os_version") or empty,
                    "Machine": machine_type(item),
                    "State": host_state(item.get("last_seen")),
                })

            # Major and minor numbers of a "major.minor" version (compared as numbers: 7.9 is older than 7.12)
            def version_key(value): return tuple(int(part) for part in value.split(".")[:2])

            # Sensor becomes True when outdated against the newest version found
            newest = max(version_key(item["Sensor"]) for item in records)
            for item in records:
                major, minor = version_key(item["Sensor"])
                item["Sensor"] = major < newest[0] or minor <= newest[1] - OUTDATED_MINORS



            #################################### Part 5: Saving the information ->

            dataframe = pd.DataFrame(records)
            dataframe.to_csv(dir_to_save_csv, index=False, encoding="utf-8")
            dataframe.to_json(dir_to_save_json, orient="records")


        except Exception as err: print(err)

    else: print(".env file exists but is missing some variables!")
else: print(".env file does not exist!")
