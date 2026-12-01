# Protected Servers

> A single server inventory that shows, for each one, whether it is protected by each security tool - and reveals the servers the tools see but the official inventory does not have.

<p align="center">
  <img src="../../Catalog/Files/concept-protectedservers.gif" alt="Animated catalog overview for Protected Servers: 9 Raw endpoints from VMware, Crowdstrike, Tenable, SIEM and PAM - the VMware machine inventory, the Crowdstrike hosts and the AD endpoints known to Identity Protection, the Tenable agents and assets, the SIEM agents, their network interfaces and the agents without connection, and the PAM devices - feed a single Silver inventory dataset, one server per row with the state of each security tool and the origin of those outside VMware. The inventory feeds one Gold indicator file and branches into an Audit of SIEM agents without connection, which has its own Gold indicators and feeds an automation that removes those agents from the SIEM.">
</p>

<table width="100%">
<thead>
<tr><th>Before<div><img width="300" height="1" alt=""></div></th><th>Now<div><img width="300" height="1" alt=""></div></th><th>What it buys<div><img width="400" height="1" alt=""></div></th></tr>
</thead>
<tbody>
<tr><td>knowing whether a server was protected meant checking tool by tool, and the servers outside VMware were scattered across each project's "Unwatched" files</td><td>a monthly inventory with every server and the state of the EDR, vulnerability management, the SIEM and the password vault on each one</td><td>protection gaps show up server by server, with the reason, and no server stays invisible for being outside the official inventory</td></tr>
</tbody>
</table>

---

## Why This Project Exists

**Situation:** Server protection is split across several tools - Falcon, Tenable, SIEM and PAM - and each one has its own view of the fleet. There was no single place to answer "is this server protected?", and the servers the tools could see but VMware did not have stayed out of any inventory.

**Task:** Bring together in a single inventory every server and the state of each security tool on it, including those outside VMware.

**Action:** The VMware inventory is the base, and each security tool is cross-referenced against it to say whether the server is covered and, when it is not, why. The servers that only the tools can see are included too, identified by the tool that revealed them.

**Result:** In a single run, the inventory shows, server by server, which security tool is missing - EDR, vulnerability scanner or SIEM - and reveals the servers the tools see but the official VMware inventory does not have.

---

<details>
<summary><strong>Scripts</strong> (click to expand)</summary>

<table width="100%">
<thead>
<tr><th>Script<div><img width="400" height="1" alt=""></div></th><th>What it does<div><img width="800" height="1" alt=""></div></th></tr>
</thead>
<tbody>
<tr><td><code>Scripts/1. VMware/1.1. Extract_Hosts.py</code></td><td>Pulls the machine inventory from VMware, the base of the inventory.</td></tr>
<tr><td><code>Scripts/2. Falcon/2.1. Extract_Hosts.py</code></td><td>Pulls the servers protected by the EDR (CrowdStrike Falcon).</td></tr>
<tr><td><code>Scripts/3. Tenable/3.1. Extract_Hosts.py</code></td><td>Pulls the servers covered by vulnerability management (Tenable).</td></tr>
<tr><td><code>Scripts/4. SIEM/4.1. Extract_Hosts.py</code></td><td>Pulls the servers monitored by the SIEM and the agents without connection for more than 7 days, keeping a history of each one before it is removed from the SIEM.</td></tr>
<tr><td><code>Scripts/5. PAM/5.1. Extract_Hosts.py</code></td><td>Pulls the servers registered in the password vault (PAM).</td></tr>
<tr><td><code>Scripts/6. Identity/6.1. Extract_Hosts.py</code></td><td>Pulls the servers known to AD (CrowdStrike Identity Protection), to reveal those that no other source has.</td></tr>
<tr><td><code>Scripts/7. Inventory/7.1. Generate_Protected-Hosts.py</code></td><td>Generates the month's inventory: one server per row, with the state of each tool and the origin of those outside VMware.</td></tr>
</tbody>
</table>

</details>

<details>
<summary><strong>Setup and Usage</strong> (click to expand)</summary>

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

Run the six extractions first, in any order: the inventory is only generated when all six for the month exist.

```
python './1. VMware/1.1. Extract_Hosts.py'
python './2. Falcon/2.1. Extract_Hosts.py'
python './3. Tenable/3.1. Extract_Hosts.py'
python './4. SIEM/4.1. Extract_Hosts.py'
python './5. PAM/5.1. Extract_Hosts.py'
python './6. Identity/6.1. Extract_Hosts.py'
python './7. Inventory/7.1. Generate_Protected-Hosts.py'
```

```
deactivate
```

</details>

---

## License

Released under the MIT License, like the rest of this repository. Full terms in [LICENCE.md](../../LICENCE.md).
