# IDP Health Check Report

> Turns the scattered configuration of CrowdStrike Falcon Identity Protection into a monthly report: domain controller health, account risk, detection exclusions, connectors and conditional access rules, cross-referenced against the real server inventory.

<p align="center">
  <img src="../../Catalog/Files/concept-healthIDP.gif" alt="Animated catalog overview for IDP Health Check Report: 13 Raw endpoints from Crowdstrike and VMware feed 7 Silver datasets - connectors, detections, domain controllers, endpoints, exclusions, policy rules and users - the domain controller dataset branches into an Audit of unwatched domain controllers and the user dataset into an Audit of misclassified users, every Silver dataset and every Audit feeds a Gold indicator file of its own (9 in total), and the misclassified users Audit feeds an Automation that reclassifies user accounts in Crowdstrike.">
</p>

<table width="100%">
<thead>
<tr><th>Before<div><img width="300" height="1" alt=""></div></th><th>Now<div><img width="300" height="1" alt=""></div></th><th>What it buys<div><img width="400" height="1" alt=""></div></th></tr>
</thead>
<tbody>
<tr><td>~10 hours by hand every cycle, across the console, NGSIEM dashboards and timeline events</td><td>one pipeline that consolidates everything into seven monthly reports, in the same standard as the other health checks</td><td>silent failures — a DC in limited functionality, a stopped connector, a changed exclusion — no longer go unnoticed</td></tr>
</tbody>
</table>

---

## Why This Project Exists

**Situation:** Identity Protection protects Active Directory, but the health view is fragmented: the sensor configuration on the DCs lives in the console, resource consumption and service alerts in an NGSIEM dashboard, account risk in GraphQL, and connectors and detection exclusions only show up as events in the timeline. Gathering all of that by hand took an analyst roughly **10 hours** every cycle, and, without consolidation, a DC in limited mode, a connector with an expired credential or a new exclusion can go days without being noticed.

**Task:** Bring those signals together in monthly reports, in the same format as the EDR Health Check, so that Identity Protection health is checked without browsing the console screen by screen.

**Action:** Every domain controller is pulled from Falcon with its per-protocol sensor configuration, enriched with its risk factors and the service health of the last 7 days, and cross-referenced against the VMware inventory by MAC address to assign the department; whatever cannot be matched is set aside instead of dropped. Every user gets their risk factors, privileged roles, machines and local administrator rights. Detection exclusions and connectors, which the API does not list directly, are rebuilt from the timeline history, with the last person responsible for each change. Conditional access rules are listed with their conditions and how many times they were triggered, and those that exist but are not actually enforced are flagged. The detections generated in the previous month are counted by type and by severity. Active endpoints, and inactive ones whose computer account is still enabled in AD, get their risk factors, the presence of the Falcon sensor and the state of the computer account, and are cross-referenced against the VMware inventory by MAC address, except workstations, which get a fixed department.

**Result:** The Identity Protection health check becomes automatic and repeatable — replacing roughly **10 hours** of manual work every cycle — with the history accumulated month by month through the reference columns of each report.

---

<details>
<summary><strong>Scripts</strong> (click to expand)</summary>

<table width="100%">
<thead>
<tr><th>Script<div><img width="400" height="1" alt=""></div></th><th>What it does<div><img width="800" height="1" alt=""></div></th></tr>
</thead>
<tbody>
<tr><td><code>Scripts/1. VMware/1.1. Extract_Assets.py</code></td><td>Pulls the VM inventory from VMware (hostname, MAC address, department), skipping templates. This is the source of truth used to attribute every domain controller to the right department.</td></tr>
<tr><td><code>Scripts/2. IDP/2.1. Generate_Controllers.py</code></td><td>Pulls every domain controller known to Identity Protection: sensor status and its cause, the mode of each protocol (Kerberos, NTLM, LDAP, LDAPS, SMB, RDP), the applied policy and the DC's risk factors. Aggregates the service health via NGSIEM (cloud connectivity, Traffic Inspection, pending KB, CPU, memory, disk and health alerts). Cross-references each DC against the VMware inventory by MAC address to assign a department; DCs it cannot match — including those AD still lists but that have no sensor — are set aside in an "Unwatched" file.</td></tr>
<tr><td><code>Scripts/2. IDP/2.2. Generate_Users.py</code></td><td>Pulls every Identity Protection user, joining the AD account and the Entra ID one: department, account type (and whether that classification is confirmed: confirmed in Identity Protection or already equal to the expected type) next to the expected type — service accounts in any SERVICE-ACCOUNTS OU, from any domain, executives by the director job title, and humans for the remaining accounts with an OU —, privileged roles, account state, password and last activity. Lists each user's machines and where they are a local administrator, directly or through a group, and flags each risk factor (no MFA, old password, duplicated password, old account, hidden privileges) as its own column. Lists in the console the accounts whose classification would be corrected to the type expected from the OU; the call that reclassifies them in Identity Protection is commented out and is not executed.</td></tr>
<tr><td><code>Scripts/2. IDP/2.3. Generate_Exclusions.py</code></td><td>Lists every detection whose exclusions have ever been configured or changed: title, type, MITRE tactic and technique, number of changes, date of the last one and who made it. The API does not expose the content of the exclusions, only the change history.</td></tr>
<tr><td><code>Scripts/2. IDP/2.4. Generate_Connectors.py</code></td><td>Rebuilds the current list of connectors (IDaaS and MFA) from the configuration history and validates whether each one is active; when there is an open failure, it brings the status and the error message.</td></tr>
<tr><td><code>Scripts/2. IDP/2.5. Generate_PolicyRules.py</code></td><td>Lists the Identity Protection policy rules (conditional access): whether they are active or in simulation, the action (block or MFA), each included or excluded condition (access type, protocol, user type, attributes and privileges, source endpoints and destinations, with the names resolved) and whether the rule generates an indicator or an e-mail. Counts how many times each rule was triggered, in total and in the last 30 days, and the date of the last trigger, rebuilt from the timeline history. Flags with <code>Item: Enforced</code> whether the rule is actually enforced: active and out of simulation mode.</td></tr>
<tr><td><code>Scripts/2. IDP/2.6. Generate_Detections.py</code></td><td>Counts the Identity Protection detections, except those of informational severity, created in the previous month (from the 1st at 00:00 up to the 1st of the current month, local time), one row per detection type: title, MITRE tactic and technique, total for the month, total per severity and date of the last occurrence.</td></tr>
<tr><td><code>Scripts/2. IDP/2.7. Generate_Endpoints.py</code></td><td>Pulls the Identity Protection endpoints, except mobile devices: every active one and the inactive ones whose computer account is still enabled in AD, which can still authenticate. Brings the type (domain controller, server, VDI or workstation), roles, operating system, whether the Falcon sensor is installed and its version, ZTA score, computer account state (enabled, creation, last password change, delegation), inactivity, risk score and one column per risk factor found, plus <code>Item: Falcon Installed</code>. Workstations get the IT-SERVICEDESK department; the others are cross-referenced against the VMware inventory by MAC address, and those that do not match are set aside in an "Unwatched" file.</td></tr>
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

Run the VMware extraction first: the domain controller and endpoint scripts depend on it to attribute a department.

```
python './1. VMware/1.1. Extract_Assets.py'
python './2. IDP/2.1. Generate_Controllers.py'
python './2. IDP/2.2. Generate_Users.py'
python './2. IDP/2.3. Generate_Exclusions.py'
python './2. IDP/2.4. Generate_Connectors.py'
python './2. IDP/2.5. Generate_PolicyRules.py'
python './2. IDP/2.6. Generate_Detections.py'
python './2. IDP/2.7. Generate_Endpoints.py'
```

```
deactivate
```

</details>

---

## License

Released under the MIT License, like the rest of this repository. Full terms in [LICENCE.md](../../LICENCE.md).
