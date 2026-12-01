#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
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
dir_to_save_csv = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/VMware/hosts-vmware-{formatted_date}.csv")
dir_to_save_json = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/VMware/hosts-vmware-{formatted_date}.json")

# Auto create DIR
if not os.path.exists(os.path.dirname(dir_to_save_csv)):
    os.makedirs(os.path.dirname(dir_to_save_csv))



#################################### Part 1: Obtaining Authorization Token ->

# Data obtained from project file
from dotenv import load_dotenv
if os.path.exists(env_path):

    load_dotenv(env_path)

    # Get .env variables
    BASE_URL = os.getenv("BASE_URL")
    CLIENT_ID = os.getenv("CLIENT_ID")
    SECRET_ID = os.getenv("SECRET_ID")
    IDENTITY = "vmware_infra_sample"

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
            AUTH_URL = secret["AUTH_URL"]
            LIST_URL = secret["LIST_URL"]
            CLIENT_ID = secret["CLIENT_ID"]
            SECRET_ID = secret["SECRET_ID"]



            #################################### Part 3: Obtaining VMware Authorization Token ->

            headers = {
                "Accept": "application/json",
                "Content-Type": "application/json"
            }

            payload = {
                "username": CLIENT_ID,
                "password": SECRET_ID
            }

            response = requests.post(AUTH_URL, headers=headers, data=json.dumps(payload))

            if response.status_code != 200:
                print(f"API returned status code {response.status_code}. Please validate your token (CLIENT_ID / SECRET_ID).")
                raise SystemExit(1)

            access_token = response.json().get("access_token")



            #################################### Part 4: Obtaining VMware Hosts ->

            headers = {
                "Accept": "application/json",
                "Content-Type": "application/json",
                "authorization": f"Bearer {access_token}"
            }

            data = requests.get(LIST_URL, headers=headers).json()



            #################################### Part 5: Extracting Fields ->

            # Every host is kept whole, as the API returns it (the Raw VMware record, metadata keys in lowercase)
            hosts = [item["result"] for item in data]



            #################################### Part 6: Saving the information ->

            dataframe = pd.DataFrame(hosts)
            dataframe.to_csv(dir_to_save_csv, index=False, encoding="utf-8")
            dataframe.to_json(dir_to_save_json, orient="records")


        except Exception as err: print(err)

    else: print(".env file exists but is missing some variables!")
else: print(".env file does not exist!")
