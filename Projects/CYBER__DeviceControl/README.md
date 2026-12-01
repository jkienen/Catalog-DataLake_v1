# USB Device Control

> Turns forgotten USB exceptions into a decision: it builds the usage history Falcon discards after 7 days and points out which exceptions can already be revoked.

<p align="center">
  <img src="../../Catalog/Files/concept-devicecontrol.gif" alt="Animated catalog overview for USB Device Control: 3 Raw endpoints from Crowdstrike - USB policies, USB usage and USB file writes - feed 2 Silver datasets - one that cross-references exceptions against usage history and a rolling history of files written to USB - the usage dataset branches into an Audit of stale exceptions; both Silver datasets and the Audit each feed a Gold indicator file (3 in total), and the Audit feeds one Automation that removes stale USB exceptions in Crowdstrike.">
</p>

<table width="100%">
<thead>
<tr><th>Before<div><img width="300" height="1" alt=""></div></th><th>Now<div><img width="300" height="1" alt=""></div></th><th>What it buys<div><img width="400" height="1" alt=""></div></th></tr>
</thead>
<tbody>
<tr><td>impossible past 7 days — Falcon doesn't keep the data</td><td>a rolling 6-month usage history, refreshed weekly</td><td>~8 hours per review, per analyst, replaced by an automatic check</td></tr>
</tbody>
</table>

---

## Why This Project Exists

**Situation:** CrowdStrike Falcon lets exceptions be opened so that a specific USB device bypasses the default block policy, but it only keeps usage history for **7 days**. Past that, there's no way to tell whether a months-old exception is still in use.

**Task:** Build a usage history that outlives Falcon's 7-day window, so exceptions can be checked against real usage instead of staying open indefinitely.

**Action:** Every exception is matched against the accumulated usage history — by its combined ID, or by vendor+product+serial, or by vendor+product alone, depending on what the exception itself declares — and flagged active or dormant with the machines and dates that prove it, delivering the list of what can be revoked.

**Result:** The check, impossible before because the data needed doesn't survive past 7 days on Falcon, becomes automatic — replacing roughly **8 hours per review** of manual work per analyst.

---

<details>
<summary><strong>Scripts</strong> (click to expand)</summary>

<table width="100%">
<thead>
<tr><th>Script<div><img width="400" height="1" alt=""></div></th><th>What it does<div><img width="800" height="1" alt=""></div></th></tr>
</thead>
<tbody>
<tr><td><code>Scripts/1. Falcon/1.1. Extract_Weekly_Usage.py</code></td><td>Authenticates to Falcon and runs an NGSIEM query for the last 7 days of USB/removable-storage events (connected, blocked, policy violation). Appends the new events to the rolling usage history, removes duplicates, and drops anything older than 6 months.</td></tr>
<tr><td><code>Scripts/1. Falcon/1.2. Extract_Weekly_File_Writes.py</code></td><td>Queries NGSIEM for the files written to USB in the last 7 days — file, type, size, device, user and machine — and appends them to a rolling history, week after week, showing what actually leaves through each allowed device.</td></tr>
<tr><td><code>Scripts/1. Falcon/1.3. Extract_USB_Devices.py</code></td><td>Authenticates to Falcon and pulls every Device Control policy, flattening each USB exception (by vendor/product/serial) into one row: the current allow-list.</td></tr>
<tr><td><code>Scripts/1. Falcon/1.4. Generate_USB-Audit-Usage.py</code></td><td>Cross-references the exceptions against the accumulated usage history, matching each one by its combined ID, or by vendor+product+serial, or by vendor+product alone, depending on what the exception itself declares. Outputs one audit row per exception: active or dormant, last seen, and on which machines.</td></tr>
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

Run on a weekly schedule, so no usage window is lost to Falcon's 7-day retention:

```
python './1. Falcon/1.1. Extract_Weekly_Usage.py'
python './1. Falcon/1.2. Extract_Weekly_File_Writes.py'
python './1. Falcon/1.3. Extract_USB_Devices.py'
python './1. Falcon/1.4. Generate_USB-Audit-Usage.py'
```

```
deactivate
```

</details>

---

## License

Released under the MIT License, like the rest of this repository. Full terms in [LICENCE.md](../../LICENCE.md).
