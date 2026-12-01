#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
import sys
import json
import datetime
import pandas as pd

# ----------------------------------------->

# Getting current date in format (MM-YYYY)
current_date = datetime.datetime.now()
formatted_date = current_date.strftime("%m-%Y")

# Getting current path for file saving
current_dir = os.path.dirname(os.path.realpath(__file__))

# Define saving directory
dir_to_save_csv = os.path.join(current_dir, f"../../Datas/{formatted_date}/Protected-Desktops-{formatted_date}.csv")

# Auto create DIR
if not os.path.exists(os.path.dirname(dir_to_save_csv)):
    os.makedirs(os.path.dirname(dir_to_save_csv))

# Check if the extraction files of the month exist, if so, they will be read
dir_entry = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}")
entry_files = {source: os.path.join(dir_entry, f"{source}/desktops-{source.lower()}-{formatted_date}.json") for source in ["Identity", "Falcon", "Netskope"]}
if all(os.path.exists(path) for path in entry_files.values()):
    with open(entry_files["Identity"], encoding="utf-8") as file: data_identity = json.load(file)
    with open(entry_files["Falcon"], encoding="utf-8") as file: data_falcon = json.load(file)
    with open(entry_files["Netskope"], encoding="utf-8") as file: data_netskope = json.load(file)
else: print("Pending files!"); sys.exit(1)



#################################### Part 1: Matching Lookups ->

empty = "-"

# Short lowercase host name: "WKS-ABC123.domain.local" -> "wks-abc123"
def short_name(name):
    return (name or "").split(".")[0].strip().lower()

# Falcon hosts by sensor id, and by short name keeping the host seen last (a reinstalled machine has more than one sensor)
falcon_by_aid = {item["AID"]: item for item in data_falcon if item["AID"] != empty}
falcon_by_name = {}
for item in sorted(data_falcon, key=lambda item: item["Last Seen"]):
    if short_name(item["Name"]): falcon_by_name[short_name(item["Name"])] = item

# Netskope clients by short name, keeping the best state (installed, then modules enabled, then the latest event)
netskope_by_name = {}
for item in sorted(data_netskope, key=lambda item: (item["Installed"], item["Web Filter"] + item["Private Access"], item["Last Event Date"])):
    if short_name(item["Name"]): netskope_by_name[short_name(item["Name"])] = item



#################################### Part 2: Identity Desktops ->

# One row per desktop known by Identity Protection - the only source of rows: Falcon matched by sensor id (else by name), Netskope by name
hprotected = []
for desktop in data_identity:
    name = short_name(desktop["Name"])
    falcon = falcon_by_aid.get(desktop["AID"]) or falcon_by_name.get(name)
    netskope = netskope_by_name.get(name)

    # Users tied to the desktop in Identity Protection plus the last user logged in on the Falcon sensor, comma-separated
    users = set(desktop["Users"]) | ({falcon["Last Login User"]} if falcon and falcon["Last Login User"] != empty else set())

    hprotected.append({
        "Host Name": desktop["Name"],
        "Users": ", ".join(sorted(users)) or empty,
        "Domain": desktop["Domain"],
        "OU": desktop["OU"],
        "Desktop Type": desktop["Type"],
        "Host System": desktop["System"],
        "IP Address": desktop["IP"],
        "Last Activity": desktop["Last Activity"],
        "Host State": desktop["State"],
        # Installed only when Falcon lists the host (a sensor id kept by Identity Protection may belong to a removed sensor)
        "Falcon Installed": bool(falcon),
        "Falcon Online": bool(falcon and falcon["Online"]),
        "Falcon Version": falcon["Sensor Version"] if falcon else empty,
        "Netskope Installed": bool(netskope and netskope["Installed"]),
        "Netskope Web Filter": bool(netskope and netskope["Web Filter"]),
        "Netskope Private Access": bool(netskope and netskope["Private Access"]),
        "Netskope Version": netskope["Client Version"] if netskope else empty,
    })



#################################### Part 3: Saving the information ->

dataframe = pd.DataFrame(hprotected).fillna(empty)

# Reference stamp columns — always last
dataframe["Reference Month"] = current_date.strftime("%m")
dataframe["Reference Year"] = current_date.strftime("%Y")
dataframe["Reference Date"] = current_date.strftime("%Y-%m-%d")

dataframe.to_csv(dir_to_save_csv, index=False, encoding="utf-8-sig")
