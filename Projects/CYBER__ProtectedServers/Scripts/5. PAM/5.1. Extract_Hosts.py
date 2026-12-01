#################################### Part 0: Environment Evaluation ->

# Imports necessary modules
import os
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
dir_to_save_csv = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/PAM/hosts-pam-{formatted_date}.csv")
dir_to_save_json = os.path.join(current_dir, f"../../Datas/Entry/{formatted_date}/PAM/hosts-pam-{formatted_date}.json")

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
    IDENTITY = "pam_sample"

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



            #################################### Part 3: Obtaining PAM Authorization Token ->

            # The PAM API is served by the same gateway, authenticated with the credentials from the vault
            payload = {
                "grant_type": "client_credentials",
                "client_id": CLIENT_ID,
                "client_secret": SECRET_ID
            }

            response = requests.post(f"{BASE_URL}/api/oauth2/token", data=payload, headers=headers_auth)

            if response.status_code != 200:
                print(f"API returned status code {response.status_code}. Please validate your token (CLIENT_ID / SECRET_ID).")
                raise SystemExit(1)

            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {response.json()['access_token']}"
            }



            #################################### Part 4: Obtaining PAM Devices ->

            devices = requests.get(f"{BASE_URL}/api/pam/device", headers=headers).json()["devices"]



            #################################### Part 5: Extracting Fields ->

            records = []
            for device in devices:
                if device["type"] == "Server":
                    records.append({"Host VM": device["hostname"], "Tag": device["tags"]})



            #################################### Part 6: Saving the information ->

            dataframe = pd.DataFrame(records)
            dataframe.to_csv(dir_to_save_csv, index=False, encoding="utf-8")
            dataframe.to_json(dir_to_save_json, orient="records")


        except Exception as err: print(err)

    else: print(".env file exists but is missing some variables!")
else: print(".env file does not exist!")
