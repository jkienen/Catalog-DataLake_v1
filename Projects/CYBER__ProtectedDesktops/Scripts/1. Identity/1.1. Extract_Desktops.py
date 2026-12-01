#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import requests
import datetime
import pandas as pd
from falconpy import IdentityProtection

# ----------------------------------------->

# Getting current date in format (MM-YYYY)
current_date = datetime.datetime.now()
formatted_date = current_date.strftime("%m-%Y")

# Getting current path for file saving
current_dir = os.path.dirname(os.path.realpath(__file__))
env_path = os.path.join(current_dir, f"../.env")

# Define saving directories
dir_to_save_csv = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/Identity/desktops-identity-{formatted_date}.csv")
dir_to_save_json = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/Identity/desktops-identity-{formatted_date}.json")

# Auto create DIR
if not os.path.exists(os.path.dirname(dir_to_save_csv)):
    os.makedirs(os.path.dirname(dir_to_save_csv))

# GraphQL query: every non-archived endpoint with its type roles, AD computer account, Falcon sensor, operating system
# and the users associated with it (each user's AD account)
ENDPOINTS_QUERY = """
query ($after: Cursor) {
  entities(types: [ENDPOINT], archived: false, first: 1000, after: $after) {
    nodes {
      entityId primaryDisplayName
      roles { type }
      accounts {
        __typename
        ... on ActiveDirectoryAccountDescriptor { domain ou enabled }
      }
      ... on EndpointEntity {
        agentId hostName lastIpAddress mostRecentActivity inactive
        operatingSystemInfo { displayName target }
      }
      associations {
        bindingType
        ... on EntityAssociation { entity { type ... on UserEntity { accounts { __typename ... on ActiveDirectoryAccountDescriptor { samAccountName } } } } }
      }
    }
    pageInfo { hasNextPage endCursor }
  }
}
""".strip()

# Endpoint type from its roles, in precedence order (the OS target is the fallback when no type role is present)
ENDPOINT_TYPES = {
    "DomainControllerRole": "Domain Controller",
    "ServerRole": "Server",
    "VdiEndpointRole": "VDI",
    "WorkstationRole": "Workstation",
}
OS_TARGET_TYPES = {"SERVER": "Server", "WORKSTATION": "Workstation"}

# Associations that tie a user to the desktop: the users who log in to it and its registered owner
USER_BINDINGS = {"LOGIN", "OWNERSHIP"}

# Only desktops are inventoried: workstations and VDIs (mobile devices are left out)
DESKTOP_TYPES = {"Workstation", "VDI"}

# A desktop with activity in the last 3 days is on ("Ligada")
STATE_SINCE = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=3)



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
            falcon = IdentityProtection(client_id=CLIENT_ID, client_secret=SECRET_ID)



            #################################### Part 3: Obtaining Identity Endpoints ->

            # Every endpoint entity, paginated by cursor
            endpoints, after = [], None
            while True:
                response = falcon.graphql(query=ENDPOINTS_QUERY, variables={"after": after})

                if response["status_code"] != 200:
                    print(f"API returned status code {response['status_code']}. Please validate your token (CLIENT_ID / SECRET_ID).")
                    raise SystemExit(1)

                if response["body"].get("errors"): print(f"GraphQL errors: {response['body']['errors']}"); break
                data = response["body"]["data"]["entities"]
                endpoints += data.get("nodes") or []
                if not data["pageInfo"]["hasNextPage"]: break
                after = data["pageInfo"]["endCursor"]

            # AD computer account of an endpoint (an empty dict when the endpoint is not an AD object)
            def ad_account(endpoint):
                return next((a for a in (endpoint.get("accounts") or []) if a.get("__typename") == "ActiveDirectoryAccountDescriptor"), {})

            # Endpoint type: the first type role found, else the OS target; mobile devices have no desktop type
            def endpoint_type(endpoint):
                roles = {r["type"] for r in (endpoint.get("roles") or [])}
                if "MobileRole" in roles: return None
                role = next((ENDPOINT_TYPES[r] for r in ENDPOINT_TYPES if r in roles), None)
                return role or OS_TARGET_TYPES.get((endpoint.get("operatingSystemInfo") or {}).get("target"))

            # Scope: desktops only; active, plus inactive ones whose AD computer account is still enabled (it can still authenticate)
            desktops = [e for e in endpoints if endpoint_type(e) in DESKTOP_TYPES and (not e.get("inactive") or ad_account(e).get("enabled"))]



            #################################### Part 4: Extracting Fields ->

            empty = "-"

            # Convert GraphQL ISO datetime (UTC) to local date (UTC-3)
            def format_date(value):
                if not value: return empty
                date = datetime.datetime.fromisoformat(value) - datetime.timedelta(hours=3)
                return date.strftime("%Y-%m-%d")

            # "Ligada" when the most recent activity is inside the state window, "Desligada" before it, "-" without a date
            def host_state(seen):
                if not seen: return empty
                return "Ligada" if datetime.datetime.fromisoformat(seen) >= STATE_SINCE else "Desligada"

            # AD accounts (lowercase, sorted, without repetition) of the users tied to the desktop
            def desktop_users(endpoint):
                users = set()
                for association in endpoint.get("associations") or []:
                    entity = association.get("entity") or {}
                    if association.get("bindingType") in USER_BINDINGS and entity.get("type") == "USER":
                        users |= {a["samAccountName"].lower() for a in (entity.get("accounts") or []) if a.get("samAccountName")}
                return sorted(users)

            records = []
            for endpoint in desktops:
                ad = ad_account(endpoint)
                records.append({
                    "Name": endpoint.get("hostName") or endpoint.get("primaryDisplayName") or empty,
                    "AID": endpoint.get("agentId") or empty,
                    "Users": desktop_users(endpoint),
                    "Domain": (ad.get("domain") or empty).lower(),
                    "OU": ad.get("ou") or empty,
                    "Type": endpoint_type(endpoint),
                    "System": (endpoint.get("operatingSystemInfo") or {}).get("displayName") or empty,
                    "IP": endpoint.get("lastIpAddress") or empty,
                    "Last Activity": format_date(endpoint.get("mostRecentActivity")),
                    "State": host_state(endpoint.get("mostRecentActivity")),
                })



            #################################### Part 5: Saving the information ->

            dataframe = pd.DataFrame(records).fillna(empty)
            dataframe.to_csv(dir_to_save_csv, index=False, encoding="utf-8-sig")
            dataframe.to_json(dir_to_save_json, orient="records")


        except Exception as err: print(err)

    else: print(".env file exists but is missing some variables!")
else: print(".env file does not exist!")
