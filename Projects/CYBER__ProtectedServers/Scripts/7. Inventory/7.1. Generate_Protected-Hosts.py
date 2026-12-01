#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import sys
import json
import requests
import datetime
import pandas as pd

# ----------------------------------------->

# Getting current date in format (MM-YYYY)
current_date = datetime.datetime.now()
formatted_date = current_date.strftime("%m-%Y")

# Getting current path for file saving
current_dir = os.path.dirname(os.path.realpath(__file__))
env_path = os.path.join(current_dir, f"../.env")

# Define saving directories
dir_to_save_csv = os.path.join(current_dir, f"../../Datas/{formatted_date}/Protected-Hosts-{formatted_date}.csv")
dir_to_save_json = os.path.join(current_dir, f"../../Datas/{formatted_date}/Protected-Hosts-{formatted_date}.json")

# Auto create DIR
if not os.path.exists(os.path.dirname(dir_to_save_csv)):
    os.makedirs(os.path.dirname(dir_to_save_csv))

# Check if comparison files exist, if so, they will be read
dir_entry = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}")
entry_files = {source: os.path.join(dir_entry, f"{source}/hosts-{source.lower()}-{formatted_date}.json") for source in ["VMware", "SIEM", "Falcon", "Tenable", "PAM", "Identity"]}
if all(os.path.exists(path) for path in entry_files.values()):
    with open(entry_files["VMware"], encoding="utf-8") as file: data_vmware = json.load(file)
    with open(entry_files["SIEM"], encoding="utf-8") as file: data_siem = json.load(file)
    with open(entry_files["Falcon"], encoding="utf-8") as file: data_falcon = json.load(file)
    with open(entry_files["Tenable"], encoding="utf-8") as file: data_tenable = json.load(file)
    with open(entry_files["PAM"], encoding="utf-8") as file: data_pam = json.load(file)
    with open(entry_files["Identity"], encoding="utf-8") as file: data_identity = json.load(file)
else: print("Pending files!"); sys.exit(1)

# Status column of each platform
PLATFORMS = {"appliance": "Appliance?", "falcon": "Falcon", "tenable": "Tenable", "siem": "SIEM", "pam": "PAM", "vmtools": "VMware Tools"}

# Host type of each VMware type: only virtual or physical (any other type becomes "-")
HOST_TYPES = {"vm": "Virtual", "physical_host": "Física"}

# Tenant fragments that place a host without a known department in DATACENTER
DATACENTER_TENANTS = ["SHARED", "PLATFORM", "LAB"]

# Statuses that mean a security platform does see the host (an appliance keeps them)
SEEN_STATUSES = ["PENDENTE (GROUPS)", "PENDENTE (EOL)", "PENDENTE (POLICY)", "PARCIAL (SCAN)", "PARCIAL (RFM)", "PARCIAL (POLICY)", "PARCIAL (OUTDATED)", "OK"]



#################################### Part 1: Obtaining Authorization Token ->

# Data obtained from project file
from dotenv import load_dotenv
if os.path.exists(env_path):

    load_dotenv(env_path)

    # Get .env variables
    BASE_URL = os.getenv("BASE_URL")
    CLIENT_ID = os.getenv("CLIENT_ID")
    SECRET_ID = os.getenv("SECRET_ID")
    IDENTITY = "departments_list_sample"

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
            DEPTS = json.loads(secret["DEPTS"].strip("'"))



            #################################### Part 3: Extracting VMware Hosts ->

            empty = "-"
            hprotected = []

            # Lowercase MAC / IP list without duplicates ("-" when the list is empty or unreadable)
            def dupremove(lister):
                if lister == [None] or lister == ["null"]:
                    return empty
                try:
                    return [item.lower() for item in set(lister)]
                except:
                    return empty

            for resul in data_vmware:

                tenant = resul["tenant"] or empty
                meta = resul["metadata"]
                setor = meta.get("department") or False

                # Appliance flag: unset, not an appliance, an appliance, or a vendor-managed appliance
                appliance = meta.get("appliance")
                if appliance == None: appliance = empty
                if appliance == False or appliance == "false": appliance = "NOT APPLIANCE"
                if appliance == True: appliance = "APPLIANCE"
                applianceVendor = meta.get("appliance_vendor")
                if applianceVendor and applianceVendor == True: appliance = "APPLIANCE VENDOR"

                typer = HOST_TYPES.get(resul["type"], empty)

                owner = resul["owner"] or empty
                if owner == "system": owner = empty

                # Organize departments
                if setor in DEPTS: depart = setor
                elif tenant == empty: depart = "DATACENTER"
                elif setor not in DEPTS and any(item in tenant for item in DATACENTER_TENANTS): depart = "DATACENTER"
                elif setor not in DEPTS and "CYBER" in tenant: depart = "CYBER"
                else: depart = "IT"

                # VMware Tools installed, or not applicable to a physical host
                vmtools = "OK" if resul["vmware_tools"] else "PENDENTE"
                if typer == "Física": vmtools = "APPLIANCE"

                # Templates are ignored
                if (resul["is_template"] or False) == False:
                    hprotected.append({
                        "Host ID": resul["id"] or empty,
                        "Host Tenant": tenant,
                        "Host VM": resul["vmName"] or empty,
                        "Host Name": resul["hostname"] or empty,
                        "Host System": resul["os"] or empty,
                        "MAC Address": dupremove(resul["macAddress"]),
                        "IP Address": dupremove(resul["ipAddress"]),
                        PLATFORMS["appliance"]: appliance,
                        "Department": depart,
                        PLATFORMS["falcon"]: "PENDENTE",
                        PLATFORMS["tenable"]: "PENDENTE",
                        PLATFORMS["siem"]: "PENDENTE",
                        PLATFORMS["pam"]: "PENDENTE",
                        PLATFORMS["vmtools"]: vmtools,
                        "Host State": "Ligada" if resul["powerState"] else "Desligada",
                        "Host Type": typer,
                        "Host Owner": owner,
                        "Source": "VMWARE",
                    })



            #################################### Part 4: Sharing MAC Addresses Between Falcon and Tenable ->

            # A host seen by both platforms gets the MAC addresses of both
            def update_lists(lst, values, key="Macs"):
                for item in lst:
                    for val in values:
                        if any(mac in item[key] for mac in val[key]):
                            item[key] = list(set(item[key] + val[key]))

            update_lists(data_falcon, data_tenable)
            update_lists(data_tenable, data_falcon)

            # Remove duplicate items
            for data in [data_falcon, data_tenable, data_siem]:
                for item in data: item["Macs"] = list(set(item["Macs"]))



            #################################### Part 5: Unwatched Hosts of the Security Platforms ->

            # Short lowercase host name: "SRV01.domain.local" -> "srv01"
            def short_name(name):
                return (name or "").split(".")[0].strip().lower()

            # MAC addresses and short names of every VMware host
            vmware_macs = {mac for item in hprotected if item["MAC Address"] != empty for mac in item["MAC Address"]}
            vmware_names = {short_name(item[key]) for item in hprotected for key in ["Host Name", "Host VM"] if item[key] != empty}

            # A host a platform sees, whose MAC addresses are not in VMware, becomes a row of its own; hosts sharing a MAC are one row.
            # Identity servers without a Falcon sensor have no MAC address: they are compared, and merged, by host name instead.
            # Name, system, IP, state and host type come from the platforms, in source order: the first platform with a value fills the column;
            # the host is "Ligada" when any platform sees it active
            unwatched = []
            without_mac = 0
            for source, data in [("FALCON", data_falcon), ("TENABLE", data_tenable), ("SIEM", data_siem), ("IDENTITY", data_identity)]:
                for record in data:
                    macs = {mac.lower() for mac in record["Macs"] if mac and mac != empty}
                    name = short_name(record["Name"]) if record["Name"] != empty else ""
                    ips = {ip.lower() for ip in [record.get("IP")] if ip and ip != empty}

                    if macs:
                        if macs & vmware_macs: continue
                        row = next((row for row in unwatched if macs & set(row["MAC Address"])), None)
                    elif source == "IDENTITY" and name:
                        if name in vmware_names: continue
                        row = next((row for row in unwatched if short_name(row["Host Name"]) == name), None)

                    # A host without a MAC address (or, from Identity, without a name) cannot be compared with VMware, so it is only counted
                    else: without_mac += 1; continue

                    if row is None:
                        row = {
                            "Host ID": empty,
                            "Host Tenant": empty,
                            "Host VM": empty,
                            "Host Name": empty,
                            "Host System": empty,
                            "MAC Address": [],
                            "IP Address": [],
                            # A host with a security platform agent installed is never an appliance
                            PLATFORMS["appliance"]: "NOT APPLIANCE",
                            "Department": empty,
                            PLATFORMS["falcon"]: "PENDENTE",
                            PLATFORMS["tenable"]: "PENDENTE",
                            PLATFORMS["siem"]: "PENDENTE",
                            PLATFORMS["pam"]: empty,
                            PLATFORMS["vmtools"]: empty,
                            "Host State": empty,
                            "Host Type": empty,
                            "Host Owner": empty,
                            "Source": source,
                        }
                        unwatched.append(row)
                    elif source not in row["Source"].split(", "): row["Source"] += f", {source}"

                    row["MAC Address"] = sorted(set(row["MAC Address"]) | macs)
                    row["IP Address"] = sorted(set(row["IP Address"]) | ips)
                    if row["Host Name"] == empty: row["Host Name"] = record["Name"] or empty
                    if row["Host System"] == empty: row["Host System"] = record.get("System") or empty
                    if row["Host Type"] == empty: row["Host Type"] = record.get("Machine") or empty
                    if row["Host State"] != "Ligada" and record.get("State", empty) != empty: row["Host State"] = record["State"]

            # A row without MAC (merged by name only) or without IP address keeps "-"
            for row in unwatched:
                for key in ["MAC Address", "IP Address"]:
                    if not row[key]: row[key] = empty

            hprotected.extend(unwatched)
            # print(f"Unwatched hosts: {len(unwatched)} | " + " | ".join(f"{source} {sum(source in row['Source'] for row in unwatched)}" for source in ["FALCON", "TENABLE", "SIEM", "IDENTITY"]) + f" | not compared (no MAC address / name): {without_mac}")



            #################################### Part 6: Platforms Status by MAC Address ->

            # Each platform sets OK, or the first pending / partial reason found; the last matching record of a platform wins
            for item in hprotected:
                if item["MAC Address"] != empty:
                    compar = [mac.lower() for mac in item["MAC Address"]]

                    for fal in data_falcon:
                        for mac in fal["Macs"]:
                            if any(m.lower() in mac for m in compar):
                                status = "OK"
                                if fal["EndLife"]: status = "PENDENTE (EOL)"
                                elif fal["Prevention"]: status = "PENDENTE (POLICY)"
                                elif fal["RFM"]: status = "PARCIAL (RFM)"
                                elif fal["Policies"]: status = "PARCIAL (POLICY)"
                                elif fal["Sensor"]: status = "PARCIAL (OUTDATED)"
                                item[PLATFORMS["falcon"]] = status
                                break

                    for ten in data_tenable:
                        for mac in ten["Macs"]:
                            if any(m.lower() in mac for m in compar):
                                status = "OK"
                                if ten["Groups"]: status = "PENDENTE (GROUPS)"
                                elif ten["Scanned"]: status = "PARCIAL (SCAN)"
                                elif ten["Sensor"]: status = "PARCIAL (OUTDATED)"
                                item[PLATFORMS["tenable"]] = status
                                break

                    for waz in data_siem:
                        for mac in waz["Macs"]:
                            if any(m.lower() in mac for m in compar):
                                status = "OK"
                                if waz["Sensor"]: status = "PARCIAL (OUTDATED)"
                                item[PLATFORMS["siem"]] = status
                                break

            # --------------------------------- Part 6.1: PAM Status by VM Name ->

            # PAM matches by VM name, with the host department among the device tags (VMware hosts only: an unwatched host has no VM name)
            for item in hprotected:
                if item["Source"] != "VMWARE": continue
                compar_1 = (item["Host VM"] or "").upper()
                compar_2 = (item["Department"] or "").upper()

                for k in data_pam:
                    name = (k["Host VM"] or "").upper()
                    tag = (k["Tag"] or "").upper()

                    if name == compar_1 and compar_2 in tag:
                        item[PLATFORMS["pam"]] = "OK"

            # --------------------------------- ->



            #################################### Part 7: Appliance Validation ->

            # A vendor-managed appliance takes APPLIANCE on every platform; any other appliance keeps the statuses a security platform set
            for item in hprotected:
                compar = item[PLATFORMS["appliance"]]

                if compar == "APPLIANCE VENDOR":
                    for key in ["falcon", "tenable", "siem", "pam", "vmtools"]:
                        item[PLATFORMS[key]] = "APPLIANCE"
                elif compar == "APPLIANCE":
                    skip_security = any(item[PLATFORMS[key]] in SEEN_STATUSES for key in ["falcon", "tenable", "siem"])
                    keys_to_apply = ["pam", "vmtools"] if skip_security else ["falcon", "tenable", "siem", "pam", "vmtools"]
                    for key in keys_to_apply:
                        if item[PLATFORMS[key]] not in SEEN_STATUSES: item[PLATFORMS[key]] = "APPLIANCE"



            #################################### Part 8: Saving the information ->

            dataframe = pd.DataFrame(hprotected)
            dataframe.to_csv(dir_to_save_csv, index=False, encoding="utf-8")
            dataframe.to_json(dir_to_save_json, orient="records")


        except Exception as err: print(err)

    else: print(".env file exists but is missing some variables!")
else: print(".env file does not exist!")
