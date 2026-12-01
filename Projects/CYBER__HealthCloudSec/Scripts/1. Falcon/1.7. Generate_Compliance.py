#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import re
import requests
import datetime
import pandas as pd
from falconpy import OAuth2, CloudPolicies, CloudSecurityCompliance, CloudSecurityDetections, KubernetesProtection

# ----------------------------------------->

# Results
PROJECT = "HealthCloudSec-Compliance"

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

# Management view, always reported (detailed requirement by requirement, like every reported framework)
MANAGEMENT_FRAMEWORK = {"Platform": "NIST", "Name": "NIST CSF v2.0"}

# CIS benchmark of each platform, by the name pattern of its versions - the newest version found is reported when the platform is present
PLATFORM_BENCHMARKS = {
    "GCP": r"^CIS [\d.]+ (GCP|Google)( Foundations?)?$",
    "AWS": r"^CIS [\d.]+ AWS Foundations$",
    "Azure": r"^CIS [\d.]+ Azure Foundations$",
    "OCI": r"^CIS [\d.]+ (OCI|Oracle Cloud Infrastructure) Foundations$",
    "GKE": r"^CIS [\d.]+ GKE$",
    "EKS": r"^CIS [\d.]+ (AWS )?EKS$",
    "AKS": r"^CIS [\d.]+ AKS$",
    "OpenShift": r"^CIS [\d.]+ OpenShift$",
    "Kubernetes": r"^CIS [\d.]+ Kubernetes$",
}

# IOM FQL filter used to find the cloud providers present: the same evaluated rules the misconfigurations report reads (informational ones left out)
RULES_FILTER = "severity:!'informational'"

# Managed Kubernetes services, by a fragment of the cluster cloud service name
MANAGED_KUBERNETES = {"GKE": "GKE", "EKS": "EKS", "AKS": "AKS", "OpenShift": "OPENSHIFT"}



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
            falcon_policies = CloudPolicies(auth_object=auth)
            falcon_compliance = CloudSecurityCompliance(auth_object=auth)
            falcon_detections = CloudSecurityDetections(auth_object=auth)
            falcon_kubernetes = KubernetesProtection(auth_object=auth)



            #################################### Part 3: Obtaining Compliance Frameworks ->

            response = falcon_policies.query_compliance_frameworks(limit=500)

            if response["status_code"] != 200:
                print(f"API returned status code {response['status_code']}. Please validate your token (CLIENT_ID / SECRET_ID).")
                raise SystemExit(1)

            framework_ids = response["body"]["resources"] or []

            # Posture summary of every framework, 20 ids per call
            frameworks = []
            for start in range(0, len(framework_ids), 20):
                response = falcon_compliance.framework_posture_summaries(ids=framework_ids[start:start + 20])
                if response["status_code"] != 200: print(f"Framework posture returned status code {response['status_code']}. Those frameworks are left out."); continue
                frameworks += response["body"]["resources"] or []



            #################################### Part 4: Obtaining Platforms Present ->

            # Cloud providers with evaluated rules (paginated by offset until the total)
            providers, offset, seen = set(), 0, 0
            while True:
                response = falcon_detections.get_combined_iom_by_rule(filter=RULES_FILTER, limit=500, offset=offset)
                if response["status_code"] != 200: print(f"Evaluated rules returned status code {response['status_code']}. Cloud platforms are not detected."); break
                page = response["body"]["resources"] or []
                providers |= {str(item.get("cloud_provider", "")).lower() for item in page}
                seen += len(page); offset = seen
                if not page or seen >= response["body"]["meta"]["pagination"]["total"]: break

            # Cloud service of every Kubernetes cluster
            response = falcon_kubernetes.read_clusters_combined_v2(limit=500)
            clusters = response["body"]["resources"] or [] if response["status_code"] == 200 else []
            if response["status_code"] != 200: print(f"Clusters returned status code {response['status_code']}. Kubernetes platforms are not detected.")

            platforms = {name for name in ("GCP", "AWS", "Azure", "OCI") if name.lower() in providers}
            services = " ".join(str((c.get("cloud_provider_info") or {}).get("cloud_service", "")) for c in clusters).upper()
            platforms |= {name for name, fragment in MANAGED_KUBERNETES.items() if fragment in services}
            if clusters or "kubernetes" in providers: platforms.add("Kubernetes")



            #################################### Part 5: Extracting Fields ->

            empty = "-"
            records = []

            # Version numbers of a benchmark name, compared as numbers ("CIS 2.0.1 Kubernetes" -> (2, 0, 1))
            def version_key(name):
                match = re.search(r"CIS ([\d.]+)", name)
                return tuple(int(part) for part in match.group(1).split(".") if part) if match else ()

            # The newest framework whose name matches a platform pattern (None when the platform has none)
            def newest(pattern):
                matches = [f for f in frameworks if re.match(pattern, f.get("name") or "")]
                return max(matches, key=lambda f: version_key(f["name"])) if matches else None

            # One record per requirement of a reported framework, with the scores of the framework and of its section (a function, in the NIST CSF)
            def requirement_records(framework, platform):
                framework_score = (framework.get("posture") or {}).get("score")
                records = []
                for section in framework.get("sections") or []:
                    section_score = (section.get("posture") or {}).get("score")
                    for requirement in section.get("requirements") or []:
                        score = (requirement.get("posture") or {}).get("score")
                        records.append({
                            "Framework": framework.get("name") or empty,
                            "Platform": platform,
                            "Authority": framework.get("authority") or empty,
                            "Framework Score": empty if framework_score is None else framework_score,
                            "Section": section.get("name") or empty,
                            "Section Score": empty if section_score is None else section_score,
                            # The official code of the requirement (for example DE.AE-02)
                            "Requirement Code": requirement.get("version") or empty,
                            "Requirement": requirement.get("name") or empty,
                            # A requirement no rule evaluates in the environment has no score
                            "Posture Score": empty if score is None else score,
                            "Assessed": score is not None,
                        })
                return records

            management = next((f for f in frameworks if f.get("name") == MANAGEMENT_FRAMEWORK["Name"]), None)
            if management: records += requirement_records(management, MANAGEMENT_FRAMEWORK["Platform"])

            for platform, pattern in PLATFORM_BENCHMARKS.items():
                if platform not in platforms: continue
                framework = newest(pattern)
                if framework: records += requirement_records(framework, platform)
                else: print(f"No CIS benchmark found for platform {platform}.")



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
