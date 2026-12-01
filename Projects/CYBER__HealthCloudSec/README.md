# CloudSec Health Check Report

> Turns CrowdStrike Falcon Cloud Security into an automated health report for the cloud and the containers: connectors, sensor coverage, misconfigurations, risks, compliance, exposure and detections, ready to act on.

<p align="center">
  <img src="../../Catalog/Files/concept-healthCloudSec.gif" alt="Animated catalog overview for CloudSec Health Check Report: 18 Raw endpoints from Crowdstrike - cloud accounts per provider, image registries, scan schedule, Kubernetes clusters and nodes, admission policies, configuration rules, compliance frameworks, cloud risks, exposed assets, workload detections and the host inventory - feed 8 Silver datasets - connectors, clusters, nodes, misconfigurations, exposed assets, risks, compliance and detections - each with a Gold indicator file of its own.">
</p>

<table width="100%">
<thead>
<tr><th>Before<div><img width="300" height="1" alt=""></div></th><th>Now<div><img width="300" height="1" alt=""></div></th><th>What it buys<div><img width="400" height="1" alt=""></div></th></tr>
</thead>
<tbody>
<tr><td>cloud health checked screen by screen in the console, with no history</td><td>one report with the cloud, the clusters and the policies in the same standard</td><td>the cloud tracked with the same yardstick as the EDR and Identity, on any provider</td></tr>
</tbody>
</table>

---

## Why This Project Exists

**Situation:** Cloud Security concentrates a lot - connected cloud accounts and registries, Kubernetes clusters, thousands of configuration rules, identity risks, compliance frameworks and container detections - spread across dozens of screens. Knowing whether a connector stopped, whether a cluster has no sensor or whether there are resources exposed to the internet depended on someone browsing through all of them.

**Task:** Bring the cloud into the same health check that already covers the EDR, Identity and mobile phones, with a view that works the same for Google Cloud, AWS, Azure and OCI and that can be compared month after month.

**Action:** Each connector is checked for status, permissions and credentials; each cluster and each container host, for the presence of the sensor; configuration rules, risks and exposed resources are gathered by severity; compliance is measured requirement by requirement against NIST CSF and the CIS benchmark of each platform present; and the clusters' admission policy shows whether the environment blocks or only alerts.

**Result:** In a single run, the report surfaces the gaps that used to go unnoticed across the cloud and the containers: expired registry credentials, clusters and container hosts without sensor coverage, failing compliance rules, internet-exposed resources, credentials stored inside images and admission policies left in alert-only mode.

---

<details>
<summary><strong>Scripts</strong> (click to expand)</summary>

<table width="100%">
<thead>
<tr><th>Script<div><img width="400" height="1" alt=""></div></th><th>What it does<div><img width="800" height="1" alt=""></div></th></tr>
</thead>
<tbody>
<tr><td><code>Scripts/1. Falcon/1.1. Generate_Connectors.py</code></td><td>Lists the connected cloud accounts and image registries, with status, permissions, credentials and scan schedule.</td></tr>
<tr><td><code>Scripts/1. Falcon/1.2. Generate_Clusters.py</code></td><td>Shows each Kubernetes cluster with its version, sensor coverage over nodes and containers, and whether the admission policy blocks, alerts or is turned off.</td></tr>
<tr><td><code>Scripts/1. Falcon/1.3. Generate_Nodes.py</code></td><td>Lists each host that runs containers, in a cluster or standalone, pointing out those without the Falcon sensor.</td></tr>
<tr><td><code>Scripts/1. Falcon/1.4. Generate_Misconfigurations.py</code></td><td>Gathers the evaluated configuration rules, with how many resources fail, the severity and the linked compliance control.</td></tr>
<tr><td><code>Scripts/1. Falcon/1.5. Generate_ExposedAssets.py</code></td><td>Lists the publicly exposed cloud resources, with the exposure type and the misconfigurations of each one.</td></tr>
<tr><td><code>Scripts/1. Falcon/1.6. Generate_Risks.py</code></td><td>Lists the open cloud risks, with severity, risk factors, how long they have existed and how to remediate them.</td></tr>
<tr><td><code>Scripts/1. Falcon/1.7. Generate_Compliance.py</code></td><td>Details, requirement by requirement, NIST CSF and the CIS benchmark of each platform present in the environment, with the score of the framework, of each section and of each evaluated requirement.</td></tr>
<tr><td><code>Scripts/1. Falcon/1.8. Generate_Detections.py</code></td><td>Gathers the previous month's workload detections by type, with the actual severity, the affected images and containers and how many were blocked.</td></tr>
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

The scripts are independent and can run in any order.

```
python './1. Falcon/1.1. Generate_Connectors.py'
python './1. Falcon/1.2. Generate_Clusters.py'
python './1. Falcon/1.3. Generate_Nodes.py'
python './1. Falcon/1.4. Generate_Misconfigurations.py'
python './1. Falcon/1.5. Generate_ExposedAssets.py'
python './1. Falcon/1.6. Generate_Risks.py'
python './1. Falcon/1.7. Generate_Compliance.py'
python './1. Falcon/1.8. Generate_Detections.py'
```

```
deactivate
```

</details>

---

## License

Released under the MIT License, like the rest of this repository. Full terms in [LICENCE.md](../../LICENCE.md).
