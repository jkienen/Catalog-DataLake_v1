#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import requests
import datetime
import pandas as pd
from falconpy import OAuth2, KubernetesProtection, UnidentifiedContainers, AdmissionControlPolicies

# ----------------------------------------->

# Results
PROJECT = "HealthCloudSec-Clusters"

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
            falcon_unidentified = UnidentifiedContainers(auth_object=auth)
            falcon_admission = AdmissionControlPolicies(auth_object=auth)



            #################################### Part 3: Obtaining Clusters ->

            # Every cluster, paginated by offset until the total
            clusters, offset = [], 0
            while True:
                response = falcon.read_clusters_combined_v2(limit=500, offset=offset)

                if response["status_code"] != 200:
                    print(f"API returned status code {response['status_code']}. Please validate your token (CLIENT_ID / SECRET_ID).")
                    raise SystemExit(1)

                page = response["body"]["resources"] or []
                clusters += page
                offset = len(clusters)
                if not page or offset >= response["body"]["meta"]["pagination"]["total"]: break



            #################################### Part 4: Obtaining Cluster Counts ->

            # Count returned by an aggregate call for one cluster ("-" when the call fails)
            def count(response):
                if response["status_code"] != 200: print(f"Count returned status code {response['status_code']}. That column is left empty."); return None
                return sum(item.get("count", 0) for item in (response["body"].get("resources") or []))

            # Numerator (containers with sensor) and denominator (all containers) of the sensor coverage of one cluster
            def coverage(response):
                if response["status_code"] != 200: print(f"Sensor coverage returned status code {response['status_code']}. Those columns are left empty."); return None, None
                buckets = {b["label"]: b["count"] for item in (response["body"].get("resources") or []) for b in (item.get("buckets") or [])}
                return buckets.get("numerator"), buckets.get("denominator")

            counts = {}
            for cluster in clusters:
                cluster_filter = f"cluster_id:'{cluster['cluster_id']}'"
                counts[cluster["cluster_id"]] = {
                    "nodes": count(falcon.read_node_count(filter=cluster_filter)),
                    "pods": count(falcon.read_pod_counts(filter=cluster_filter)),
                    "containers": count(falcon.read_container_counts(filter=cluster_filter)),
                    "coverage": coverage(falcon.read_sensor_coverage(filter=cluster_filter)),
                    "unidentified": count(falcon_unidentified.read_count(filter=cluster_filter)),
                }



            # --------------------------------- Part 4.1: Obtaining Admission Control ->

            # The API does not say which policy each cluster follows: the enabled policy with the highest precedence (lowest number) is taken, else the default one
            response = falcon_admission.query_policies(limit=500)
            admission_ids = (response["body"].get("resources") or []) if response["status_code"] == 200 else []
            if response["status_code"] != 200: print(f"Admission control returned status code {response['status_code']}. Those columns are left empty.")
            admission_policies = (falcon_admission.get_policies(ids=admission_ids)["body"].get("resources") or []) if admission_ids else []
            enabled_policies = sorted((p for p in admission_policies if p.get("is_enabled")), key=lambda p: p.get("precedence") or 0)
            admission = enabled_policies[0] if enabled_policies else next((p for p in admission_policies if p.get("is_default")), None)



            #################################### Part 5: Extracting Fields ->

            empty = "-"
            records = []

            # Convert an ISO datetime (UTC) to local date (UTC-3)
            def format_date(value):
                if not value: return empty
                return (pd.to_datetime(value, utc=True) - pd.Timedelta(hours=3)).strftime("%Y-%m-%d")

            # Enforcement of the admission policy: "Disabled" when the policy or every rule is off, else the actions its active rules take ("Alert", "Block", or both)
            def enforcement(policy):
                if not policy: return empty
                if not policy.get("is_enabled"): return "Disabled"
                rules = [r for g in (policy.get("rule_groups") or []) for r in (g.get("default_rules") or []) + (g.get("custom_rules") or [])]
                actions = sorted({str(r.get("action")) for r in rules if r.get("action") and str(r.get("action")).lower() != "disabled"})
                return " / ".join(actions) if actions else "Disabled"

            # Image assessment settings of the default rule group of the admission policy
            default_group = next((g for g in ((admission or {}).get("rule_groups") or []) if g.get("is_default")), {})
            image_assessment = default_group.get("image_assessment") or {}

            for cluster in clusters:
                cloud = cluster.get("cloud_provider_info") or {}
                agent = cluster.get("agent_coverage") or {}
                numbers = counts[cluster["cluster_id"]]
                with_sensor, total = numbers["coverage"]
                containers = numbers["containers"]

                records.append({
                    "Cluster Name": cluster.get("cluster_name") or empty,
                    "Cluster Id": cluster["cluster_id"],
                    "Provider": cloud.get("cloud_provider") or empty,
                    "Cloud Service": cloud.get("cloud_service") or empty,
                    "Region": cloud.get("cloud_region") or empty,
                    "Kubernetes Version": cluster.get("kubernetes_version") or empty,
                    "Cluster Status": cluster.get("cluster_status") or empty,
                    "Management Status": cluster.get("management_status") or empty,
                    "KAC Installed": bool(agent.get("kac_coverage")),
                    "KAC Version": agent.get("kac_config_build") or empty,
                    "KAC Last Seen": format_date(agent.get("kac_last_seen")),
                    "Admission Enforcement": enforcement(admission),
                    "Image Assessment": empty if not admission else ("Enabled" if image_assessment.get("enabled") else "Disabled"),
                    "Unassessed Images": image_assessment.get("unassessed_handling") or empty,
                    "Last Seen": format_date((cluster.get("timestamps") or {}).get("last_seen")),
                    "Nodes": empty if numbers["nodes"] is None else numbers["nodes"],
                    "Pods": empty if numbers["pods"] is None else numbers["pods"],
                    "Containers": empty if containers is None else containers,
                    # Coverage only exists for a cluster whose containers the sensor sees
                    "Containers With Sensor": with_sensor if containers else empty,
                    "Sensor Coverage (%)": round(with_sensor / total * 100, 1) if containers and total else empty,
                    "Unidentified Containers": empty if numbers["unidentified"] is None else numbers["unidentified"],
                    # Ok when the Kubernetes Admission Controller is installed
                    "Item: Admission Controller": "Ok" if agent.get("kac_coverage") else "Attention",
                    # Ok when at least one node of the cluster runs a sensor the platform sees
                    "Item: Node Sensor": "Ok" if numbers["nodes"] else "Attention",
                })



            #################################### Part 6: Saving the information ->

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
