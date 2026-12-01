#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import re
import requests
import datetime
import pandas as pd
from falconpy import OAuth2, CSPMRegistration, CloudOCIRegistration, FalconContainer

# ----------------------------------------->

# Results
PROJECT = "HealthCloudSec-Connectors"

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

# Image registry types, as the console names them (any other type is shown capitalized)
REGISTRY_TYPES = {
    "dockerhub": "Docker Hub", "harbor": "Harbor", "gar": "Google Artifact Registry", "gcr": "Google Container Registry",
    "ecr": "Amazon ECR", "acr": "Azure Container Registry", "quay.io": "Quay", "artifactory": "JFrog Artifactory",
    "github": "GitHub", "gitlab": "GitLab", "nexus": "Sonatype Nexus", "openshift": "OpenShift", "oracle": "Oracle Registry",
}

# Account status prefix the API puts before the readable status
STATUS_PREFIX = "Event_DiscoverAccountStatus"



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

            # Define falcon requests (one token shared by every service)
            auth = OAuth2(client_id=CLIENT_ID, client_secret=SECRET_ID)
            falcon_cspm = CSPMRegistration(auth_object=auth)
            falcon_oci = CloudOCIRegistration(auth_object=auth)
            falcon_container = FalconContainer(auth_object=auth)



            #################################### Part 3: Obtaining Cloud Accounts ->

            # Resources of a read call (an empty list when nothing is registered; 207 is a partial answer that still carries the resources)
            def resources(response):
                if response["status_code"] not in (200, 207): print(f"{response.get('url', 'Call')} returned status code {response['status_code']}. Those connectors are left out."); return []
                return response["body"].get("resources") or []

            response = falcon_cspm.get_gcp_account(limit=500)

            if response["status_code"] not in (200, 207):
                print(f"API returned status code {response['status_code']}. Please validate your token (CLIENT_ID / SECRET_ID).")
                raise SystemExit(1)

            gcp_accounts = response["body"].get("resources") or []
            aws_accounts = resources(falcon_cspm.get_aws_account(limit=500))
            azure_accounts = resources(falcon_cspm.get_azure_account(limit=500))
            azure_groups = resources(falcon_cspm.get_azure_management_group(limit=500))

            # OCI answers 204 (no content) when no tenancy is registered
            response = falcon_oci.get_account(limit=500)
            oci_accounts = (response["body"].get("resources") or []) if response["status_code"] == 200 else []

            # Scan schedule of each cloud platform
            schedules = {s.get("cloud_platform", "").lower(): s for s in resources(falcon_cspm.get_scan_schedule())}



            #################################### Part 4: Obtaining Image Registries ->

            registry_ids = resources(falcon_container.read_registry_entities(limit=500))
            registries = resources(falcon_container.read_registry_entities_by_uuid(ids=registry_ids)) if registry_ids else []



            #################################### Part 5: Extracting Fields ->

            empty = "-"
            records = []

            # Convert an ISO datetime (UTC) to local date (UTC-3)
            def format_date(value):
                if not value: return empty
                return (pd.to_datetime(value, utc=True) - pd.Timedelta(hours=3)).strftime("%Y-%m-%d")

            # Readable text of an API enum ("Event_DiscoverAccountStatusSetupIncomplete" -> "Setup Incomplete", "error__credentials_expired" -> "Error - Credentials Expired")
            def readable(value):
                if not value: return empty
                value = str(value).replace(STATUS_PREFIX, "")
                if "_" in value: return " - ".join(part.replace("_", " ").title() for part in value.split("__"))
                return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", value)

            # Conditions that are not met (status other than "True"), as "<reason>: <message>"
            def failed_conditions(conditions):
                return [f"{c.get('reason') or c.get('type')}: {c.get('message')}" if c.get("message") else str(c.get("reason") or c.get("type")) for c in (conditions or []) if str(c.get("status")) != "True"]

            # Scan columns of an account, from the scan schedule of its platform
            def scan_columns(provider):
                schedule = schedules.get(provider.lower(), {})
                return {"Last Scan": format_date(schedule.get("last_scan_completed_at")), "Next Scan": format_date(schedule.get("next_scan_timestamp"))}

            # One record per cloud account: the permission conditions and the service account (credential) conditions decide the two checks
            def account_record(provider, connector_id, name, scope, account):
                permissions = failed_conditions(account.get("conditions"))
                permissions += [f"{p.get('name')}: {readable(p.get('status'))}" for p in (account.get("gcp_permissions_status") or []) if not str(p.get("status", "")).endswith("Operational")]
                credentials = failed_conditions(account.get("service_account_conditions"))
                status = readable(account.get("status"))
                return {
                    "Connector Type": "Cloud Account",
                    "Provider": provider,
                    "Connector Name": name or connector_id or empty,
                    "Connector Id": connector_id or empty,
                    "Scope": scope,
                    "Status": status,
                    "Status Detail": "; ".join(permissions + credentials) or empty,
                    **scan_columns(provider),
                    "Created At": format_date(account.get("CreatedAt") or account.get("created_at")),
                    "Last Update": format_date(account.get("UpdatedAt") or account.get("updated_at")),
                    "Item: Connector Operational": "Ok" if status == "Operational" else "Attention",
                    "Item: Permissions": "Attention" if permissions else "Ok",
                    "Item: Credentials": "Attention" if credentials else "Ok",
                }

            for account in gcp_accounts:
                records.append(account_record("GCP", account.get("parent_id") or account.get("project_id"), account.get("display_name"), (account.get("parent_type") or "project").capitalize(), account))
            for account in aws_accounts:
                records.append(account_record("AWS", account.get("account_id"), account.get("account_name"), "Organization" if account.get("is_master") else "Account", account))
            for account in azure_accounts:
                records.append(account_record("Azure", account.get("subscription_id"), account.get("subscription_name"), "Subscription", account))
            for group in azure_groups:
                records.append(account_record("Azure", group.get("azure_management_group_id"), group.get("azure_management_group_id"), "Management Group", group))
            for account in oci_accounts:
                records.append(account_record("OCI", account.get("tenancy_ocid") or account.get("id"), account.get("tenancy_name"), "Tenancy", account))

            # One record per image registry: an "error" state fails the connector; an expired credential - by its flag or by a credentials error state - fails the credentials check
            for registry in registries:
                state = readable(registry.get("state"))
                expired = bool((registry.get("credential") or {}).get("expired")) or "credential" in str(registry.get("state", "")).lower()
                records.append({
                    "Connector Type": "Image Registry",
                    "Provider": REGISTRY_TYPES.get(registry.get("type"), str(registry.get("type") or empty).capitalize()),
                    "Connector Name": registry.get("user_defined_alias") or registry.get("url") or empty,
                    "Connector Id": registry.get("id") or empty,
                    "Scope": "Registry",
                    "Status": state,
                    "Status Detail": empty,
                    "Last Scan": format_date(registry.get("last_refreshed_at")),
                    "Next Scan": format_date(registry.get("next_refresh_at")),
                    "Created At": format_date(registry.get("created_at")),
                    "Last Update": format_date(registry.get("last_refreshed_at") or registry.get("updated_at")),
                    "Item: Connector Operational": "Attention" if str(registry.get("state", "")).startswith("error") else "Ok",
                    "Item: Permissions": empty,
                    "Item: Credentials": "Attention" if expired else "Ok",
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
