# EDR Health Check Report

> Turns a full day of manual CrowdStrike auditing into an automated report: sensor health, policies and exclusions, cross-referenced against the real server inventory.

<p align="center">
  <img src="../../Catalog/Files/concept-healthEDR.gif" alt="Animated catalog overview for EDR Health Check Report: 12 Raw endpoints from Crowdstrike and VMware feed 7 Silver datasets - assets per OS, exclusions per type and last month's detections - the three asset datasets branch into an Audit of unwatched hosts per OS, every Silver dataset and every Audit feeds a Gold indicator file of its own (10 in total), the audits feed an Automation that deletes unwatched assets in Crowdstrike and the asset datasets feed one that reassigns asset tags there.">
</p>

<table width="100%">
<thead>
<tr><th>Before<div><img width="300" height="1" alt=""></div></th><th>Now<div><img width="300" height="1" alt=""></div></th><th>What it buys<div><img width="400" height="1" alt=""></div></th></tr>
</thead>
<tbody>
<tr><td>~8 hours by hand, per client, every cycle</td><td>one automated pipeline, same report</td><td>a consistency no manual version reached</td></tr>
</tbody>
</table>

---

## Why This Project Exists

**Situation:** Building a CrowdStrike EDR health-check report (sensor health, security best practices, configured exceptions) took an analyst roughly **8 hours**, a full day, on a monthly or weekly cadence, and it had to be rebuilt per client. At a day each, doing it by hand for every client stops being feasible.

**Task:** Automate that report so it protects the endpoint perimeter the way the manual version did — sensor status, policy exceptions, security best practices — without costing a day of analyst time per client.

**Action:** Every host pulled from Falcon is cross-referenced against the VMware inventory to attribute it to the right department; whatever cannot be matched is set aside instead of silently dropped. Every exclusion configured in Falcon — IOA, Sensor Visibility, ML — is captured by type, because a quiet exception is exactly what weakens protection without anyone noticing. The detections generated in the previous month are counted by type and by severity.

**Result:** The manual report is gone, and what replaced it didn't just save the analyst's **day per client**: the automated reports come out to a noticeably more consistent standard than the manual ones ever did.

---

<details>
<summary><strong>Scripts</strong> (click to expand)</summary>

<table width="100%">
<thead>
<tr><th>Script<div><img width="400" height="1" alt=""></div></th><th>What it does<div><img width="800" height="1" alt=""></div></th></tr>
</thead>
<tbody>
<tr><td><code>Scripts/1. VMware/1.1. Extract_Assets.py</code></td><td>Pulls the VM inventory from VMware (hostname, MAC address, department), skipping templates. This is the source of truth used to attribute every monitored endpoint to the right department.</td></tr>
<tr><td><code>Scripts/2. EDR/2.1. Generate_Assets.py</code></td><td>Pulls every host from CrowdStrike Falcon: its assigned policies (Prevention, Device Control, Firewall, Sensor Update, Content Update) and its Zero Trust Assessment sensor-health signals, including Reduced Functionality Mode. Cross-references each host against the VMware inventory by MAC address to assign it a department; hosts it cannot match are set aside in a separate "Unwatched" file per OS instead of silently dropped.</td></tr>
<tr><td><code>Scripts/2. EDR/2.2. Generate_Exclusions.py</code></td><td>Pulls every exclusion configured in Falcon (IOA, Sensor Visibility, and ML): the specific processes, paths or files exempted from detection or prevention, one report per exclusion type.</td></tr>
<tr><td><code>Scripts/2. EDR/2.3. Generate_Detections.py</code></td><td>Counts the EDR detections, except those of informational severity, created in the previous month (from the 1st at 00:00 up to the 1st of the current month, local time), one row per detection type: name in the "tactic via technique" format, as in the console, MITRE tactic and technique, total for the month, total per severity and date of the last occurrence.</td></tr>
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

Run the VMware extraction first: the EDR script depends on it to attribute hosts to a department.

```
python './1. VMware/1.1. Extract_Assets.py'
python './2. EDR/2.1. Generate_Assets.py'
python './2. EDR/2.2. Generate_Exclusions.py'
python './2. EDR/2.3. Generate_Detections.py'
```

```
deactivate
```

</details>

---

## License

Released under the MIT License, like the rest of this repository. Full terms in [LICENCE.md](../../LICENCE.md).
