#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import requests
import datetime
import pandas as pd
from falconpy import OAuth2, KubernetesProtection, Hosts

# ----------------------------------------->

# Results
PROJECT = "HealthCloudSec-Nodes"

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

# Host names looked up in the Hosts API per call
HOSTS_BATCH = 100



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
            falcon_hosts = Hosts(auth_object=auth)



            #################################### Part 3: Obtaining Nodes ->

            # Every host running containers (cluster nodes and standalone container hosts), paginated by offset until the total
            nodes, offset = [], 0
            while True:
                response = falcon.read_nodes_combined(limit=200, offset=offset)

                if response["status_code"] != 200:
                    print(f"API returned status code {response['status_code']}. Please validate your token (CLIENT_ID / SECRET_ID).")
                    raise SystemExit(1)

                page = response["body"]["resources"] or []
                nodes += page
                offset = len(nodes)
                if not page or offset >= response["body"]["meta"]["pagination"]["total"]: break



            # --------------------------------- Part 3.1: Obtaining Falcon Hosts ->

            # The container inventory does not always link a host to its Falcon sensor: the Hosts API is the source of truth,
            # looked up by host name (Kubernetes cluster entries are not sensors and are left out)
            falcon_by_name = {}
            names = sorted({node["node_name"] for node in nodes if node.get("node_name")})
            for start in range(0, len(names), HOSTS_BATCH):
                batch = ",".join("'" + name.replace("'", "") + "'" for name in names[start:start + HOSTS_BATCH])
                response = falcon_hosts.query_devices_by_filter_combined(filter=f"hostname:[{batch}]+platform_name:!'K8S'", limit=5000)
                if response["status_code"] != 200: print(f"Hosts returned status code {response['status_code']}. Those hosts rely on the container inventory only."); continue
                for host in response["body"]["resources"] or []: falcon_by_name[str(host.get("hostname", "")).lower()] = host



            #################################### Part 4: Extracting Fields ->

            empty = "-"
            records = []

            # Convert an ISO datetime (UTC) to local date (UTC-3)
            def format_date(value):
                if not value: return empty
                return (pd.to_datetime(value, utc=True) - pd.Timedelta(hours=3)).strftime("%Y-%m-%d")

            for node in nodes:
                # The first agent the host reports (the Falcon sensor, or the admission controller on a control plane node)
                agent = (node.get("agents") or [{}])[0]
                host = falcon_by_name.get(str(node.get("node_name", "")).lower())

                records.append({
                    "Node Name": node.get("node_name") or empty,
                    # Standalone container hosts belong to no cluster
                    "Cluster Name": node.get("cluster_name") or empty,
                    "Cloud Name": node.get("cloud_name") or empty,
                    "OS": node.get("os") or empty,
                    "Container Runtime Version": node.get("container_runtime_version") or empty,
                    "Kubernetes Version": node.get("kubernetes_version") or empty,
                    "First Seen": format_date(node.get("first_seen")),
                    "Last Seen": format_date(node.get("last_seen")),
                    # The Falcon sensor of the host (its version as the console shows it), else the agent the container inventory reports
                    "Sensor Type": f"Falcon sensor for {str(host.get('platform_name')).lower()}" if host else agent.get("type") or empty,
                    "Sensor Version": host.get("agent_version") or empty if host else agent.get("build") or empty,
                    # True when the sensor sees the containers of the host
                    "Container Visibility": bool(node.get("linux_sensor_coverage")),
                    # Ok when the host runs the Falcon sensor, by the container inventory or by the Hosts API
                    "Item: Falcon Sensor": "Ok" if node.get("linux_sensor_coverage") or host else "Attention",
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
