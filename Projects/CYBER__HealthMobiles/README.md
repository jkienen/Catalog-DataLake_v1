# Mobiles Health Check Report

> Turns the posture of the corporate phones protected by CrowdStrike Falcon for Mobile into an automated report: the Zero Trust assessment of each device and the month's detections, ready to act on.

<p align="center">
  <img src="../../Catalog/Files/concept-healthMobiles.gif" alt="Animated catalog overview for Mobiles Health Check Report: 3 Raw endpoints from Crowdstrike - the host inventory, the Zero Trust assessment and the mobile detections - feed 2 Silver datasets - Android devices with their assessment signals and last month's mobile detections - each with a Gold indicator file of its own.">
</p>

<table width="100%">
<thead>
<tr><th>Before<div><img width="300" height="1" alt=""></div></th><th>Now<div><img width="300" height="1" alt=""></div></th><th>What it buys<div><img width="400" height="1" alt=""></div></th></tr>
</thead>
<tbody>
<tr><td>phone posture and detections checked device by device in the console</td><td>a monthly report with every device and every detection</td><td>the mobile fleet seen to the same standard as servers and workstations</td></tr>
</tbody>
</table>

---

## Why This Project Exists

**Situation:** Corporate phones carry e-mail, apps and access to the company network, but their posture stayed out of the health reports: knowing which devices have no screen lock, allow installing apps from outside the store or have Falcon not reporting meant opening the console and checking device by device.

**Task:** Bring the mobile fleet into the same health check that already covers the EDR and Identity, with the assessment of each device and the period's detections in a format that can be compared month after month.

**Action:** Each Falcon for Mobile phone is evaluated by the Zero Trust Assessment — the scores and each security signal from the system and the sensor, flagged as Ok or Attention — and the previous month's detections are gathered by type, with how many devices each one hit and at what severity.

**Result:** Every month, the report shows each phone's Zero Trust posture - screen lock, sensor health and the other assessment signals - next to the month's detections ranked by severity, so the riskiest devices surface first.

---

<details>
<summary><strong>Scripts</strong> (click to expand)</summary>

<table width="100%">
<thead>
<tr><th>Script<div><img width="400" height="1" alt=""></div></th><th>What it does<div><img width="800" height="1" alt=""></div></th></tr>
</thead>
<tbody>
<tr><td><code>Scripts/1. Falcon/1.1. Generate_Assets.py</code></td><td>Lists each Falcon for Mobile phone — device, owner, system, model and state — with the Zero Trust Assessment scores and signals, one report per operating system.</td></tr>
<tr><td><code>Scripts/1. Falcon/1.2. Generate_Detections.py</code></td><td>Gathers the previous month's mobile detections by type, with how many occurred, on how many devices, per severity and when the last one happened.</td></tr>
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

The two scripts are independent and can run in any order.

```
python './1. Falcon/1.1. Generate_Assets.py'
python './1. Falcon/1.2. Generate_Detections.py'
```

```
deactivate
```

</details>

---

## License

Released under the MIT License, like the rest of this repository. Full terms in [LICENCE.md](../../LICENCE.md).
