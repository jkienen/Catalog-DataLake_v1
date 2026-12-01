#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import requests
import datetime
import pandas as pd
from tenable.io import TenableIO

# ----------------------------------------->

# Getting current date in format (MM-YYYY)
current_date = datetime.datetime.now()
formatted_date = current_date.strftime("%m-%Y")

# Getting current path for file saving
current_dir = os.path.dirname(os.path.realpath(__file__))
env_path = os.path.join(current_dir, f"../.env")

# Define saving directories
dir_to_save_csv = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/Tenable/hosts-tenable-{formatted_date}.csv")
dir_to_save_json = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/Tenable/hosts-tenable-{formatted_date}.json")

# Auto create DIR
if not os.path.exists(os.path.dirname(dir_to_save_csv)):
    os.makedirs(os.path.dirname(dir_to_save_csv))

# Tenable windows: agents connected in the last 5 days, network scan assets authenticated in the last 10 days
AGENT_LAST_CONNECT = int((current_date - datetime.timedelta(days=5)).timestamp())
SCAN_LAST_AUTHENTICATED = current_date - datetime.timedelta(days=10)

# Weekly scan group each agent platform must belong to
WEEKLY_GROUPS = {"LINUX": "LINUX_WEEKLY", "WINDOWS": "WINDOWS_WEEKLY"}

# A sensor on an older major, or this many minor versions behind the newest version found, is outdated
OUTDATED_MINORS = 4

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
    IDENTITY = "tenable_infra_sample"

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

            # Define tenable request
            tio = TenableIO(CLIENT_ID, SECRET_ID)

            empty = "-"



            #################################### Part 3: Obtaining Tenable Agents ->

            agents = [agent for agent in tio.agents.list() if agent.get("last_connect", 0) > AGENT_LAST_CONNECT]



            #################################### Part 4: Obtaining Agent Assets ->

            # Every MAC address an asset reports, from its interfaces or, without them, from the asset itself
            def asset_macs(asset):
                return list({mac for iface in asset.get("network_interfaces", []) for mac in iface.get("mac_addresses", [])}) or asset.get("mac_addresses") or [empty]

            # "Ligada" when last seen inside the state window, "Desligada" before it, "-" without a date (epoch seconds or ISO date)
            def host_state(seen):
                if not seen: return empty
                seen = pd.to_datetime(seen, unit="s", utc=True) if isinstance(seen, (int, float)) else pd.to_datetime(seen, utc=True)
                return "Ligada" if seen >= STATE_SINCE else "Desligada"

            # First operating system an asset reports
            def asset_system(asset):
                return (asset.get("operating_systems") or [empty])[0]

            # Lookup: agent uuid -> asset of the agent (the last asset of an agent wins)
            assets_by_agent = {}
            for asset in tio.exports.assets(sources=["NESSUS_AGENT"]):
                assets_by_agent[asset.get("agent_uuid", empty)] = asset



            #################################### Part 5: Obtaining Network Scan Assets ->

            scans = tio.exports.assets(last_authenticated_scan_time=SCAN_LAST_AUTHENTICATED, sources=["NESSUS_SCAN"])



            #################################### Part 6: Extracting Fields ->

            records = []

            # Agents whose asset was found
            for agent in agents:
                asset = assets_by_agent.get(agent["uuid"].replace("-", ""))
                if asset is None: continue
                macs = asset_macs(asset)

                groups = [group["name"] for group in agent.get("groups", [])]
                records.append({
                    "Name": agent["name"],
                    "Macs": macs,
                    "Type": "NESSUS_AGENT",
                    # True when the agent is outside the weekly scan group of its platform
                    "Groups": not any(agent.get("platform") == platform and group in groups for platform, group in WEEKLY_GROUPS.items()),
                    "Sensor": ".".join(agent.get("core_version", "0.0").split(".")[:2]),
                    # True when the agent was never scanned
                    "Scanned": agent.get("last_scanned") is None,
                    "Health": agent.get("health_state_name", empty),
                    "IP": agent.get("ip") or empty,
                    "System": asset_system(asset),
                    "State": host_state(agent.get("last_connect")),
                })

            # Network scan assets without an agent (an agent asset is already covered by its agent record), with at least one MAC address
            for asset in scans:
                if asset.get("has_agent"): continue
                macs = asset_macs(asset)
                if macs == [empty]: continue

                records.append({
                    "Name": (asset.get("hostnames") or asset.get("fqdns") or [empty])[0],
                    "Macs": macs,
                    "Type": "NESSUS_SCAN",
                    "Groups": False,
                    "Sensor": False,
                    "Scanned": False,
                    "Health": False,
                    "IP": (asset.get("ipv4s") or [empty])[0],
                    "System": asset_system(asset),
                    "State": host_state(asset.get("last_seen")),
                })

            # Major and minor numbers of a "major.minor" version (compared as numbers: 10.9 is older than 10.10)
            def version_key(value): return tuple(int(part) for part in value.split(".")[:2])

            # Sensor becomes True, for agents only, when outdated against the newest version found
            agent_records = [item for item in records if isinstance(item["Sensor"], str)]
            newest = max(version_key(item["Sensor"]) for item in agent_records)
            for item in agent_records:
                major, minor = version_key(item["Sensor"])
                item["Sensor"] = major < newest[0] or minor <= newest[1] - OUTDATED_MINORS



            #################################### Part 7: Saving the information ->

            dataframe = pd.DataFrame(records)
            dataframe.to_csv(dir_to_save_csv, index=False, encoding="utf-8")
            dataframe.to_json(dir_to_save_json, orient="records")


        except Exception as err: print(err)

    else: print(".env file exists but is missing some variables!")
else: print(".env file does not exist!")
