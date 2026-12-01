# Protected Desktops

> A single desktop inventory that shows who uses each machine and whether it is actually protected by the EDR and by Netskope.

<p align="center">
  <img src="../../Catalog/Files/concept-protecteddesktops.gif" alt="Animated catalog overview for Protected Desktops: 3 Raw endpoints - the AD desktops known to Crowdstrike Identity Protection, the Crowdstrike host inventory and the Netskope clients - feed a single Silver inventory dataset, one desktop per row with its users and the state of Falcon and of each Netskope module, which feeds one Gold indicator file.">
</p>

<table width="100%">
<thead>
<tr><th>Before<div><img width="300" height="1" alt=""></div></th><th>Now<div><img width="300" height="1" alt=""></div></th><th>What it buys<div><img width="400" height="1" alt=""></div></th></tr>
</thead>
<tbody>
<tr><td>the desktop report was built separately, left AD machines out and did not show whether the Netskope modules were active</td><td>a monthly inventory with every AD desktop, the users of each one and the state of Falcon and Netskope (Web Filter and Private Access)</td><td>unprotected desktops - or those with the tool installed but turned off - show up name by name, with the user to follow up with</td></tr>
</tbody>
</table>

---

## Why This Project Exists

**Situation:** The desktop report covered most of the fleet, but left out machines that AD knows about, and an installed tool did not guarantee protection: Netskope can be on the machine with Web Filter and Private Access turned off.

**Task:** Build an inventory that starts from AD and shows, for each desktop, who uses it and whether the EDR and each Netskope module are actually active.

**Action:** The AD desktops (CrowdStrike Identity Protection) are the base. For each one, the inventory queries Falcon and Netskope and says whether each protection is installed and working, along with the machine's users.

**Result:** In a single run, the inventory shows, desktop by desktop, who uses it and which protections are really active - EDR, Web Filter and Private Access - including the desktops that appeared since the previous report and the clients installed with no module turned on.

---

<details>
<summary><strong>Scripts</strong> (click to expand)</summary>

<table width="100%">
<thead>
<tr><th>Script<div><img width="400" height="1" alt=""></div></th><th>What it does<div><img width="800" height="1" alt=""></div></th></tr>
</thead>
<tbody>
<tr><td><code>Scripts/1. Identity/1.1. Extract_Desktops.py</code></td><td>Pulls the desktops known to AD (CrowdStrike Identity Protection) and their users, the base of the inventory.</td></tr>
<tr><td><code>Scripts/2. Falcon/2.1. Extract_Hosts.py</code></td><td>Pulls the desktops protected by the EDR (CrowdStrike Falcon).</td></tr>
<tr><td><code>Scripts/3. Netskope/3.1. Extract_Clients.py</code></td><td>Pulls the desktops with the Netskope client and the state of Web Filter and Private Access.</td></tr>
<tr><td><code>Scripts/4. Inventory/4.1. Generate_Protected-Desktops.py</code></td><td>Generates the month's inventory: one desktop per row, with its users and the state of Falcon and Netskope.</td></tr>
</tbody>
</table>

</details>

<details>
<summary><strong>Setup and Usage</strong> (click to expand)</summary>

The application's secrets vault needs the identities `crowdstrike_sample` (Falcon CLIENT_ID and SECRET_ID, with access to Hosts and Identity Protection) and `netskope_sample` (TENANT_URL, the tenant URL, and TOKEN, the Netskope REST API v1 token).

**Windows**

```
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**Linux**

```
python3 -m venv .venv
source .venv/bin/activate
```

(Skip this step if `.venv` already exists.)

```
cd Scripts
pip install -r requirements.txt
```

Run the three extractions first, in any order: the inventory is only generated when all three for the month exist.

```
python './1. Identity/1.1. Extract_Desktops.py'
python './2. Falcon/2.1. Extract_Hosts.py'
python './3. Netskope/3.1. Extract_Clients.py'
python './4. Inventory/4.1. Generate_Protected-Desktops.py'
```

```
deactivate
```

</details>

---

## License

Released under the MIT License, like the rest of this repository. Full terms in [LICENCE.md](../../LICENCE.md).
