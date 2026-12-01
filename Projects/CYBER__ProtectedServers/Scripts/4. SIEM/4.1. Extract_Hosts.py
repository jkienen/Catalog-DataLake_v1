#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import requests
import datetime
import pandas as pd
from collections import defaultdict

# ----------------------------------------->

# Getting current date in format (MM-YYYY)
current_date = datetime.datetime.now()
formatted_date = current_date.strftime("%m-%Y")

# Getting current path for file saving
current_dir = os.path.dirname(os.path.realpath(__file__))
env_path = os.path.join(current_dir, f"../.env")

# Define saving directories
dir_to_save_csv = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/SIEM/hosts-siem-{formatted_date}.csv")
dir_to_save_json = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/SIEM/hosts-siem-{formatted_date}.json")

# History of the agents removed for being without connection (Part 4.1)
dir_to_save_csv_disconnected = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/SIEM/hosts-siem-disconnected-{formatted_date}.csv")
dir_to_save_json_disconnected = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/SIEM/hosts-siem-disconnected-{formatted_date}.json")

# Auto create DIR
if not os.path.exists(os.path.dirname(dir_to_save_csv)):
    os.makedirs(os.path.dirname(dir_to_save_csv))

# SIEM queries: active agents, and the MAC address of each agent network interface
AGENTS_PARAMS = {"status": "active", "select": "id,name,version,ip,os.name,os.version,lastKeepAlive", "limit": 1200}
INTERFACES_PARAMS = {"select": "mac", "limit": 80, "wait_for_complete": True}

# MAC addresses that identify no host
INVALID_MACS = {"00:00:00:00:00:00", "ee:ee:ee:ee:ee:ee"}

# A sensor on an older major, or this many minor versions behind the newest version found, is outdated
OUTDATED_MINORS = 4

# A host seen in the last 3 days is on ("Ligada")
STATE_SINCE = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=3)

# Agents without connection for more than this many days are removed from SIEM (Part 4.1)
DISCONNECTED_DAYS = 7

# SIEM query: agents disconnected, or never connected, for more than DISCONNECTED_DAYS - counted from the last
# keep alive, or from the registration for an agent that never connected - one page of up to 500 at a time
DISCONNECTED_PARAMS = {"status": "disconnected,never_connected", "older_than": f"{DISCONNECTED_DAYS}d",
                       "select": "id,name,ip,os.name,os.version,status,lastKeepAlive,dateAdd", "limit": 500}

# Status of the SIEM API -> status written in the history
DISCONNECTED_STATUS = {"disconnected": "Disconnected", "never_connected": "Never Connected"}

# Removal call: status "all" and older_than "0s", so it deletes exactly the agent ids sent (the selection is made by the query above)
DELETE_PARAMS = {"status": "all", "older_than": "0s"}

# Agent ids sent per removal call
DELETE_BATCH = 500



#################################### Part 1: Obtaining Authorization Token ->

# Data obtained from project file
from dotenv import load_dotenv
if os.path.exists(env_path):

    load_dotenv(env_path)

    # Get .env variables
    BASE_URL = os.getenv("BASE_URL")
    CLIENT_ID = os.getenv("CLIENT_ID")
    SECRET_ID = os.getenv("SECRET_ID")
    IDENTITY = "siem_sample"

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
            API_URL = secret["API_URL"]
            CLIENT_ID = secret["CLIENT_ID"]
            SECRET_ID = secret["SECRET_ID"]



            #################################### Part 3: Obtaining SIEM Authorization Token ->

            # TLS certificate verification is disabled for every SIEM call
            response = requests.post(f"{API_URL}/security/user/authenticate", auth=(CLIENT_ID, SECRET_ID), verify=False)

            if response.status_code != 200:
                print(f"API returned status code {response.status_code}. Please validate your token (CLIENT_ID / SECRET_ID).")
                raise SystemExit(1)

            headers = {"Authorization": f"Bearer {response.json()['data']['token']}"}



            #################################### Part 4: Obtaining SIEM Agents ->

            agents = requests.get(f"{API_URL}/agents", headers=headers, params=AGENTS_PARAMS, verify=False).json()["data"]["affected_items"]

            # --------------------------------- Part 4.1: Removing Agents Without Connection in SIEM ->

            # Agents disconnected or never connected for more than DISCONNECTED_DAYS, paginated by offset until the total
            disconnected, offset = [], 0
            while True:
                page = requests.get(f"{API_URL}/agents", headers=headers, params={**DISCONNECTED_PARAMS, "offset": offset}, verify=False).json()["data"]
                disconnected += page["affected_items"]
                offset = len(disconnected)
                if not page["affected_items"] or offset >= page["total_affected_items"]: break

            # Convert an ISO datetime (UTC) to local date (UTC-3)
            def local_date(value):
                if not value: return "-"
                return (datetime.datetime.fromisoformat(value) - datetime.timedelta(hours=3)).strftime("%Y-%m-%d")

            # History of the agents removed, saved before the removal so it survives a failed call: the last keep alive
            # of a disconnected agent, or the registration of one that never connected, marks the start of the days offline
            history = []
            for agent in disconnected:
                since = agent.get("lastKeepAlive") if agent.get("status") == "disconnected" else agent.get("dateAdd")
                history.append({
                    "Name": agent["name"],
                    # an agent that never connected has no IP of its own: the API sends "any"
                    "IP": agent.get("ip") if agent.get("ip") not in (None, "", "any") else "-",
                    "System": " ".join(part for part in [(agent.get("os") or {}).get("name"), (agent.get("os") or {}).get("version")] if part) or "-",
                    "Status": DISCONNECTED_STATUS.get(agent.get("status"), agent.get("status") or "-"),
                    "Last Keep Alive": local_date(agent.get("lastKeepAlive")) if agent.get("status") == "disconnected" else "-",
                    "Registered": local_date(agent.get("dateAdd")),
                    "Days Offline": (datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(since)).days if since else "-",
                })

            columns = ["Name", "IP", "System", "Status", "Last Keep Alive", "Registered", "Days Offline"]
            dataframe_disconnected = pd.DataFrame(history, columns=columns)
            dataframe_disconnected.to_csv(dir_to_save_csv_disconnected, index=False, encoding="utf-8")
            dataframe_disconnected.to_json(dir_to_save_json_disconnected, orient="records")

            # Removed in batches of agent ids
            for start in range(0, len(disconnected), DELETE_BATCH):
                batch = disconnected[start:start + DELETE_BATCH]
                for item in history[start:start + DELETE_BATCH]:
                    print(f"[DELETE] {item['Name']} | {item['Status']} | Days offline: {item['Days Offline']}")
                #requests.delete(f"{API_URL}/agents", headers=headers, params={"agents_list": ",".join(agent["id"] for agent in batch), **DELETE_PARAMS}, verify=False)

            # --------------------------------- ->



            #################################### Part 5: Obtaining Agents Network Interfaces ->

            params = {"agents_list": ",".join(agent["id"] for agent in agents), **INTERFACES_PARAMS}
            interfaces = requests.get(f"{API_URL}/experimental/syscollector/netiface", headers=headers, params=params, verify=False).json()["data"]["affected_items"]



            #################################### Part 6: Extracting Fields ->

            empty = "-"

            # "Ligada" when the last keep alive is inside the state window, "Desligada" before it, "-" without a date
            def host_state(seen):
                if not seen: return empty
                return "Ligada" if datetime.datetime.fromisoformat(seen) >= STATE_SINCE else "Desligada"

            # Lookup: agent id -> valid MAC addresses of its interfaces
            macs_by_agent = defaultdict(list)
            for item in interfaces:
                agent_id = item.get("agent_id")
                mac = item.get("mac")
                if agent_id and mac and mac.lower() not in INVALID_MACS:
                    macs_by_agent[agent_id].append(mac)

            records = []
            for agent in agents:
                records.append({
                    "Name": agent["name"],
                    "Macs": macs_by_agent.get(agent["id"], []),
                    "Sensor": ".".join(agent["version"].split("v")[-1].split(".")[:2]),
                    "IP": agent.get("ip") or empty,
                    "System": " ".join(part for part in [(agent.get("os") or {}).get("name"), (agent.get("os") or {}).get("version")] if part) or empty,
                    "State": host_state(agent.get("lastKeepAlive")),
                })

            # Major and minor numbers of a "major.minor" version (compared as numbers: 4.9 is older than 4.12)
            def version_key(value): return tuple(int(part) for part in value.split(".")[:2])

            # Sensor becomes True when outdated against the newest version found
            newest = max(version_key(item["Sensor"]) for item in records)
            for item in records:
                major, minor = version_key(item["Sensor"])
                item["Sensor"] = major < newest[0] or minor <= newest[1] - OUTDATED_MINORS



            #################################### Part 7: Saving the information ->

            dataframe = pd.DataFrame(records)
            dataframe.to_csv(dir_to_save_csv, index=False, encoding="utf-8")
            dataframe.to_json(dir_to_save_json, orient="records")


        except Exception as err: print(err)

    else: print(".env file exists but is missing some variables!")
else: print(".env file does not exist!")
