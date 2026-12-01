#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import re
import sys
import json
import requests
import datetime
import pandas as pd
from falconpy import OAuth2, IdentityProtection, Hosts

# ----------------------------------------->

# Results
PROJECT = "HealthIDP-Endpoints"
PROJECT_CHILD_01 = "(Unwatched)_HealthIDP-Endpoints"

# Getting current date in format (MM-YYYY)
current_date = datetime.datetime.now()
formatted_date = current_date.strftime("%m-%Y")

# Getting current path for file saving
current_dir = os.path.dirname(os.path.realpath(__file__))
env_path = os.path.join(current_dir, f"../.env")

# Define saving directories
dir_to_save_csv = os.path.join(current_dir, f"../../Datas/{formatted_date}")
dir_to_save_csv_unwatched = os.path.join(current_dir, f"../../Datas/{formatted_date}/Unwatched")

# Auto create DIR
if not os.path.exists(dir_to_save_csv_unwatched):
    os.makedirs(dir_to_save_csv_unwatched)

# Check if comparison files exist, if so, they will be read
dir_entry = os.path.join(current_dir, f"../../Datas/{formatted_date}/Entry/vmware-assets_{formatted_date}.json")
if os.path.exists(dir_entry):
    with open(dir_entry, encoding="utf-8") as file: data_vmware = json.load(file)
else: print("Pending files!"); sys.exit(1)

# GraphQL query: every non-archived endpoint with its AD computer account, Falcon sensor and risk factors
ENDPOINTS_QUERY = """
query ($after: Cursor) {
  entities(types: [ENDPOINT], archived: false, first: 1000, after: $after) {
    nodes {
      entityId primaryDisplayName riskScore riskScoreSeverity watched riskFactors { type score }
      roles { type }
      accounts {
        __typename
        ... on ActiveDirectoryAccountDescriptor { domain ou enabled creationTime userAccountControlFlags passwordAttributes { lastChange aged } }
      }
      ... on EndpointEntity {
        agentId agentVersion ztaScore hostName lastIpAddress mostRecentActivity creationTime
        inactive stale unmanaged shared nonDomainJoined guestAccountEnabled hasADDomainAdminRole learned impactScore
        operatingSystemInfo { displayName family target }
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

# Delegation flags of the AD computer account -> readable delegation kind
DELEGATION_FLAGS = {
    "TRUSTED_FOR_DELEGATION": "Unconstrained",
    "TRUSTED_TO_AUTH_FOR_DELEGATION": "Constrained (Protocol Transition)",
}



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
            falcon = IdentityProtection(auth_object=auth)
            falcon_hosts = Hosts(auth_object=auth)



            #################################### Part 3: Obtaining Endpoints ->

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

            # AD computer account of an endpoint (None when the endpoint is not an AD object)
            def ad_account(endpoint):
                return next((a for a in (endpoint.get("accounts") or []) if a.get("__typename") == "ActiveDirectoryAccountDescriptor"), None)

            # Scope: no mobile devices; active endpoints, plus inactive ones whose AD computer account is still enabled (it can still authenticate)
            endpoints = [e for e in endpoints
                         if "MobileRole" not in {r["type"] for r in (e.get("roles") or [])}
                         and (not e.get("inactive") or (ad_account(e) or {}).get("enabled"))]

            # Every risk factor found on any endpoint becomes an "Item:" column (WATCHED is a watchlist flag, not a weakness -> "Watched" column)
            risk_factor_types = sorted({rf["type"] for e in endpoints for rf in (e.get("riskFactors") or []) if rf["type"] != "WATCHED"})



            #################################### Part 4: Obtaining Mac Addresses ->

            # Sensor agentId is the Falcon AID -> Hosts API carries the MAC used to match VMware, 1000 ids per call
            empty = "-"
            aids = sorted({e["agentId"] for e in endpoints if e.get("agentId")})

            macs_by_aid = {}
            for start in range(0, len(aids), 1000):
                response = falcon_hosts.get_device_details(ids=aids[start:start + 1000])
                # 404 is a partial result: some AIDs no longer exist in Hosts, the others are still returned
                if response["status_code"] not in (200, 404): print(f"Hosts API returned status code {response['status_code']}. Mac Address left empty for those endpoints.")
                for item in (response["body"].get("resources") or []):
                    macs_by_aid[item["device_id"]] = sorted({mac.replace("-", ":") for mac in (item.get("mac_address", ""), item.get("connection_mac_address", "")) if mac})



            #################################### Part 5: Extracting Fields ->

            hosts = []

            # Readable label: SMB_SIGNING_DISABLED -> SMB Signing Disabled, DnsServerRole -> DNS Server (acronyms kept)
            acronyms = {"MFA", "AD", "RPC", "KRBTGT", "LDAP", "LDAPS", "NTLM", "SMB", "SPN", "OS", "IP", "DC", "VPN", "RDP", "UPN", "SID", "SPNS", "DNS", "VDI"}
            def label(value):
                words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(value)).replace("_", " ").split()
                return " ".join(("SPNs" if w.upper() == "SPNS" else w.upper()) if w.upper() in acronyms else w.capitalize() for w in words)

            # Convert GraphQL ISO datetime to local date (UTC-3)
            def format_date(value):
                if not value: return empty
                date = datetime.datetime.fromisoformat(value.replace("Z", "+00:00")) - datetime.timedelta(hours=3)
                return date.strftime("%Y-%m-%d")

            # Endpoint type: the first type role found, else the OS target
            def endpoint_type(roles, os_info):
                role = next((ENDPOINT_TYPES[r] for r in ENDPOINT_TYPES if r in roles), None)
                return role or OS_TARGET_TYPES.get(os_info.get("target"), empty)

            # Delegation allowed to the AD computer account ("None" when it has an AD account without delegation)
            def delegation(ad):
                if not ad: return empty
                kinds = [DELEGATION_FLAGS[f] for f in DELEGATION_FLAGS if f in (ad.get("userAccountControlFlags") or [])]
                return ", ".join(kinds) or "None"

            # Risk factor columns: Attention when the factor is present
            def risk_items(endpoint):
                present = {rf["type"] for rf in (endpoint.get("riskFactors") or [])}
                return {f"Item: {label(rf)}": "Attention" if rf in present else "Ok" for rf in risk_factor_types}

            # Risk score follows the highest-scoring factor -> that factor explains the score (watchlist flag ignored)
            def top_risk_factor(endpoint):
                factors = [rf for rf in (endpoint.get("riskFactors") or []) if rf["type"] != "WATCHED"]
                return label(max(factors, key=lambda rf: rf.get("score") or 0)["type"]) if factors else empty

            for endpoint in endpoints:

                ad = ad_account(endpoint)
                os_info = endpoint.get("operatingSystemInfo") or {}
                roles = [r["type"] for r in (endpoint.get("roles") or [])]
                password = (ad or {}).get("passwordAttributes") or {}

                hosts.append({
                    "Department": empty,
                    "Server VM": empty,
                    "Last Activity": format_date(endpoint.get("mostRecentActivity")),
                    "Host Name": endpoint.get("hostName") or endpoint.get("primaryDisplayName", empty),
                    "Mac Address": macs_by_aid.get(endpoint.get("agentId"), [empty]),
                    "Domain": ((ad or {}).get("domain") or empty).lower(),
                    "OU": (ad or {}).get("ou") or empty,
                    "Endpoint Type": endpoint_type(roles, os_info),
                    "Roles": ", ".join(label(r).removesuffix(" Role") for r in roles if r not in ENDPOINT_TYPES) or empty,
                    "OS Version": os_info.get("displayName") or empty,
                    "Falcon Installed": bool(endpoint.get("agentId")),
                    "Agent Version": endpoint.get("agentVersion") or empty,
                    "ZTA Score": endpoint.get("ztaScore") if endpoint.get("ztaScore") is not None else empty,
                    "AD Enabled": ad.get("enabled", empty) if ad else empty,
                    "Account Created": format_date((ad or {}).get("creationTime")),
                    "Password Last Change": format_date(password.get("lastChange")),
                    "Delegation": delegation(ad),
                    "Inactive": endpoint.get("inactive", empty),
                    "Stale": endpoint.get("stale", empty),
                    "Watched": endpoint.get("watched", empty),
                    "Risk Score": endpoint.get("riskScore", empty),
                    "Risk Severity": (endpoint.get("riskScoreSeverity") or empty).capitalize(),
                    "Top Risk Factor": top_risk_factor(endpoint),
                    "Item: Falcon Installed": "Ok" if endpoint.get("agentId") else "Attention",
                    **risk_items(endpoint),
                })



            #################################### Part 6: Departments Population & Unwatched Separation ->

            # Build a lookup: mac_address -> vmware record
            vmware_by_mac = {}
            for v in data_vmware:
                for mac in v.get("Mac Address", []):
                    if mac != empty:
                        vmware_by_mac[mac.lower()] = v

            # Match each endpoint to a vmware record by MAC; matched endpoints get their department, unmatched are set aside
            matched_hosts = []
            unmatched_hosts = []

            for item_host in hosts:

                # Workstations are always watched with a fixed department and their own hostname as VM
                if item_host["Endpoint Type"] == "Workstation":
                    item_host["Department"] = "IT-SERVICEDESK"
                    item_host["Server VM"] = item_host["Host Name"]
                    matched_hosts.append(item_host)
                    continue

                macs = [m for m in item_host.get("Mac Address", []) if m != empty]
                vmware = next((vmware_by_mac[m.lower()] for m in macs if m.lower() in vmware_by_mac), None)

                if vmware:
                    item_host["Department"] = vmware.get("Setor", empty)
                    item_host["Server VM"] = vmware.get("Asset VM", empty)
                    matched_hosts.append(item_host)
                else:
                    unmatched_hosts.append(item_host)



            #################################### Part 7: Saving the information ->

            # Save a set of endpoint records to a CSV (adds the reference stamp columns last)
            def save_csv(records, dir, project):
                if not records: return
                dataframe = pd.DataFrame(records).fillna(empty)

                # Reference stamp columns — always last
                dataframe["Reference Month"] = current_date.strftime("%m")
                dataframe["Reference Year"] = current_date.strftime("%Y")
                dataframe["Reference Date"] = current_date.strftime("%Y-%m-%d")

                dataframe.to_csv(os.path.join(dir, f"{project}.csv"), index=False, encoding="utf-8-sig")

            # Saving data
            save_csv(matched_hosts, dir_to_save_csv, PROJECT)
            save_csv(unmatched_hosts, dir_to_save_csv_unwatched, PROJECT_CHILD_01)


        except Exception as err: print(err)

    else: print(".env file exists but is missing some variables!")
else: print(".env file does not exist!")
