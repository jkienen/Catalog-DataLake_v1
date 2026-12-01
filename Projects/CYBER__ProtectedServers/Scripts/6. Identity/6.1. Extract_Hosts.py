#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import requests
import datetime
import pandas as pd
from falconpy import OAuth2, IdentityProtection, Hosts

# ----------------------------------------->

# Getting current date in format (MM-YYYY)
current_date = datetime.datetime.now()
formatted_date = current_date.strftime("%m-%Y")

# Getting current path for file saving
current_dir = os.path.dirname(os.path.realpath(__file__))
env_path = os.path.join(current_dir, f"../.env")

# Define saving directories
dir_to_save_csv = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/Identity/hosts-identity-{formatted_date}.csv")
dir_to_save_json = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/Identity/hosts-identity-{formatted_date}.json")

# Auto create DIR
if not os.path.exists(os.path.dirname(dir_to_save_csv)):
    os.makedirs(os.path.dirname(dir_to_save_csv))

# GraphQL query: every non-archived endpoint with its type roles, AD computer account, Falcon sensor and operating system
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

# Only servers are inventoried
SERVER_TYPES = {"Domain Controller", "Server"}

# Hardware vendor / product fragments of a virtual machine (any other hardware reported is a physical host)
VIRTUAL_HARDWARE = ["vmware", "qemu", "openstack", "rdo", "kvm", "virtual", "xen", "innotek", "parallels"]

# A host seen in the last 3 days is on ("Ligada")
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

            # Define falcon requests (one token shared by both services)
            auth = OAuth2(client_id=CLIENT_ID, client_secret=SECRET_ID)
            falcon = IdentityProtection(auth_object=auth)
            falcon_hosts = Hosts(auth_object=auth)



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

            # Endpoint type: the first type role found, else the OS target
            def endpoint_type(endpoint):
                roles = {r["type"] for r in (endpoint.get("roles") or [])}
                role = next((ENDPOINT_TYPES[r] for r in ENDPOINT_TYPES if r in roles), None)
                return role or OS_TARGET_TYPES.get((endpoint.get("operatingSystemInfo") or {}).get("target"))

            # Scope: servers only; active, plus inactive ones whose AD computer account is still enabled (it can still authenticate)
            servers = [e for e in endpoints if endpoint_type(e) in SERVER_TYPES and (not e.get("inactive") or ad_account(e).get("enabled"))]



            #################################### Part 4: Obtaining Mac Addresses ->

            # Sensor agentId is the Falcon AID -> Hosts API carries the MAC addresses, 1000 ids per call
            aids = sorted({e["agentId"] for e in servers if e.get("agentId")})

            empty = "-"

            # Virtual or physical host, from the hardware the sensor reports ("-" when it reports none)
            def machine_type(item):
                hardware = f"{item.get('system_manufacturer') or ''} {item.get('system_product_name') or ''}".strip().lower()
                if not hardware: return empty
                return "Virtual" if any(fragment in hardware for fragment in VIRTUAL_HARDWARE) else "Física"

            # "Ligada" when the most recent activity is inside the state window, "Desligada" before it, "-" without a date
            def host_state(seen):
                if not seen: return empty
                return "Ligada" if datetime.datetime.fromisoformat(seen) >= STATE_SINCE else "Desligada"

            macs_by_aid, machine_by_aid = {}, {}
            for start in range(0, len(aids), 1000):
                response = falcon_hosts.get_device_details(ids=aids[start:start + 1000])
                # 404 is a partial result: some AIDs no longer exist in Hosts, the others are still returned
                if response["status_code"] not in (200, 404): print(f"Hosts API returned status code {response['status_code']}. Macs left empty for those servers.")
                for item in (response["body"].get("resources") or []):
                    macs_by_aid[item["device_id"]] = sorted({mac.replace("-", ":") for mac in (item.get("mac_address", ""), item.get("connection_mac_address", "")) if mac})
                    machine_by_aid[item["device_id"]] = machine_type(item)



            #################################### Part 5: Extracting Fields ->

            records = []

            for endpoint in servers:
                records.append({
                    "Name": endpoint.get("hostName") or endpoint.get("primaryDisplayName") or empty,
                    "Macs": macs_by_aid.get(endpoint.get("agentId"), []),
                    "Type": endpoint_type(endpoint),
                    "System": (endpoint.get("operatingSystemInfo") or {}).get("displayName") or empty,
                    "Falcon": bool(endpoint.get("agentId")),
                    "IP": endpoint.get("lastIpAddress") or empty,
                    "Machine": machine_by_aid.get(endpoint.get("agentId"), empty),
                    "State": host_state(endpoint.get("mostRecentActivity")),
                })

            # print(f"Identity servers: {len(records)} | with MAC address: {sum(bool(r['Macs']) for r in records)}")



            #################################### Part 6: Saving the information ->

            dataframe = pd.DataFrame(records)
            dataframe.to_csv(dir_to_save_csv, index=False, encoding="utf-8")
            dataframe.to_json(dir_to_save_json, orient="records")


        except Exception as err: print(err)

    else: print(".env file exists but is missing some variables!")
else: print(".env file does not exist!")
