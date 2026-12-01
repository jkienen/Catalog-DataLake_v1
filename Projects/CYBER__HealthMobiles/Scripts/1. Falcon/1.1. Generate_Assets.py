#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import requests
import datetime
import pandas as pd
from falconpy import OAuth2, Hosts, ZeroTrustAssessment

# ----------------------------------------->

# Results
PROJECT = "HealthMobiles-Assets"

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

# Hosts FQL filter: mobile devices only
HOSTS_FILTER = "product_type_desc:'Mobile'"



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
            falcon_hosts = Hosts(auth_object=auth)
            falcon_zta = ZeroTrustAssessment(auth_object=auth)



            #################################### Part 3: Obtaining Assets ->

            # Every mobile device id, paginated by the scroll offset until the total
            ids, offset = [], None
            while True:
                response = falcon_hosts.query_devices_by_filter_scroll(filter=HOSTS_FILTER, limit=5000, **({"offset": offset} if offset else {}))

                if response["status_code"] != 200:
                    print(f"API returned status code {response['status_code']}. Please validate your token (CLIENT_ID / SECRET_ID).")
                    raise SystemExit(1)

                ids += response["body"]["resources"] or []
                pagination = response["body"]["meta"]["pagination"]
                offset = pagination.get("offset")
                if not offset or len(ids) >= pagination["total"]: break

            # Device details, 1000 ids per call (404 is a partial result: the ids that no longer exist are left out, the others are returned)
            assets = []
            for start in range(0, len(ids), 1000):
                response = falcon_hosts.get_device_details(ids=ids[start:start + 1000])
                assets += response["body"].get("resources") or []



            #################################### Part 4: Obtaining Zero Trust Assessment ->

            # Assessment of each device, 1000 aids per call (a device without an assessment is reported as an error and left out; the others are returned)
            assessments = {}
            for start in range(0, len(ids), 1000):
                response = falcon_zta.get_assessment(ids=ids[start:start + 1000])
                for resource in (response["body"].get("resources") or []): assessments[resource["aid"]] = resource



            #################################### Part 5: Extracting Fields ->

            empty = "-"
            records = []

            # Convert the device ISO datetime (UTC) to local date (UTC-3)
            def format_date(value):
                if not value: return empty
                date = datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ") - datetime.timedelta(hours=3)
                return date.strftime("%Y-%m-%d")

            # Score columns, then one Item column per signal - operating system signals first, then sensor signals ("Ok" only when the signal meets the criteria; "no" and "unknown" are "Attention")
            def assessment_columns(assessment):
                if not assessment: return {"Overall Score": empty, "OS Score": empty, "Sensor Score": empty}
                scores = assessment.get("assessment") or {}
                columns = {
                    "Overall Score": scores.get("overall", empty),
                    "OS Score": scores.get("os", empty),
                    "Sensor Score": scores.get("sensor_config", empty),
                }
                items = assessment.get("assessment_items") or {}
                for signal in (items.get("os_signals") or []) + (items.get("sensor_signals") or []):
                    columns[f"Item: {signal['signal_name']}"] = "Ok" if signal["meets_criteria"] == "yes" else "Attention"
                return columns

            for item in assets:
                records.append({
                    "Last Seen": format_date(item.get("last_seen")),
                    "Host Id": item["device_id"],
                    "Host Name": item.get("hostname") or empty,
                    "User Email": item.get("email") or empty,
                    "Host OS": item.get("platform_name") or empty,
                    "OS Version": item.get("os_version") or empty,
                    "Device Model": item.get("system_product_name") or empty,
                    "Host State": (item.get("status") or empty).capitalize(),
                    "Agent Version": item.get("agent_version") or empty,
                    **assessment_columns(assessments.get(item["device_id"])),
                })



            #################################### Part 6: Saving the information ->

            # Only generate reports for these operating systems
            target_os = {"Android"}

            # Save the device records as one CSV per Host OS (each OS has its own signals), adding the reference stamp columns last
            def save_per_os(records, project):
                if not records: return
                df = pd.DataFrame(records)

                for host_os, dataframe in df.groupby("Host OS"):
                    if host_os not in target_os: continue

                    # Keep only the signal columns of this OS, then fill the devices without an assessment with the empty marker
                    dataframe = dataframe.dropna(axis=1, how="all").fillna(empty)

                    # Reference stamp columns — always last
                    dataframe["Reference Month"] = current_date.strftime("%m")
                    dataframe["Reference Year"] = current_date.strftime("%Y")
                    dataframe["Reference Date"] = current_date.strftime("%Y-%m-%d")

                    dataframe.to_csv(os.path.join(dir_to_save_csv, f"{project}_{host_os}.csv"), index=False, encoding="utf-8-sig")

            # Saving data
            save_per_os(records, PROJECT)


        except Exception as err: print(err)

    else: print(".env file exists but is missing some variables!")
else: print(".env file does not exist!")
