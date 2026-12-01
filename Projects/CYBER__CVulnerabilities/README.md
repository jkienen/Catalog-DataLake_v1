# Vulnerability Management (Containers)

> Turns what CrowdStrike Falcon knows about container images into a vulnerability report ready to act on: what is running without assessment, which images and CVEs weigh the most, and which package to update to fix them.

<p align="center">
  <img src="../../Catalog/Files/concept-cvulnmanage.gif" alt="Animated catalog overview for Vulnerability Management (Containers): 5 Raw endpoints from Crowdstrike - running images, image registries, assessed images, container vulnerabilities and container packages - feed 4 Silver datasets - running images, assessed images, vulnerabilities and vulnerable packages - each with a Gold indicator file of its own.">
</p>

<table width="100%">
<thead>
<tr><th>Before<div><img width="300" height="1" alt=""></div></th><th>Now<div><img width="300" height="1" alt=""></div></th><th>What it buys<div><img width="400" height="1" alt=""></div></th></tr>
</thead>
<tbody>
<tr><td>image vulnerabilities looked up image by image in the console, without knowing what actually runs</td><td>a monthly report with the running images, the assessed ones, the CVEs and the packages to fix</td><td>remediation prioritized by what is exposed, next to the host vulnerabilities</td></tr>
</tbody>
</table>

---

## Why This Project Exists

**Situation:** Container images concentrate thousands of vulnerabilities inherited from packages and base systems, and Falcon only assesses the images from the registries connected to it. Knowing which images run without assessment, which CVEs hit the most images and which update solves the most problems required cross-referencing several console screens.

**Task:** Bring container vulnerabilities to the same standard as the host vulnerability projects, with a monthly snapshot that shows coverage, exposure and the path to remediation.

**Action:** Running images are checked for assessment and for their source registry; assessed images are gathered with their vulnerabilities and detections; each CVE carries its severity, exploitation, presence in the CISA catalog and reach across the environment; and each vulnerable package carries the version that fixes it.

**Result:** In a single monthly run, the report makes visible what used to stay hidden: running images that were never assessed and the registries they come from, the CVEs that weigh the most - including those on the CISA actively exploited list - and the exact package update that fixes each one.

---

<details>
<summary><strong>Scripts</strong> (click to expand)</summary>

<table width="100%">
<thead>
<tr><th>Script<div><img width="400" height="1" alt=""></div></th><th>What it does<div><img width="800" height="1" alt=""></div></th></tr>
</thead>
<tbody>
<tr><td><code>Scripts/1. Falcon/1.1. Generate_RunningImages.py</code></td><td>Lists the images running on clusters and hosts, pointing out those that run without assessment and those coming from registries that are not connected.</td></tr>
<tr><td><code>Scripts/1. Falcon/1.2. Generate_Images.py</code></td><td>Gathers the images assessed in the registries with their vulnerabilities, detections, packages and base system.</td></tr>
<tr><td><code>Scripts/1. Falcon/1.3. Generate_Vulns.py</code></td><td>Brings each CVE found in the images, with severity, CrowdStrike priority, exploitation, CISA catalog and how many images it hits.</td></tr>
<tr><td><code>Scripts/1. Falcon/1.4. Generate_Packages.py</code></td><td>Lists each vulnerable package with its CVEs and the version that fixes it, to guide the update of the images.</td></tr>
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
python './1. Falcon/1.1. Generate_RunningImages.py'
python './1. Falcon/1.2. Generate_Images.py'
python './1. Falcon/1.3. Generate_Vulns.py'
python './1. Falcon/1.4. Generate_Packages.py'
```

```
deactivate
```

</details>

---

## License

Released under the MIT License, like the rest of this repository. Full terms in [LICENCE.md](../../LICENCE.md).
