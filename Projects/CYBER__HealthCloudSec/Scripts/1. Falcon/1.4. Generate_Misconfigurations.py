#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import requests
import datetime
import pandas as pd
from falconpy import CloudSecurityDetections

# ----------------------------------------->

# Results
PROJECT = "HealthCloudSec-Misconfigurations"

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

# IOM FQL filter: every evaluated rule except the informational ones
RULES_FILTER = "severity:!'informational'"

# Cloud providers as the console names them (any other value is capitalized)
PROVIDERS = {"gcp": "GCP", "aws": "AWS", "azure": "Azure", "oci": "OCI", "kubernetes": "Kubernetes"}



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

            # Define falcon request
            falcon = CloudSecurityDetections(client_id=CLIENT_ID, client_secret=SECRET_ID)



            #################################### Part 3: Obtaining Misconfigurations ->

            # Every evaluated rule with its failing and assessed resources, paginated by offset until the total
            rules, offset = [], 0
            while True:
                response = falcon.get_combined_iom_by_rule(filter=RULES_FILTER, limit=500, offset=offset)

                if response["status_code"] != 200:
                    print(f"API returned status code {response['status_code']}. Please validate your token (CLIENT_ID / SECRET_ID).")
                    raise SystemExit(1)

                page = response["body"]["resources"] or []
                rules += page
                offset = len(rules)
                if not page or offset >= response["body"]["meta"]["pagination"]["total"]: break



            #################################### Part 4: Extracting Fields ->

            empty = "-"
            records = []

            # Distinct values of one key across the compliance controls of a rule, in their order, comma separated
            def distinct(controls, key):
                values = list(dict.fromkeys(str(value) for value in (key(c) for c in controls) if value))
                return ", ".join(values) or empty

            # The control shown for a rule: its first CIS control, else its first control
            def main_control(controls):
                return next((c for c in controls if c.get("framework") == "CIS"), controls[0] if controls else {})

            for item in rules:
                rule = item.get("rule") or {}
                controls = item.get("compliance") or []
                control = main_control(controls)
                failing = item.get("misconfigurations") or 0
                assessed = item.get("assessed_assets") or 0

                records.append({
                    "Cloud Provider": PROVIDERS.get(item.get("cloud_provider"), str(item.get("cloud_provider") or empty).capitalize()),
                    # Kubernetes rules have no account and no region
                    "Account Id": item.get("account_id") or empty,
                    "Region": item.get("region") or empty,
                    "Rule Name": rule.get("rule_name") or empty,
                    "Rule Id": rule.get("rule_id") or empty,
                    "Severity": str(item.get("severity") or empty).capitalize(),
                    "Misconfigurations": failing,
                    "Assessed Assets": assessed,
                    "Failure Rate (%)": round(failing / assessed * 100, 1) if assessed else empty,
                    "Control": control.get("name") or empty,
                    "Control Type": control.get("type") or empty,
                    "Frameworks": distinct(controls, lambda c: c.get("framework")),
                    "Benchmarks": distinct(controls, lambda c: " ".join((b.get("name") or "") for b in (c.get("benchmarks") or [])[:1])),
                    # Ok when no resource fails the rule
                    "Item: Rule Compliance": "Ok" if failing == 0 else "Attention",
                })

            # Most failing resources first
            records.sort(key=lambda r: r["Misconfigurations"], reverse=True)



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
