#################################### Part 0: Import modules ->

import os
import re
import html
import json
import yaml
import networkx as nx
from datetime import datetime
from pyvis.network import Network



#################################### Part 1: Setup ->

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAYERS_DIR = os.path.join(ROOT, "Layers")

# Shown at the top of the side panel, over the canvas
TITLE = "DATA LAKE"

# Shown in the browser tab (title bar) - independent of TITLE
TAB_TITLE = "Catalog - Data Lake"

# Source repo documentation
REPO = "https://github.com/jkienen/Catalog-DataLake_v1"

# Main client: always loaded first, listed first in the Client selector (so
# it is the one selected when the page opens) and shown with PARENT_LABEL.
# Must match the folder name under Layers/.
PARENT_CLIENT = "CLIENT-A"
PARENT_LABEL = "(Parent)"

# Text shown in the Client selector, per folder under Layers/ - e.g.
# {"CLIENT": "Example Corp Ltd"}. A folder not listed here is shown with its own
# name. Only the shown text changes: filters, PARENT_CLIENT and the lake
# paths keep using the folder name.
CLIENT_LABELS = {
  "CLIENT-A": "Client A",
  "CLIENT-B": "Client B",
  "CLIENT-C": "Client C",
}

# Every node is drawn inside a box, with the box name on top (shown in
# uppercase). Name of the box of each layer - layers with the same name
# share one box, side by side. A layer left out gets one box per platform
# instead, named after the platform, and a platform is never split across
# sub-columns (unless it alone has more than MAX_ROWS_PER_COLUMN nodes -
# then its box spans its own sub-columns). The smaller platform boxes sit
# side by side under a wider one, all stretched to its width.
BOX_NAMES = {
  "silver": "PIPELINES",
  "audit": "PIPELINES",
  "gold": "DASHBOARDS",
  "automation": "SOAR",
}

# Browser tab icon - data URI, fully local (no external file/network fetch).
# <link rel="icon"> needs an image, not raw text, so the emoji is wrapped in
# the minimal SVG needed to render it as one - nothing else is added to it.
FAVICON = "data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text x='50' y='75' font-size='80' text-anchor='middle'>🔻</text></svg>"

# Layout: each layer gets a fixed column
COLORS = {"raw": "#ff7f50", "silver": "#4fc3f7", "audit": "#ab47bc", "gold": "#ffd54f", "automation": "#66bb6a"}
COLUMN = {"raw": 0, "silver": 0.7, "audit": 1.2, "gold": 1.9, "automation": 2.4}
# Layers unchecked in the download to start (the last ones in column order, so the checked layers stay a run from the first)
DOWNLOAD_UNCHECKED = {"gold", "automation"}
COL_WIDTH = 650
ROW_HEIGHT = 90
NODE_SIZE = 16

# A layer with more visible nodes than MAX_ROWS_PER_COLUMN (after the
# filters) is split into balanced side-by-side sub-columns, SUBCOLUMN_WIDTH
# apart, and every layer to its right shifts by the extra width. Applies to
# any layer.
MAX_ROWS_PER_COLUMN = 15
SUBCOLUMN_WIDTH = 300

# Space around the boxes of BOX_NAMES: BOX_PADDING between the nodes and the
# box edge, BOX_LABEL_HEIGHT on top for the name, BOX_GAP between two boxes.
# A box never runs into the one on its left - its layer (and every layer
# after it) moves right until they are BOX_GAP apart.
BOX_PADDING = 20
BOX_LABEL_HEIGHT = 28
BOX_GAP = 40

# Overview: once the view is zoomed out past OVERVIEW_SCALE - where a node
# label (drawn at 14px times the zoom) gets too small to read - the nodes are
# covered by a summary: one box per layer, side by side, titled with the layer.
# Raw holds one chip per platform, the other layers one chip per project (Audit
# counted inside Silver, Gold counting its KPIs, Automation listing its
# routines), each with its count and its share of the layer. The arrows
# between two chips are merged into one line, thicker the more arrows it stands
# for. Zooming back in, or clicking a chip or a box, shows the nodes again.
# 0 turns the overview off.
OVERVIEW_SCALE = 0.3

# How far the view can be zoomed out, as a fraction of the zoom the overview
# is laid out for (the opening zoom, or OVERVIEW_SCALE when the page opens
# closer than that) - past it the graph would shrink until it vanishes.
# 0 lifts the limit.
ZOOM_OUT_LIMIT = 0.3

# States checkbox: (value stored on the node, label shown in the sidebar).
STATE_LABELS = [("PRD", "In production"), ("HML", "In staging")]

# Nodes not in production (any state but PRD) are drawn faded, dot and
# label, at this opacity - 1 draws them as the others. While below 1, the
# States filter shows each state's look as a dot after its label.
NON_PRD_OPACITY = 0.40

# Clicking a node lights it up together with the nodes connected to it: they
# are drawn at full opacity (even when not in production), with a border and a
# glow in HIGHLIGHT_COLOR, and the edges between them take the same color.
# HIGHLIGHT_CHAIN True lights the whole chain - every source upstream and every
# consumer downstream, walked as the Projects filter does. False lights only the
# nodes one edge away. Clicking empty space turns the highlight off.
HIGHLIGHT_COLOR = "#ff1744"
HIGHLIGHT_CHAIN = True

# Fields shown in the detail panel, per layer. "state" is not a YAML field: it
# is the folder the file is in (PRD/HML), shown as its STATE_LABELS text alone,
# with no label.
DETAIL_FIELDS_BY_LAYER = {
  "raw": ["state", "description", "sample_output", "owner", "execution_schedule"],
  "silver": ["state", "sample_output", "owner", "execution_schedule"],
  "audit": ["state", "description"],
  "gold": ["state", "description", "kpis"],
  "automation": ["state", "description", "target", "frequency", "execution_schedule"],
}

# Short fields, shown as a compact label/value list instead of a full section
# - still in DETAIL_FIELDS_BY_LAYER order, consecutive ones grouped together.
DETAIL_INLINE_FIELDS = {"state", "owner", "execution_schedule", "frequency", "target"}

# Detail panel: the title of each field's section - a field left out is shown
# with its own name, "_" as a space.
DETAIL_LABELS = {"sample_output": "Sample output", "execution_schedule": "Execution schedule", "kpis": "KPIs"}

JSON_TOKEN_RE = re.compile(r'("(\\u[a-fA-F0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\btrue\b|\bfalse\b|\bnull\b|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)')




#################################### Part 2: Catalog Loading ->

def as_list(value):
  """sources_*/generates_audits should be a list or absent, but the
  catalog uses "NA" as an empty placeholder - treat both as []."""
  return value if isinstance(value, list) else []

def client_label(client):
  """CLIENT_LABELS when the folder is listed there, the folder name
  otherwise - PARENT_LABEL is appended to the main client either way."""
  label = CLIENT_LABELS.get(client, client)
  return f"{label} {PARENT_LABEL}" if client == PARENT_CLIENT else label

def client_order(clients):
  """PARENT_CLIENT first, the others alphabetically by the label shown."""
  return sorted(clients, key=lambda c: (c != PARENT_CLIENT, CLIENT_LABELS.get(c, c)))

def node_key(client, rid):
  """The same id is reused across clients (each one documents its own copy
  of a dataset), so a node is keyed by client + id, never by id alone."""
  return f"{client}/{rid}"

def load_all():
  """Reads Layers/<Client>/{PRD,HML}/**/*.yaml - Client is any direct
  subfolder of Layers/, discovered at runtime (not hardcoded). Each file's
  text is kept as it is on disk (newline="" keeps its line endings), with its
  path under Layers/, for the sidebar's Download."""
  nodes = {}
  for client in client_order(os.listdir(LAYERS_DIR)):
    client_dir = os.path.join(LAYERS_DIR, client)
    if not os.path.isdir(client_dir):
      continue
    for env in ("PRD", "HML"):
      base = os.path.join(client_dir, env)
      if not os.path.isdir(base):
          continue
      for dirpath, _dirs, filenames in os.walk(base):
          for fname in filenames:
            if not fname.endswith(".yaml"):
              continue
            path = os.path.join(dirpath, fname)
            with open(path, encoding="utf-8", newline="") as f:
              text = f.read()
            rec = yaml.safe_load(text)
            rec["_env"] = env
            rec["_client"] = client
            rec["_id"] = rec.get("id", fname[:-5])
            rec["_text"] = text
            rec["_file"] = os.path.relpath(path, LAYERS_DIR).replace(os.sep, "/")
            nodes[node_key(client, rec["_id"])] = rec
  return nodes



#################################### Part 3: Detail Panel ->

def highlight_json(text):
  """Syntax highlight for sample_output - html.escape runs with
  quote=False to keep literal ", which the regex uses to find strings."""
  escaped = html.escape(text, quote=False)
  def repl(m):
    token = m.group(0)
    if token.startswith('"'): cls = "jk" if token.rstrip().endswith(":") else "js"
    elif token in ("true", "false", "null"): cls = "jb"
    else: cls = "jn"
    return f'<span class="{cls}">{token}</span>'
  return JSON_TOKEN_RE.sub(repl, escaped)

def format_text(text):
  """A blank line starts a new paragraph, a single line break stays a line
  break - paragraphs get a small gap instead of a whole empty line."""
  paragraphs = re.split(r"\n\s*\n", str(text).strip())
  return "".join("<p>" + html.escape(p).replace("\n", "<br>") + "</p>" for p in paragraphs)

def format_kpis(kpis):
  """One block per KPI: its number and title, then calculation and reason,
  each led by its name (filters/view are left out)."""
  blocks = []
  for i, kpi in enumerate(kpis, 1):
    title = html.escape(str(kpi.get("title", "")))
    rows = ""
    for field in ("calculation", "reason"):
      value = kpi.get(field)
      value_text = "—" if value is None else html.escape(str(value))
      rows += f'<p><span class="d-kpi-key">{field.capitalize()}</span>{value_text}</p>'
    blocks.append(f'<div class="d-kpi"><div class="d-kpi-title"><span class="d-kpi-n">{i}</span>{title}</div>{rows}</div>')
  return "".join(blocks)

def node_details(nid, rec):
  """HTML for the detail panel when a node is clicked - full text, no
  truncation. A header (layer color, id, project or platform), then the
  DETAIL_FIELDS_BY_LAYER fields in order: one section each, or a label/value
  list for a run of DETAIL_INLINE_FIELDS - the layer is told by the dot's
  color, so it is not written out again."""
  layer = rec.get("layer")
  sections = meta = ""
  for field in DETAIL_FIELDS_BY_LAYER.get(layer, []):
    value = rec.get("_env") if field == "state" else rec.get(field)
    if not value: continue
    label = html.escape(DETAIL_LABELS.get(field, field.replace("_", " ").capitalize()))
    if field in DETAIL_INLINE_FIELDS:
      if field == "state":
        meta += (f'<dd class="d-state {"d-prd" if value == "PRD" else "d-hml"}">'
                 f'{html.escape(dict(STATE_LABELS).get(value, value))}</dd>')
      else: meta += f"<dt>{label}</dt><dd>{html.escape(str(value))}</dd>"
      continue
    if meta:
      sections += f'<dl class="d-meta">{meta}</dl>'
      meta = ""
    if field == "sample_output": body = f"<pre>{highlight_json(str(value))}</pre>"
    elif field == "kpis": body = format_kpis(value)
    else: body = format_text(value)
    sections += f'<div class="d-row"><div class="d-label">{label}</div><div class="d-value">{body}</div></div>'
  if meta:
    sections += f'<dl class="d-meta">{meta}</dl>'
  return (f'<div class="d-head"><span class="d-dot" style="background:{COLORS.get(layer, "#aaaaaa")}"></span>'
          f'<span class="d-name">{html.escape(nid)}</span></div>'
          f'<div class="d-sub">{html.escape(str(group_of(rec)))}</div>{sections}')



#################################### Part 4: Graph Construction ->

def group_of(rec):
  """Raw has no 'project' (platform is shared across projects) - falls
  back to 'platform' in that case."""
  return rec.get("project") or rec.get("platform") or "outros"

def platform_of(rec):
  """Automation has no 'platform' - its 'target' is the platform it acts
  on, so the Platforms filter treats both as the same field."""
  return rec.get("platform") or rec.get("target")

def short_title(rec):
  """The first line of the description, without its closing colon - the
  readable name the overview shows for an automation."""
  for line in str(rec.get("description") or "").splitlines():
    if line.strip(): return line.strip().rstrip(":").strip()
  return rec["_id"]

def state_opacity(env):
  """Production nodes are drawn as they are, any other state faded to
  NON_PRD_OPACITY - the States filter dots use the same value."""
  return 1 if env == "PRD" else NON_PRD_OPACITY

def build_graph(nodes):
  graph = nx.DiGraph()
  # stack nodes from the same project/platform together within a column (layer)
  ordered = sorted(nodes.items(), key=lambda kv: (COLUMN.get(kv[1].get("layer"), 0), group_of(kv[1]), kv[0]))
  row_in_col = {}
  for nid, rec in ordered:
    col = COLUMN.get(rec.get("layer"), 0)
    row = row_in_col.get(col, 0)
    row_in_col[col] = row + 1
    graph.add_node(
      nid, label=rec["_id"], detail=node_details(rec["_id"], rec), color=COLORS.get(rec.get("layer"), "#aaaaaa"),
      shape="dot", size=NODE_SIZE, x=col * COL_WIDTH, y=row * ROW_HEIGHT, physics=False, row=row,
      opacity=state_opacity(rec.get("_env")),
      layer=rec.get("layer"), plat=platform_of(rec), proj=rec.get("project"), kpis=len(as_list(rec.get("kpis"))), short=short_title(rec),
      env=rec.get("_env"), client=rec.get("_client"), file=rec["_file"], yaml=rec["_text"])
  # a declared source resolves inside the same client only - an edge never
  # crosses from one client's catalog into another's
  for nid, rec in nodes.items():
    sources = as_list(rec.get("sources_raw")) + as_list(rec.get("sources_silver")) + as_list(rec.get("sources_audit"))
    for ref in sources:
      key = node_key(rec["_client"], ref)
      if key in nodes: graph.add_edge(key, nid)
    for ref in as_list(rec.get("generates_audits")):
      key = node_key(rec["_client"], ref)
      if key in nodes: graph.add_edge(nid, key)
  return graph



#################################### Part 5: Sidebar (Filters) ->

def checkbox_options(cls, items, swatch=None):
  """One checkbox row per (value, text) item. swatch (optional): value ->
  opacity, shown as a dot after the text (how the nodes with that value are
  drawn)."""
  def option(value, text):
    dot = f'<span class="f-swatch" style="opacity:{swatch(value)}"></span>' if swatch else ""
    return (f'<label class="f-option"><input type="checkbox" class="{cls}" value="{html.escape(value)}">'
            f'{html.escape(text)}{dot}</label>')
  return "".join(option(value, text) for value, text in items)

def search_group(label, cls, items, swatch=None):
  """A filter category (States, Platforms, Projects) as a search box that
  opens a scrollable list of its checkboxes (FILTER_SCRIPT reads them like
  plain checkboxes), narrowed as the user types, with the checked options
  shown as removable chips above the box. items: list of (value, text) -
  multi-select, OR within the category."""
  name = html.escape(label)
  return (f'<div class="f-group f-search"><div class="f-group-title">{name}</div><div class="f-chips"></div>'
          f'<div class="f-combo"><input type="text" class="f-search-box" placeholder="Search {name.lower()}" '
          f'autocomplete="off" spellcheck="false" aria-label="Search {name.lower()}" aria-expanded="false">'
          f'<div class="f-list" hidden>{checkbox_options(cls, items, swatch)}'
          '<div class="f-empty" hidden>Nothing found</div></div></div></div>')

def download_group():
  """Download block, hidden until a project is checked: one checkbox per
  layer, in column order (FILTER_SCRIPT keeps the checked ones a run from the
  first) and checked to start except DOWNLOAD_UNCHECKED, with the layer's color dot
  and its count of visible files (filled in by FILTER_SCRIPT), one to add a
  PNG of the graph of those layers, then the button that zips them. The
  card is collapsed to start: its title is a button that expands and
  collapses the options (FILTER_SCRIPT toggles it)."""
  options = "".join(
    f'<label class="f-option"><input type="checkbox" class="f-dl" value="{html.escape(layer)}"{"" if layer in DOWNLOAD_UNCHECKED else " checked"}>'
    f'{html.escape(layer.capitalize())}<span class="f-swatch" style="background:{COLORS[layer]}"></span>'
    f'<span class="f-count"></span></label>'
    for layer in sorted(COLUMN, key=COLUMN.get))
  image = '<label class="f-option f-image"><input type="checkbox" id="download-image" checked>Graph image (.png)</label>'
  toggle = ('<button type="button" class="f-group-title" id="download-toggle" aria-expanded="false" '
            'aria-controls="download-body">Download<span class="dl-chevron"></span></button>')
  return (f'<div class="f-group" id="download-group" hidden>{toggle}'
          f'<div id="download-body" hidden>{options}{image}<button type="button" id="download-btn"></button></div></div>')

# Pyvis has no "connected to X" filter nor a detail panel built in - injects
# into the generated HTML a sidebar that toggles between the filters
# (States/Platforms/Projects, multi-select - OR within a category, AND
# across categories, cascading) and the clicked node's details, always in
# the same place (a gray title says which). Client is single-select, stays
# outside the toggle, and is the outermost filter in the cascade: Platforms and
# Projects the client does not have are hidden, a State it has no file in is
# grayed out. Once a project is checked, a Download block under the filters
# zips the YAML files of the nodes on screen, in the layers checked there,
# with a PNG of the graph of those layers.
SIDE_PANEL = """
<style>
  body {{ margin: 0; display: flex; height: 100vh; overflow: hidden; }}
  .card {{ flex: 1 1 0; min-width: 0; }}
  #side-panel {{
    width: 25%; flex-shrink: 0; background: #111; box-sizing: border-box;
    height: 100vh; overflow-y: auto; font-family: sans-serif;
    display: flex; flex-direction: column; border-left: 1px solid #222;
    scrollbar-width: thin; scrollbar-color: #333 transparent;
  }}
  /* centered over the canvas: the side panel takes the right 25%, so the
     middle of the remaining 75% is at 37.5% of the viewport */
  #graph-title {{
    position: fixed; top: 14px; left: 37.5%; transform: translateX(-50%);
    z-index: 5; color: #fff; font-family: sans-serif; font-size: 18px;
    font-weight: 700; letter-spacing: 0.18em; pointer-events: none;
  }}
  /* same centering as #graph-title, vertically centered on the canvas */
  #empty-state {{
    position: fixed; top: 50%; left: 37.5%; transform: translate(-50%, -50%);
    z-index: 5; color: #888; font-family: sans-serif; font-size: 14px;
    pointer-events: none; display: none;
  }}
  /* shown while the overview is on: bottom right of the canvas (the side
     panel takes the right 25%), in the same box style as #counts-box */
  #overview-hint {{
    position: fixed; bottom: 12px; right: calc(25% + 12px);
    z-index: 5; background: rgba(17,17,17,0.85); color: #aaa; font-family: sans-serif;
    font-size: 12px; padding: 8px 14px; border-radius: 6px; pointer-events: none;
    white-space: nowrap; display: none;
  }}
  #gammaar {{ padding: 20px; border-bottom: 1px solid #222; }}
  #gammaar label, #mode-title {{
    display: block; color: #888; text-transform: uppercase;
    letter-spacing: 0.08em; font-size: 11px; font-weight: 700;
  }}
  /* native arrow swapped for an inline chevron, so it matches the dark theme */
  #gammaar select {{
    width: 100%; margin-top: 8px; padding: 9px 34px 9px 12px;
    background: #1b1b1b url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'%3E%3Cpath d='M3 4.5l3 3 3-3' fill='none' stroke='%23888' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") no-repeat right 12px center;
    color: #eee; border: 1px solid #333; border-radius: 6px; cursor: pointer;
    font-family: sans-serif; font-size: 13px; appearance: none; -webkit-appearance: none;
    transition: border-color 0.15s, box-shadow 0.15s;
  }}
  #gammaar select:hover {{ border-color: #4a4a4a; }}
  #gammaar select:focus {{ outline: none; border-color: #4fc3f7; box-shadow: 0 0 0 3px rgba(79,195,247,0.15); }}
  #gammaar option {{ background: #1b1b1b; color: #eee; }}
  /* the gray title says Filters or Details; Details also gets a way back */
  #mode-title {{ display: flex; align-items: center; justify-content: space-between; padding: 20px 20px 0; }}
  #back-btn {{
    background: none; border: 0; padding: 0; cursor: pointer; color: #777;
    font-family: sans-serif; font-size: 11px; transition: color 0.12s;
  }}
  #back-btn:hover {{ color: #eee; }}
  #filter-sidebar {{ padding: 8px 20px 20px; }}
  .f-group {{ padding: 14px 0; }}
  .f-group + .f-group {{ border-top: 1px solid #1f1f1f; }}
  .f-group-title {{ color: #eee; font-size: 13px; font-weight: 600; margin-bottom: 6px; }}
  /* how the option's nodes are drawn: a dot at their opacity */
  .f-swatch {{
    display: inline-block; width: 8px; height: 8px; border-radius: 50%;
    background: #ddd; margin-left: 8px; vertical-align: 1px;
  }}
  /* each option is a full-width row; restrictOptions only hides it or clears
     its inline display, so the display set here is kept */
  .f-option {{
    display: block; color: #aaa; font-size: 13px; padding: 6px 8px; margin: 0 -8px;
    border-radius: 6px; cursor: pointer; user-select: none;
    transition: background 0.12s, color 0.12s;
  }}
  .f-option:hover {{ background: #1a1a1a; color: #fff; }}
  .f-option:has(input:checked) {{ color: #fff; }}
  .f-option:has(input:disabled) {{ cursor: not-allowed; background: none; color: #aaa; }}
  .f-option input {{
    appearance: none; -webkit-appearance: none; width: 16px; height: 16px;
    margin: 0 10px 0 0; vertical-align: -3px; border: 1.5px solid #555;
    border-radius: 4px; background: #0d0d0d; cursor: inherit;
    transition: background-color 0.12s, border-color 0.12s;
  }}
  .f-option:hover input:not(:disabled) {{ border-color: #888; }}
  /* States, Platforms and Projects: a search box (styled like the client
     select, with a magnifier) that opens a scrollable list of the category's
     checkboxes; the checked options sit above it as removable chips */
  .f-combo {{ margin-top: 6px; }}
  .f-search-box {{
    width: 100%; box-sizing: border-box; padding: 9px 12px 9px 32px;
    background: #1b1b1b url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='14' viewBox='0 0 14 14'%3E%3Ccircle cx='6' cy='6' r='4.2' fill='none' stroke='%23888' stroke-width='1.5'/%3E%3Cpath d='M9.2 9.2L12.5 12.5' stroke='%23888' stroke-width='1.5' stroke-linecap='round'/%3E%3C/svg%3E") no-repeat 11px center;
    color: #eee; border: 1px solid #333; border-radius: 6px;
    font-family: sans-serif; font-size: 13px; transition: border-color 0.15s, box-shadow 0.15s;
  }}
  .f-search-box::placeholder {{ color: #777; }}
  .f-search-box:hover {{ border-color: #4a4a4a; }}
  .f-search-box:focus {{ outline: none; border-color: #4fc3f7; box-shadow: 0 0 0 3px rgba(79,195,247,0.15); }}
  .f-list {{
    margin-top: 6px; max-height: 240px; overflow-y: auto; padding: 6px 14px;
    background: #181818; border: 1px solid #262626; border-radius: 8px;
    scrollbar-width: thin; scrollbar-color: #333 transparent;
  }}
  .f-list .f-option:hover {{ background: #222; }}
  .f-list .f-option:has(input:disabled):hover {{ background: none; }}
  /* an option the search does not match (restrictOptions keeps its own inline display) */
  .f-list .f-option.f-nomatch {{ display: none !important; }}
  .f-empty {{ color: #777; font-size: 12px; padding: 6px 0; }}
  .f-chips {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .f-chips:not(:empty) {{ margin: 4px 0 2px; }}
  .p-chip {{
    display: inline-flex; align-items: center; gap: 4px; padding: 3px 4px 3px 10px;
    color: #fff; font-size: 12px; background: rgba(79,195,247,0.15);
    border: 1px solid #4fc3f7; border-radius: 999px;
  }}
  .p-chip button {{
    background: none; border: 0; padding: 0 4px; cursor: pointer;
    color: #9ad9f5; font-size: 14px; line-height: 1; font-family: sans-serif;
  }}
  .p-chip button:hover {{ color: #fff; }}
  .p-chip button:focus-visible {{ outline: 2px solid rgba(79,195,247,0.5); border-radius: 4px; }}
  .f-option input:checked {{
    border-color: #4fc3f7;
    background: #4fc3f7 url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 12'%3E%3Cpath d='M2.5 6.2l2.3 2.3 4.7-4.9' fill='none' stroke='%23111' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center / 12px no-repeat;
  }}
  .f-option input:focus-visible {{ outline: 2px solid rgba(79,195,247,0.5); outline-offset: 2px; }}
  /* Download, set apart from the filters as a card: a lighter background and a
     border (the id outranks .f-group's padding and divider line); its options
     hover a step lighter still, so the hover shows on the card */
  #download-group {{
    background: #181818; border: 1px solid #262626; border-radius: 8px;
    padding: 14px 16px; margin-top: 14px;
  }}
  /* Download title: a button that expands and collapses the card (collapsed
     to start), with a chevron that turns up while it is open */
  #download-toggle {{
    display: flex; align-items: center; justify-content: space-between; width: 100%;
    margin: 0; padding: 0; background: none; border: 0; cursor: pointer;
    text-align: left; font-family: sans-serif;
  }}
  #download-toggle:focus-visible {{ outline: 2px solid rgba(79,195,247,0.5); outline-offset: 2px; border-radius: 4px; }}
  .dl-chevron {{
    width: 12px; height: 12px; flex: none; transition: transform 0.15s;
    background: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'%3E%3Cpath d='M3 4.5l3 3 3-3' fill='none' stroke='%23888' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center no-repeat;
  }}
  #download-toggle:hover .dl-chevron {{ filter: brightness(1.6); }}
  #download-toggle[aria-expanded="true"] .dl-chevron {{ transform: rotate(180deg); }}
  #download-body {{ margin-top: 6px; }}
  #download-group .f-option:hover {{ background: #222; }}
  /* Download: each layer's file count, at the right end of its row */
  .f-count {{ float: right; color: #666; font-size: 12px; font-variant-numeric: tabular-nums; }}
  /* the image option, set a little apart from the layers above it */
  .f-image {{ margin-top: 8px; }}
  #download-btn {{
    width: 100%; margin-top: 12px; padding: 9px 12px; background: none;
    color: #4fc3f7; border: 1px solid #4fc3f7; border-radius: 6px; cursor: pointer;
    font-family: sans-serif; font-size: 13px; font-weight: 600;
    transition: background 0.15s, opacity 0.15s;
  }}
  #download-btn:hover:not(:disabled) {{ background: rgba(79,195,247,0.12); }}
  #download-btn:disabled {{ opacity: 0.35; cursor: not-allowed; }}
  #download-btn:focus-visible {{ outline: 2px solid rgba(79,195,247,0.5); outline-offset: 2px; }}
  /* detail card: header (layer dot, id, project), then each field in
     order - a section, or a label/value list for the short ones; spacing and
     muted grays set them apart, no lines or boxes */
  #detail-panel {{ display: none; padding: 16px 20px 32px; color: #bbb; font-size: 13px; }}
  .d-head {{ display: flex; align-items: center; gap: 10px; }}
  .d-dot {{ width: 8px; height: 8px; border-radius: 50%; flex: none; }}
  .d-name {{ color: #f2f2f2; font-size: 11px; font-weight: 600; line-height: 1.4; word-break: break-word; }}
  .d-sub {{ color: #777; font-size: 11px; margin: 2px 0 0 18px; }}
  .d-meta {{ display: grid; grid-template-columns: max-content 1fr; gap: 6px 16px; margin: 26px 0 0; font-size: 12px; line-height: 1.5; }}
  .d-meta dt {{ color: #777; }}
  .d-meta dd {{ margin: 0; color: #bbb; word-break: break-word; }}
  /* the state has no label, so it spans both columns of the .d-meta list */
  .d-meta .d-state {{ grid-column: 1 / -1; display: flex; align-items: center; gap: 6px; }}
  .d-state::before {{ content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }}
  .d-meta .d-prd {{ color: #66bb6a; }}
  .d-meta .d-hml {{ color: #777; }}
  .d-row {{ margin-top: 26px; }}
  .d-label {{
    color: #777; text-transform: uppercase; letter-spacing: 0.08em;
    font-size: 10px; font-weight: 600; margin-bottom: 8px;
  }}
  .d-value {{ color: #bbb; line-height: 1.6; word-break: break-word; }}
  .d-value p {{ margin: 0; }}
  .d-value p + p {{ margin-top: 8px; }}
  .d-kpi + .d-kpi {{ margin-top: 16px; }}
  .d-kpi-title {{ display: flex; gap: 10px; color: #dcc57a; font-weight: 500; margin-bottom: 4px; }}
  .d-kpi-n {{ flex: none; width: 12px; color: #666; font-variant-numeric: tabular-nums; }}
  .d-kpi p {{ margin-left: 22px; color: #999; font-size: 12px; line-height: 1.55; }}
  .d-kpi p + p {{ margin-top: 4px; }}
  .d-kpi-key {{ color: #666; margin-right: 6px; }}
  #counts-box, #updated-at, #repo-link {{
    position: fixed; top: 12px; z-index: 5; background: rgba(17,17,17,0.85);
    color: #ddd; font-family: sans-serif; font-size: 12px; padding: 10px 14px;
    border-radius: 6px; line-height: 1.6; font-variant-numeric: tabular-nums;
  }}
  #counts-box {{ left: 12px; }}
  /* the side panel takes the right 25%, so this sits inside the canvas edge */
  #updated-at {{ right: calc(25% + 12px); }}
  /* bottom-left, same box style as #updated-at - only rendered when REPO is set */
  #repo-link {{ left: 12px; top: auto; bottom: 12px; }}
  #repo-link a {{ color: #4fc3f7; text-decoration: none; }}
  #repo-link a:hover {{ text-decoration: underline; }}
  #counts-box b {{ color: #fff; }}
  /* a faded title over the counts, saying what they count */
  #counts-box .counts-title {{
    color: #666; font-size: 11px; font-weight: 700; margin-bottom: 4px;
  }}
  /* <pre> preserves JSON indentation - plain text would collapse whitespace */
  #detail-panel pre {{
    background: #0c0c0c; padding: 12px 14px; border-radius: 6px; margin: 0;
    font-family: Consolas, monospace; font-size: 11.5px; line-height: 1.55; color: #888;
    white-space: pre-wrap; word-break: break-word;
  }}
  /* the JSON colors, desaturated so a long sample does not take over the panel */
  #detail-panel .jk {{ color: #7fa7bd; }}
  #detail-panel .js {{ color: #93b48f; }}
  #detail-panel .jn {{ color: #c9b479; }}
  #detail-panel .jb {{ color: #c58f7b; }}
</style>
<div id="counts-box"></div>
<div id="updated-at">Updated at {updated_at}</div>
{repo_link}
<div id="graph-title">{title}</div>
<div id="empty-state">No results for this filter</div>
<div id="overview-hint">Overview &middot; zoom in or click a group to see its datasets</div>
<div id="side-panel">
  <div id="gammaar">
    <label for="client-select">Client</label>
    <select id="client-select">{client_options}</select>
  </div>
  <div id="mode-title"><span id="mode-text">Filters</span><button type="button" id="back-btn" hidden>&#8592; Back to filters</button></div>
  <div id="filter-sidebar">
    {status_group}
    {platform_group}
    {project_group}
    {download_group}
  </div>
  <div id="detail-panel"></div>
</div>
"""

FILTER_SCRIPT = """
<script>
(function () {
  var filterSidebar = document.getElementById('filter-sidebar');
  var detailPanel = document.getElementById('detail-panel');
  var modeText = document.getElementById('mode-text');
  var backBtn = document.getElementById('back-btn');
  var clientSelect = document.getElementById('client-select');
  var countsBox = document.getElementById('counts-box');
  var emptyState = document.getElementById('empty-state');
  var LAYER_LABELS = [["raw", "Raw"], ["silver", "Silver"], ["audit", "Audit"], ["gold", "Gold"], ["automation", "Automation"]];
  var OPTIONAL_LAYERS = ["audit", "automation"];
  var LAYER_COLORS = {"raw": "#ff7f50", "silver": "#4fc3f7", "audit": "#ab47bc", "gold": "#ffd54f", "automation": "#66bb6a"};

  // each node's own look, restored when the highlight is turned off
  var BASE_LOOK = {};
  nodes.get().forEach(function (n) { BASE_LOOK[n.id] = {color: n.color, opacity: n.opacity, font: n.font}; });
  // the nodes lit up by the last click (see highlight)
  var lit = [];
  // the box opened by a click on a Raw chip of the overview, drawn with its
  // border and name in the highlight color until the highlight is cleared
  var focusBox = null;

  function showFilters() {
    detailPanel.style.display = 'none';
    filterSidebar.style.display = 'block';
    modeText.textContent = 'Filters';
    backBtn.hidden = true;
    clearHighlight();
  }

  function showDetail(nodeId) {
    detailPanel.innerHTML = nodes.get(nodeId).detail;
    filterSidebar.style.display = 'none';
    detailPanel.style.display = 'block';
    modeText.textContent = 'Details';
    backBtn.hidden = false;
  }
  backBtn.addEventListener('click', showFilters);

  function checked(cls) {
    return Array.from(document.querySelectorAll('.' + cls + ':checked')).map(function (el) { return el.value; });
  }

  // "forward" follows e.from->e.to (descendants); "backward" follows
  // e.to->e.from (ancestors) - never flips direction mid-walk.
  function walk(startIds, poolSet, direction) {
    var seen = new Set(startIds);
    var queue = startIds.slice();
    while (queue.length > 0) {
      var current = queue.pop();
      edges.get().forEach(function (e) {
        if (direction === 'forward' && e.from === current && poolSet.has(e.to) && !seen.has(e.to)) {
          seen.add(e.to); queue.push(e.to);
        }
        if (direction === 'backward' && e.to === current && poolSet.has(e.from) && !seen.has(e.from)) {
          seen.add(e.from); queue.push(e.from);
        }
      });
    }
    return seen;
  }

  // the nodes a click lights up, among the visible ones: the clicked node and
  // its whole chain (HIGHLIGHT.chain - upstream and downstream walked apart, as
  // in computeVisible) or only the nodes one edge away
  function connectedNodes(nodeId) {
    var pool = new Set(nodes.getIds({filter: function (n) { return !n.hidden; }}));
    if (!HIGHLIGHT.chain) {
      return new Set([nodeId].concat(network.getConnectedNodes(nodeId)).filter(function (id) { return pool.has(id); }));
    }
    var chain = walk([nodeId], pool, 'forward');
    walk([nodeId], pool, 'backward').forEach(function (id) { chain.add(id); });
    return chain;
  }

  // lights up the clicked node and its connected nodes - full opacity, a
  // HIGHLIGHT.color border and glow - and the edges between them
  function highlight(nodeId) { lightUp(connectedNodes(nodeId)); }

  // lights up a set of nodes (the click on a node, or on an overview chip)
  function lightUp(on) {
    clearHighlight();
    lit = Array.from(on);
    nodes.update(lit.map(function (id) {
      var fill = BASE_LOOK[id].color;
      return {id: id, opacity: 1, font: {color: '#ffffff'}, borderWidth: 3, borderWidthSelected: 4,
              color: {background: fill, border: HIGHLIGHT.color,
                      highlight: {background: fill, border: HIGHLIGHT.color},
                      hover: {background: fill, border: HIGHLIGHT.color}},
              shadow: {enabled: true, color: HIGHLIGHT.color, size: 18, x: 0, y: 0}};
    }));
    edges.update(edges.get().map(function (e) {
      var inChain = on.has(e.from) && on.has(e.to);
      return {id: e.id, color: inChain ? HIGHLIGHT.color : '#555555', width: inChain ? 2 : 1};
    }));
  }

  // turns the highlight off: every lit node back to its own look (BASE_LOOK)
  // and every edge back to gray
  function clearHighlight() {
    focusBox = null;
    if (lit.length === 0) return;
    nodes.update(lit.map(function (id) {
      var base = BASE_LOOK[id];
      return {id: id, color: base.color, opacity: base.opacity, font: base.font,
              borderWidth: 1, borderWidthSelected: 2, shadow: false};
    }));
    edges.update(edges.getIds().map(function (id) { return {id: id, color: '#555555', width: 1}; }));
    lit = [];
  }

  // client+status restrict the universe (pool); platform/project mark the
  // "base" and expand to the full connected chain (forward+backward kept
  // separate - see walk() - to avoid crossing through a shared node, e.g.
  // RAW_VMware-Assets, into another project's chain).
  function computeVisible(client, envs, plats, projs) {
    var pool = nodes.getIds().filter(function (id) {
      var n = nodes.get(id);
      return n.client === client && (envs.length === 0 || envs.indexOf(n.env) !== -1);
    });
    if (plats.length === 0 && projs.length === 0) return new Set(pool);
    var poolSet = new Set(pool);
    var base = [];
    pool.forEach(function (id) {
      var n = nodes.get(id);
      if ((n.plat && plats.indexOf(n.plat) !== -1) || (n.proj && projs.indexOf(n.proj) !== -1)) base.push(id);
    });
    var visible = new Set(base);
    walk(base, poolSet, 'forward').forEach(function (id) { visible.add(id); });
    walk(base, poolSet, 'backward').forEach(function (id) { visible.add(id); });
    return visible;
  }

  function valuesOf(ids, field) {
    var values = new Set();
    ids.forEach(function (id) {
      var v = nodes.get(id)[field];
      if (v) values.add(v);
    });
    return values;
  }

  // an option with no node in the selected client does not exist there: it is
  // hidden when hideAbsent is set (Platforms/Projects), and only grayed out
  // and disabled otherwise (States keep both boxes on screen). An option that
  // exists in the client but has no node in "candidates" (filter cascade) is
  // grayed out and disabled.
  function restrictOptions(cls, field, candidates, clientIds, hideAbsent) {
    var inClient = valuesOf(clientIds, field);
    var available = valuesOf(candidates, field);
    document.querySelectorAll('.' + cls).forEach(function (el) {
      var label = el.closest('label');
      var exists = inClient.has(el.value);
      var ok = exists && available.has(el.value);
      // '' hands the display back to the CSS (a row)
      label.style.display = exists || !hideAbsent ? '' : 'none';
      label.style.opacity = ok ? '1' : '0.35';
      el.disabled = !ok;
      if (!ok) el.checked = false;
    });
  }

  function countByLayer(ids) {
    var counts = {};
    ids.forEach(function (id) {
      var layer = nodes.get(id).layer;
      counts[layer] = (counts[layer] || 0) + 1;
    });
    return counts;
  }

  function updateCounts(visible) {
    var counts = countByLayer(visible);
    // Audit and Automation only show when the selection has at least one of them; Raw, Silver and Gold always show
    countsBox.innerHTML = '<div class="counts-title">Nodes:</div>' + LAYER_LABELS.filter(function (pair) {
      return counts[pair[0]] || OPTIONAL_LAYERS.indexOf(pair[0]) < 0;
    }).map(function (pair) {
      var n = String(counts[pair[0]] || 0).padStart(2, '0');
      var dot = '<span style="display:inline-block;width:8px;height:8px;border-radius:50%;' +
        'background:' + LAYER_COLORS[pair[0]] + ';margin-right:6px;"></span>';
      return '<div>' + dot + '<b>' + n + '</b> ' + pair[1] + '</div>';
    }).join('');
  }

  // Download, shown once a project is checked: the YAML files of the nodes
  // on screen (the projects and their whole chain, as computeVisible draws
  // them - so Client and States count too), in the layers checked there.
  // Zipped in the page, each file at its path under Layers/ and with its text
  // as on disk, plus (Graph image) a PNG of the graph of those layers at the
  // zip root - no server, no network.
  var downloadGroup = document.getElementById('download-group');
  var downloadToggle = document.getElementById('download-toggle');
  var downloadBody = document.getElementById('download-body');
  var downloadBtn = document.getElementById('download-btn');

  // the card starts collapsed; its title expands and collapses the options
  downloadToggle.addEventListener('click', function () {
    var open = downloadToggle.getAttribute('aria-expanded') !== 'true';
    downloadToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    downloadBody.hidden = !open;
  });
  var imageBox = document.getElementById('download-image');
  var onScreen = new Set();  // the visible nodes, set by updateDownload
  var onScreenProjects = []; // the checked projects, set by updateDownload
  var downloadName = '';     // the zip's (and the image's) name, no extension

  function downloadFiles() {
    var layers = checked('f-dl');
    return Array.from(onScreen).map(function (id) { return nodes.get(id); })
      .filter(function (n) { return layers.indexOf(n.layer) !== -1; })
      .map(function (n) { return {path: n.file, text: n.yaml}; })
      .sort(function (a, b) { return a.path < b.path ? -1 : 1; });
  }

  function updateDownloadButton() {
    var count = downloadFiles().length;
    downloadBtn.textContent = 'Download .zip (' + count + (count === 1 ? ' file' : ' files') +
      (imageBox.checked && count > 0 ? ' + .png)' : ')');
    downloadBtn.disabled = count === 0;
  }

  // a layer with no node on screen is hidden, but keeps its checkbox as it was
  function updateDownload(visible, client, projs) {
    onScreen = visible;
    onScreenProjects = projs;
    downloadGroup.hidden = projs.length === 0;
    // client_project(s), accents dropped and any other run of symbols or
    // spaces as one "-" (e.g. "Tenant Management (CrowdStrike)" -> Tenant-Management-CrowdStrike)
    downloadName = [client].concat(projs).map(function (part) {
      return part.normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').replace(/[^\\w.-]+/g, '-').replace(/^-+|-+$/g, '');
    }).join('_');
    var counts = countByLayer(visible);
    document.querySelectorAll('.f-dl').forEach(function (el) {
      var label = el.closest('label');
      label.style.display = counts[el.value] ? 'block' : 'none';
      label.querySelector('.f-count').textContent = counts[el.value] || '';
    });
    updateDownloadButton();
  }

  var CRC_TABLE = Array.from({length: 256}, function (_, n) {
    var c = n;
    for (var k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1;
    return c >>> 0;
  });
  function crc32(bytes) {
    var crc = 0xFFFFFFFF;
    for (var i = 0; i < bytes.length; i++) crc = CRC_TABLE[(crc ^ bytes[i]) & 0xFF] ^ (crc >>> 8);
    return (crc ^ 0xFFFFFFFF) >>> 0;
  }

  // a plain zip (no compression - the files are small text, and a PNG is
  // compressed already): a local header and the bytes of each file (its
  // "bytes", or its "text" as UTF-8), then the central directory listing
  // them. Names are UTF-8 (flag bit 11), dated now.
  function buildZip(files) {
    var encoder = new TextEncoder();
    var now = new Date();
    var time = (now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1);
    var date = ((now.getFullYear() - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate();
    // fields: [size in bytes, value] pairs, little-endian
    function record(fields) {
      var size = fields.reduce(function (sum, f) { return sum + f[0]; }, 0);
      var view = new DataView(new ArrayBuffer(size));
      var pos = 0;
      fields.forEach(function (f) {
        if (f[0] === 2) view.setUint16(pos, f[1], true); else view.setUint32(pos, f[1], true);
        pos += f[0];
      });
      return new Uint8Array(view.buffer);
    }
    var body = [], directory = [], offset = 0, directorySize = 0;
    files.forEach(function (file) {
      var name = encoder.encode(file.path);
      var data = file.bytes || encoder.encode(file.text);
      // version 2.0, UTF-8 name, stored, time, date, crc, sizes, name length, no extra
      var shared = [[2, 20], [2, 0x0800], [2, 0], [2, time], [2, date], [4, crc32(data)],
                    [4, data.length], [4, data.length], [2, name.length], [2, 0]];
      var local = record([[4, 0x04034b50]].concat(shared));
      // + made by, no comment, disk 0, no attributes, where its local header is
      var entry = record([[4, 0x02014b50], [2, 20]].concat(shared, [[2, 0], [2, 0], [2, 0], [4, 0], [4, offset]]));
      body.push(local, name, data);
      directory.push(entry, name);
      offset += local.length + name.length + data.length;
      directorySize += entry.length + name.length;
    });
    var end = record([[4, 0x06054b50], [2, 0], [2, 0], [2, files.length], [2, files.length],
                      [4, directorySize], [4, offset], [2, 0]]);
    return new Blob(body.concat(directory, [end]), {type: 'application/zip'});
  }

  function saveFile(blob, filename) {
    var url = URL.createObjectURL(blob);
    var link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  // Graph image: the nodes on screen in the checked layers, laid out on their
  // own (compactLayout, as a filter would) and framed IMAGE.margin around their
  // boxes, under a header (title, client and projects), on the canvas
  // background color. Every node is drawn at full opacity, label included,
  // whatever its state (NON_PRD_OPACITY is left to the page). IMAGE.scale image pixels per graph unit - less when the
  // image would pass IMAGE.maxSide pixels a side or IMAGE.maxPixels in all
  // (browsers cap a canvas' size, and each pixel takes 4 bytes) - and at least
  // IMAGE.minWidth units wide, so the header fits.
  // vis-network only draws on its own canvas, so that canvas is resized to the
  // image, drawn and copied, then the page is put back as it was (visible
  // nodes, positions - dragged ones too - boxes and view), all in one go: the
  // browser never paints the image's layout on screen.
  var IMAGE = {scale: 2, margin: 40, header: 84, minWidth: 600, maxSide: 16384, maxPixels: 32e6};
  var capturing = false;  // a resize while true is the capture's, not the window's

  function graphImage(layers) {
    var keep = new Set(Array.from(onScreen).filter(function (id) {
      return layers.indexOf(nodes.get(id).layer) !== -1;
    }));
    var view = {position: network.getViewPosition(), scale: network.getScale()};
    var positions = network.getPositions(Array.from(onScreen));
    var spans = boxSpans;
    clearHighlight();
    network.unselectAll();
    var faded = Array.from(keep).filter(function (id) { return BASE_LOOK[id].opacity < 1; });
    nodes.update(faded.map(function (id) { return {id: id, opacity: 1, font: {color: '#ffffff'}}; }));
    setShown(keep);
    compactLayout(keep);

    var rects = boxRects();
    var left = Math.min.apply(null, rects.map(function (r) { return r.left; })) - IMAGE.margin;
    var right = Math.max.apply(null, rects.map(function (r) { return r.right; })) + IMAGE.margin;
    var top = Math.min.apply(null, rects.map(function (r) { return r.top; })) - IMAGE.margin;
    var bottom = Math.max.apply(null, rects.map(function (r) { return r.bottom; })) + IMAGE.margin;
    var grow = Math.max(0, IMAGE.minWidth - (right - left)) / 2;
    left -= grow;
    right += grow;
    var width = right - left, height = IMAGE.header + bottom - top;
    var k = Math.min(IMAGE.scale, IMAGE.maxSide / width, IMAGE.maxSide / height,
                     Math.sqrt(IMAGE.maxPixels / (width * height)));
    // vis-network draws devicePixelRatio canvas pixels per CSS pixel
    var ratio = window.devicePixelRatio || 1;
    var graph = document.querySelector('#mynetwork canvas');
    // its frame leaves the page flow while image-sized: #mynetwork is a flex
    // item (Bootstrap's .card-body) that grows to fit its content - the
    // canvas' pixel size included - and would keep the larger size after
    var frame = graph.parentElement;
    var framePosition = frame.style.position;
    var frameSize = [frame.clientWidth, frame.clientHeight];
    frame.style.position = 'absolute';
    capturing = true;
    network.setSize(Math.round(width * k / ratio) + 'px', Math.round((bottom - top) * k / ratio) + 'px');
    network.moveTo({position: {x: (left + right) / 2, y: (top + bottom) / 2}, scale: k / ratio, animation: false});
    network.redraw();

    var header = Math.round(IMAGE.header * k);
    var image = document.createElement('canvas');
    image.width = graph.width;
    image.height = header + graph.height;
    var ctx = image.getContext('2d');
    ctx.fillStyle = getComputedStyle(document.getElementById('mynetwork')).backgroundColor;
    ctx.fillRect(0, 0, image.width, image.height);
    ctx.drawImage(graph, 0, header);
    // the title as #graph-title draws it, the client and projects under it
    var maxText = image.width - 2 * IMAGE.margin * k;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = '#ffffff';
    ctx.font = 'bold ' + 18 * k + 'px sans-serif';
    ctx.letterSpacing = 0.18 * 18 * k + 'px';  // left out where unsupported
    ctx.fillText(document.getElementById('graph-title').textContent, image.width / 2, 34 * k, maxText);
    ctx.letterSpacing = '0px';
    ctx.fillStyle = '#888888';
    ctx.font = 13 * k + 'px sans-serif';
    ctx.fillText(clientSelect.options[clientSelect.selectedIndex].text + '  \\u00b7  ' + onScreenProjects.join(', '),
                 image.width / 2, 62 * k, maxText);

    // back to its exact size while still out of the flow, so nothing larger
    // than the page gives it ever enters the flow, then to 100% again
    network.setSize(frameSize[0] + 'px', frameSize[1] + 'px');
    frame.style.position = framePosition;
    network.setSize('100%', '100%');
    nodes.update(faded.map(function (id) { return {id: id, opacity: BASE_LOOK[id].opacity, font: BASE_LOOK[id].font}; }));
    setShown(onScreen);
    nodes.update(Object.keys(positions).map(function (id) { return {id: id, x: positions[id].x, y: positions[id].y}; }));
    boxSpans = spans;
    network.moveTo({position: view.position, scale: view.scale, animation: false});
    network.redraw();
    capturing = false;
    return image;
  }

  // the image (when checked) goes first in the zip, at its root
  downloadBtn.addEventListener('click', function () {
    var files = downloadFiles();
    var name = downloadName;
    if (!imageBox.checked) return saveFile(buildZip(files), name + '.zip');
    graphImage(checked('f-dl')).toBlob(function (png) {
      (png ? png.arrayBuffer() : Promise.resolve(null)).then(function (buffer) {
        if (buffer) files.unshift({path: name + '.png', bytes: new Uint8Array(buffer)});
        saveFile(buildZip(files), name + '.zip');
      });
    }, 'image/png');
  });
  // the layers are a chain, in column order: checking one checks every layer
  // before it, and unchecking one unchecks every layer after it - so a layer
  // is never checked without the ones before it
  var layerBoxes = Array.from(document.querySelectorAll('.f-dl'));
  layerBoxes.forEach(function (el, i) {
    el.addEventListener('change', function () {
      layerBoxes.forEach(function (other, j) {
        if (el.checked && j < i) other.checked = true;
        if (!el.checked && j > i) other.checked = false;
      });
      updateDownloadButton();
    });
  });
  imageBox.addEventListener('change', updateDownloadButton);

  // space a box takes around its nodes: from the first node's center up to
  // the box top, and from the last node's center down to the box bottom (the
  // node label hangs NODE_LABEL below the dot, in vis-network's default
  // NODE_FONT). BOX_STEP goes from the last node of a box to the first node
  // of the box below it.
  var NODE_FONT = '14px arial';
  var BOX_FONT = 'bold 16px arial';
  var NODE_LABEL = 20;
  var BOX_TOP = LAYOUT.nodeSize + LAYOUT.boxPadding + LAYOUT.boxLabelHeight;
  var BOX_BOTTOM = LAYOUT.nodeSize + NODE_LABEL + LAYOUT.boxPadding;
  var BOX_STEP = BOX_BOTTOM + LAYOUT.boxGap + BOX_TOP;

  var measure = document.createElement('canvas').getContext('2d');
  function textWidth(text, font) {
    measure.font = font;
    return measure.measureText(text).width;
  }

  // how far a node reaches to each side: half its label (measured once per
  // node) or its dot, whichever is wider
  var halfWidths = {};
  function halfWidth(id) {
    if (!(id in halfWidths)) {
      halfWidths[id] = Math.max(LAYOUT.nodeSize, textWidth(nodes.get(id).label, NODE_FONT) / 2);
    }
    return halfWidths[id];
  }

  // a named box takes the color of its first layer (PIPELINES: silver's)
  var BOX_COLORS = {};
  LAYOUT.order.forEach(function (layer) {
    var name = LAYOUT.boxNames[layer];
    if (name && !BOX_COLORS[name]) BOX_COLORS[name] = LAYER_COLORS[layer];
  });

  // the box a node is drawn in: its layer's LAYOUT.boxNames entry (shared by
  // every layer with that name), or, for a layer left out, its platform's.
  // The name is shown in uppercase.
  function boxOf(n) {
    var name = LAYOUT.boxNames[n.layer];
    if (name) return {key: name, name: name.toUpperCase(), color: BOX_COLORS[name]};
    return {key: n.layer + '/' + (n.plat || ''), name: (n.plat || 'outros').toUpperCase(), color: LAYER_COLORS[n.layer]};
  }

  // left/right edges of a box around the nodes ids (xOf: a node's x), wide
  // enough for the node labels and the box name
  function boxEdges(ids, xOf, name) {
    var left = Infinity, right = -Infinity;
    ids.forEach(function (id) {
      left = Math.min(left, xOf(id) - halfWidth(id));
      right = Math.max(right, xOf(id) + halfWidth(id));
    });
    left -= LAYOUT.boxPadding;
    return {left: left,
            right: Math.max(right + LAYOUT.boxPadding, left + textWidth(name, BOX_FONT) + 2 * LAYOUT.boxPadding)};
  }

  // left/right edges a box is stretched to, per box key, set by the last
  // compactLayout (see layoutByPlatform) - a box is never narrower than its
  // nodes, only wider
  var boxSpans = {};

  // the rectangle of each box around its visible nodes (boxOf), from the
  // live positions (getPositions), so a dragged node stretches its box
  // along.
  function boxRects() {
    var boxes = {};
    nodes.get({filter: function (n) { return !n.hidden; }}).forEach(function (n) {
      var box = boxOf(n);
      (boxes[box.key] = boxes[box.key] || {name: box.name, color: box.color, ids: []}).ids.push(n.id);
    });
    return Object.keys(boxes).map(function (key) {
      var box = boxes[key];
      var positions = network.getPositions(box.ids);
      var edges = boxEdges(box.ids, function (id) { return positions[id].x; }, box.name);
      var span = boxSpans[key] || edges;
      var top = Infinity, bottom = -Infinity;
      box.ids.forEach(function (id) {
        top = Math.min(top, positions[id].y);
        bottom = Math.max(bottom, positions[id].y);
      });
      return {key: key, name: box.name, color: box.color, ids: box.ids,
              left: Math.min(edges.left, span.left), right: Math.max(edges.right, span.right),
              top: top - BOX_TOP, bottom: bottom + BOX_BOTTOM};
    });
  }

  // frames every box - fit() frames node positions only, so box edges,
  // names and long labels got clipped - inside the part of the canvas left
  // free, FIT_MARGIN px from its edges: below the lowest of counts-box/
  // graph-title/updated-at, above repo-link and the page bottom (the canvas
  // runs past it, under the card padding). Never zooms in past 1, as fit()
  // does not either.
  var FIT_MARGIN = 24;
  // the zoom of the last fitBoxes
  var fitScale = 1;
  function fitBoxes() {
    var scale = frameRects(boxRects());
    if (scale) fitScale = scale;
  }

  // the zoom the overview is laid out for, full size: the framing zoom when
  // the page opens already in the overview (a large graph), or the zoom where
  // the overview starts when the framing zoom is above it (a filter down to a
  // few nodes) - so the overview always appears full size and centered the
  // moment it comes in. The zoom-out limit is a fraction of it.
  function overviewBase() {
    return LAYOUT.overviewScale > 0 ? Math.min(fitScale, LAYOUT.overviewScale) : fitScale;
  }

  // zoomed out past the framing zoom, the view stays centered on the boxes -
  // the wheel zooms around the pointer, which would otherwise push them aside
  // at every step - and it stops at LAYOUT.zoomOutLimit of overviewBase, so
  // the graph never shrinks out of sight
  network.on('zoom', function (params) {
    if (params.scale >= fitScale) return;
    var min = LAYOUT.zoomOutLimit > 0 ? overviewBase() * LAYOUT.zoomOutLimit : 0;
    frameRects(boxRects(), null, Math.max(params.scale, min));
  });

  // frames the rects as fitBoxes describes; minScale (optional) zooms in at
  // least that far even when the rects then run past the canvas - centered on
  // them - as a click in the overview needs to reach the nodes; exact
  // (optional) centers them at that zoom, at once, with no animation
  function frameRects(rects, minScale, exact) {
    if (rects.length === 0) return;
    var left = Math.min.apply(null, rects.map(function (r) { return r.left; }));
    var right = Math.max.apply(null, rects.map(function (r) { return r.right; }));
    var top = Math.min.apply(null, rects.map(function (r) { return r.top; }));
    var bottom = Math.max.apply(null, rects.map(function (r) { return r.bottom; }));
    var free = freeArea();
    var marginTop = free.top;
    var marginBottom = document.querySelector('#mynetwork canvas').getBoundingClientRect().height - free.bottom;
    var scale = Math.min(1, (free.right - free.left) / (right - left), (free.bottom - free.top) / (bottom - top));
    if (minScale) scale = Math.max(scale, Math.min(1, minScale));
    if (exact) scale = exact;
    // moveTo centers "position" on the canvas - shifted so the boxes center
    // on the free part instead
    network.moveTo({position: {x: (left + right) / 2, y: (top + bottom) / 2 - (marginTop - marginBottom) / 2 / scale},
                    scale: scale, animation: exact ? false : {duration: 300, easingFunction: 'easeInOutQuad'}});
    return scale;
  }

  // the blocks of one stack into shelves, top to bottom: the stack is as
  // wide as its widest block, and each block goes on the first shelf with
  // room left for it, or on a new shelf below - small platforms sit side by
  // side under a wide one instead of leaving the space next to them empty.
  // A shelf is as tall as its tallest block.
  function shelve(blocks) {
    var width = Math.max.apply(null, blocks.map(function (b) { return b.subcolumns; }));
    var shelves = [];
    blocks.forEach(function (block) {
      var shelf = shelves.find(function (s) { return s.used + block.subcolumns <= width; });
      if (!shelf) shelves.push(shelf = {items: [], used: 0, height: 0});
      shelf.items.push({block: block, column: shelf.used});
      shelf.used += block.subcolumns;
      shelf.height = Math.max(shelf.height, block.height);
    });
    var height = shelves.reduce(function (sum, s) { return sum + s.height; }, 0) + (shelves.length - 1) * BOX_STEP;
    return {width: width, height: height, shelves: shelves};
  }

  // blocks (in order) into stacks: first the fewest stacks that fit the
  // LAYOUT.maxRows rows of a plain column, then the lowest height limit that
  // still keeps that many stacks, so they come out even (binary search - the
  // limit it lands on always keeps that many stacks or fewer)
  function stackBlocks(blocks) {
    function split(limit) {
      var stacks = [];
      blocks.forEach(function (block) {
        var last = stacks[stacks.length - 1];
        if (last && shelve(last.concat([block])).height <= limit) last.push(block);
        else stacks.push([block]);
      });
      return stacks;
    }
    var high = (LAYOUT.maxRows - 1) * LAYOUT.rowHeight;
    var count = split(high).length;
    var low = 0;
    while (low < high) {
      var mid = Math.floor((low + high) / 2);
      if (split(mid).length <= count) high = mid; else low = mid + 1;
    }
    return split(high);
  }

  // layer with a box name: one column, split into balanced sub-columns past
  // LAYOUT.maxRows nodes, filled top to bottom one after the other (so
  // project grouping reads in order). Returns the extra width taken past the
  // layer's own column.
  function layoutPlain(ids, x0, placed) {
    var subcolumns = Math.max(1, Math.ceil(ids.length / LAYOUT.maxRows));
    var perColumn = Math.ceil(ids.length / subcolumns);
    ids.forEach(function (id, i) {
      placed.push({id: id,
                   x: x0 + Math.floor(i / perColumn) * LAYOUT.subcolumnWidth,
                   y: (i % perColumn) * LAYOUT.rowHeight});
    });
    return (subcolumns - 1) * LAYOUT.subcolumnWidth;
  }

  // layer without a box name: one block per platform, in "row" order, a
  // block with more than LAYOUT.maxRows nodes split into its own balanced
  // sub-columns. Blocks go in stacks (see stackBlocks), each stack to the
  // right of the previous one, and on shelves inside a stack (see shelve).
  // Every box of a stack is stretched to the stack's outer edges - those of
  // its widest box - and the boxes of a shelf split that width
  // LAYOUT.boxGap apart (pushed to spans). Returns the extra width taken
  // past the layer's own column, as layoutPlain does.
  function layoutByPlatform(ids, x0, placed, spans) {
    var blocks = [];
    var byPlat = {};
    ids.forEach(function (id) {
      var plat = nodes.get(id).plat || '';
      if (!byPlat[plat]) blocks.push(byPlat[plat] = []);
      byPlat[plat].push(id);
    });
    blocks = blocks.map(function (members) {
      var subcolumns = Math.ceil(members.length / LAYOUT.maxRows);
      var perColumn = Math.ceil(members.length / subcolumns);
      var box = boxOf(nodes.get(members[0]));
      return {ids: members, key: box.key, name: box.name, subcolumns: subcolumns,
              perColumn: perColumn, height: (perColumn - 1) * LAYOUT.rowHeight};
    });
    var x = x0;
    stackBlocks(blocks).forEach(function (stack) {
      var shelved = shelve(stack);
      var xs = {};
      // first node at y 0, as in layoutPlain, so every box top lines up
      var y = 0;
      shelved.shelves.forEach(function (shelf) {
        shelf.items.forEach(function (item) {
          item.block.ids.forEach(function (id, i) {
            xs[id] = x + (item.column + Math.floor(i / item.block.perColumn)) * LAYOUT.subcolumnWidth;
            placed.push({id: id, x: xs[id], y: y + (i % item.block.perColumn) * LAYOUT.rowHeight});
          });
        });
        y += shelf.height + BOX_STEP;
      });
      var edges = stack.map(function (block) {
        return boxEdges(block.ids, function (id) { return xs[id]; }, block.name);
      });
      var stackLeft = Math.min.apply(null, edges.map(function (e) { return e.left; }));
      var stackRight = Math.max.apply(null, edges.map(function (e) { return e.right; }));
      // two boxes side by side part halfway between their facing sub-columns
      function between(column) { return x + (column - 0.5) * LAYOUT.subcolumnWidth; }
      shelved.shelves.forEach(function (shelf) {
        shelf.items.forEach(function (item, i) {
          var next = shelf.items[i + 1];
          spans.push({key: item.block.key,
                      left: i === 0 ? stackLeft : between(item.column) + LAYOUT.boxGap / 2,
                      right: next ? between(next.column) - LAYOUT.boxGap / 2 : stackRight});
        });
      });
      x += shelved.width * LAYOUT.subcolumnWidth + LAYOUT.boxGap;
    });
    return x - x0 - LAYOUT.subcolumnWidth - LAYOUT.boxGap;
  }

  // reflow X/Y for visible nodes only (removes gaps left by hidden nodes) -
  // groups by layer and sorts by the original "row", not the current y
  // (which a previous pass may have already compacted). Each layer is laid
  // out by layoutPlain or layoutByPlatform, and every layer to its right
  // shifts by the extra width it takes. A box never runs into the box on its
  // left: when it would start less than LAYOUT.boxGap away, its layer (and
  // every layer after it, and its box spans) moves right.
  function compactLayout(visible) {
    var byLayer = {};
    visible.forEach(function (id) {
      var n = nodes.get(id);
      (byLayer[n.layer] = byLayer[n.layer] || []).push(id);
    });
    var updates = [];
    var shift = 0;
    var prev = null;  // the box on the left: {key, right edge of its nodes}
    boxSpans = {};
    LAYOUT.order.forEach(function (layer) {
      var ids = byLayer[layer] || [];
      if (ids.length === 0) return;
      ids.sort(function (a, b) { return nodes.get(a).row - nodes.get(b).row; });
      var x0 = LAYOUT.column[layer] * LAYOUT.colWidth + shift;
      var placed = [];
      var spans = [];
      shift += LAYOUT.boxNames[layer] ? layoutPlain(ids, x0, placed) : layoutByPlatform(ids, x0, placed, spans);
      var key = LAYOUT.boxNames[layer] || layer;
      var left = Infinity, right = -Infinity;
      placed.forEach(function (p) {
        left = Math.min(left, p.x - halfWidth(p.id));
        right = Math.max(right, p.x + halfWidth(p.id));
      });
      if (prev && prev.key !== key) {
        var push = Math.max(0, prev.right + 2 * LAYOUT.boxPadding + LAYOUT.boxGap - left);
        placed.forEach(function (p) { p.x += push; });
        spans.forEach(function (s) { s.left += push; s.right += push; });
        shift += push;
        right += push;
      }
      prev = {key: key, right: prev && prev.key === key ? Math.max(prev.right, right) : right};
      spans.forEach(function (s) { boxSpans[s.key] = s; });
      updates = updates.concat(placed);
    });
    nodes.update(updates);
  }

  // shows only the nodes in "shown", and the edges between two of them
  function setShown(shown) {
    nodes.update(nodes.getIds().map(function (id) { return {id: id, hidden: !shown.has(id)}; }));
    edges.update(edges.get().map(function (e) {
      return {id: e.id, hidden: !(shown.has(e.from) && shown.has(e.to))};
    }));
  }

  // States, Platforms and Projects: each search box opens the scrollable list
  // of its category's checkboxes, typing narrows it (accents and case
  // ignored), Escape or a click outside closes it; the checked options stay
  // above the box as chips, whose x unchecks the option
  var searchGroups = Array.from(document.querySelectorAll('.f-search'));

  function fold(text) {
    return text.normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase();
  }

  // the options the search matches, among the ones the client has (restrictOptions hides the others)
  function filterOptions(group) {
    var query = fold(group.querySelector('.f-search-box').value.trim());
    var shown = 0;
    group.querySelectorAll('.f-list .f-option').forEach(function (label) {
      var match = !query || fold(label.textContent).indexOf(query) !== -1;
      label.classList.toggle('f-nomatch', !match);
      if (match && label.style.display !== 'none') shown++;
    });
    group.querySelector('.f-empty').hidden = shown > 0;
  }

  function openOptions(group, open) {
    group.querySelector('.f-list').hidden = !open;
    group.querySelector('.f-search-box').setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open) filterOptions(group);
  }

  // a chip shows the option's text (a state's text differs from its value)
  function renderChips(group) {
    var chips = group.querySelector('.f-chips');
    chips.innerHTML = '';
    group.querySelectorAll('.f-list input:checked').forEach(function (el) {
      var text = el.closest('label').textContent.trim();
      var chip = document.createElement('span');
      chip.className = 'p-chip';
      chip.textContent = text;
      var remove = document.createElement('button');
      remove.type = 'button';
      remove.textContent = '\\u00d7';
      remove.setAttribute('aria-label', 'Remove ' + text);
      remove.addEventListener('click', function () {
        el.checked = false;
        el.dispatchEvent(new Event('change'));
      });
      chip.appendChild(remove);
      chips.appendChild(chip);
    });
  }

  searchGroups.forEach(function (group) {
    var box = group.querySelector('.f-search-box');
    var combo = group.querySelector('.f-combo');
    ['focus', 'click', 'input'].forEach(function (type) {
      box.addEventListener(type, function () { openOptions(group, true); });
    });
    box.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { openOptions(group, false); box.blur(); }
    });
    document.addEventListener('click', function (e) {
      if (!combo.contains(e.target)) openOptions(group, false);
    });
  });

  function applyFilter() {
    // a lit chain would stay lit on nodes the new filter hides
    clearHighlight();
    var client = clientSelect.value;
    var clientIds = computeVisible(client, [], [], []);
    restrictOptions('f-env', 'env', clientIds, clientIds, false);
    var envs = checked('f-env');
    restrictOptions('f-plat', 'plat', computeVisible(client, envs, [], []), clientIds, true);
    var plats = checked('f-plat');
    restrictOptions('f-proj', 'proj', computeVisible(client, envs, plats, []), clientIds, true);
    var projs = checked('f-proj');
    // restrictOptions may have unchecked, disabled or hidden options
    searchGroups.forEach(function (group) {
      renderChips(group);
      if (!group.querySelector('.f-list').hidden) filterOptions(group);
    });

    var visible = computeVisible(client, envs, plats, projs);
    setShown(visible);
    compactLayout(visible);
    updateCounts(visible);
    updateDownload(visible, client, projs);
    emptyState.style.display = visible.size === 0 ? 'block' : 'none';
    fitBoxes();
  }
  document.querySelectorAll('.f-plat, .f-proj, .f-env').forEach(function (el) {
    el.addEventListener('change', applyFilter);
  });
  clientSelect.addEventListener('change', applyFilter);
  // the network was created before the side panel existed, at the full page
  // width - its canvas only catches up on its own later, rescaling the view
  // fitBoxes set, so it is resized to the current layout first
  network.setSize('100%', '100%');
  applyFilter();
  // on a later resize (window resized, devtools opened) vis-network rescales
  // the view on its own, which can push boxes past the edge - framed again
  // instead, deferred since vis restores its own view right after the event.
  // The Graph image capture resizes it too, and puts the view back itself.
  network.on('resize', function () { if (!capturing) setTimeout(fitBoxes, 0); });

  // click on a node: light it up with its connected nodes and show the details;
  // click on empty space goes back to filters (showFilters() turns the highlight off)
  network.on('click', function (params) {
    // in the overview the nodes are covered by the summary: a click on a chip
    // or a box zooms in instead, far enough for the nodes to come back
    if (inOverview()) {
      var hit = boxAt(params.pointer.canvas);
      if (!hit) { showFilters(); return; }
      frameRects([hit.target], LAYOUT.overviewScale * 1.15);
      if (hit.light) lightUp(new Set(hit.light));
      if (hit.focus) focusBox = hit.focus;
      return;
    }
    if (params.nodes.length > 0) {
      highlight(params.nodes[0]);
      showDetail(params.nodes[0]);
    } else {
      showFilters();
    }
  });

  // the boxes (boxRects), drawn under nodes and edges
  network.on('beforeDrawing', function (ctx) {
    ctx.save();
    ctx.font = BOX_FONT;
    ctx.textBaseline = 'middle';
    ctx.lineWidth = 1.5;
    boxRects().forEach(function (box) {
      ctx.beginPath();
      ctx.roundRect(box.left, box.top, box.right - box.left, box.bottom - box.top, 8);
      ctx.fillStyle = box.color;
      ctx.strokeStyle = box.color;
      ctx.globalAlpha = 0.06;
      ctx.fill();
      ctx.globalAlpha = 0.6;
      ctx.stroke();
      ctx.globalAlpha = 1;
      ctx.fillText(box.name, box.left + LAYOUT.boxPadding, box.top + (LAYOUT.boxPadding + LAYOUT.boxLabelHeight) / 2);
    });
    ctx.restore();
  });

  // ---------------------------------------------------------------- Overview
  // Past LAYOUT.overviewScale the node labels no longer read, so the canvas is
  // painted over after vis-network draws it with the summary described at
  // CHIP_BY below. The nodes stay where they are underneath - the filters, the
  // counts and the Download keep working on them - and the Graph image is
  // always taken without it.
  var overviewHint = document.getElementById('overview-hint');
  var overviewShown = false;
  var background = null;

  function inOverview() {
    return LAYOUT.overviewScale > 0 && !capturing && network.getScale() < LAYOUT.overviewScale;
  }

  // the click targets of the last overview drawn: an area of the canvas, the
  // rect a click there zooms into, and the nodes it lights or the box it
  // focuses - the chips come first, so a click on one wins over its layer box
  var overviewTargets = [];

  // the target under a canvas point, if any
  function boxAt(point) {
    return overviewTargets.find(function (t) {
      return point.x >= t.left && point.x <= t.right && point.y >= t.top && point.y <= t.bottom;
    });
  }

  // text sized in screen pixels whatever the zoom, shrunk to fit maxWidth
  // (canvas units), and left out when it would end up too small to read
  function screenText(ctx, text, x, y, px, weight, color, maxWidth) {
    var scale = network.getScale();
    var size = px / scale;
    ctx.font = weight + ' ' + size + 'px arial';
    var width = ctx.measureText(text).width;
    if (width > maxWidth) {
      size *= maxWidth / width;
      ctx.font = weight + ' ' + size + 'px arial';
    }
    if (size * scale < 7) return;
    ctx.fillStyle = color;
    ctx.fillText(text, x, y);
  }

  // a rounded rectangle, opaque (so the merged lines stop at its edge), tinted
  // with color and outlined in it - or in the highlight color when hot
  function drawFrame(ctx, left, top, width, height, color, hot, tint, radius) {
    var scale = network.getScale();
    ctx.beginPath();
    ctx.roundRect(left, top, width, height, radius);
    ctx.globalAlpha = 1;
    ctx.fillStyle = background;
    ctx.fill();
    ctx.globalAlpha = tint;
    ctx.fillStyle = color;
    ctx.fill();
    ctx.globalAlpha = hot ? 1 : 0.6;
    ctx.strokeStyle = hot ? HIGHLIGHT.color : color;
    ctx.lineWidth = (hot ? 2.5 : 1.5) / scale;
    ctx.stroke();
    ctx.globalAlpha = 1;
  }

  // the rect around some nodes as the boxes are drawn in the detailed view -
  // what a click on their chip or layer box zooms into
  function nodesRect(ids) {
    var positions = network.getPositions(ids);
    var rect = {left: Infinity, right: -Infinity, top: Infinity, bottom: -Infinity};
    ids.forEach(function (id) {
      var p = positions[id];
      rect.left = Math.min(rect.left, p.x - halfWidth(id) - LAYOUT.boxPadding);
      rect.right = Math.max(rect.right, p.x + halfWidth(id) + LAYOUT.boxPadding);
      rect.top = Math.min(rect.top, p.y - BOX_TOP);
      rect.bottom = Math.max(rect.bottom, p.y + BOX_BOTTOM);
    });
    return rect;
  }

  // the part of the canvas left free by the boxes over it (counts, title,
  // updated at, repo link), FIT_MARGIN in - in pixels from the canvas corner
  function freeArea() {
    var canvas = document.querySelector('#mynetwork canvas').getBoundingClientRect();
    var top = Math.max.apply(null, [canvas.top].concat(['counts-box', 'graph-title', 'updated-at'].map(function (id) {
      return document.getElementById(id).getBoundingClientRect().bottom;
    })));
    var repoLink = document.getElementById('repo-link');
    var bottom = Math.min(canvas.bottom, window.innerHeight, repoLink ? repoLink.getBoundingClientRect().top : Infinity);
    return {left: FIT_MARGIN, right: canvas.width - FIT_MARGIN,
            top: top - canvas.top + FIT_MARGIN, bottom: bottom - canvas.top - FIT_MARGIN};
  }

  // The overview has a layout of its own: one box per layer, in column order,
  // side by side and centered where the detailed boxes are, titled with the
  // layer. Each box holds one chip per value of the CHIP_BY node field (Raw
  // per platform, every other layer per project), with its count and its
  // share of the layer, both zero-padded to the widest of the box and lined
  // up in columns, the largest first. Sized in screen pixels for
  // overviewBase, it grows and shrinks with the zoom, and shrinks as a whole
  // when it would not fit the canvas. A layer of OVERVIEW_INTO is counted
  // inside another (Audit is Silver data, so its nodes join the Silver chips),
  // Gold counts its indicators (KPIs) instead of its nodes, and the chips of
  // LIST_NAMES list, under the project, the readable name of each node.
  var CHIP_BY = {raw: 'plat'};
  var LIST_NAMES = {automation: true};
  var OVERVIEW_INTO = {audit: 'silver'};
  function weightOf(n) { return n.layer === 'gold' ? (n.kpis || 0) : 1; }
  // sizes in screen pixels: chip height, gap between two chips, padding inside
  // chips and boxes, room for the box title, gaps between the chip columns,
  // gap between two layer boxes, and each listed name's line and the space
  // under the last one
  var OV = {height: 26, gap: 8, padding: 12, title: 34, nameGap: 18, shareGap: 10, layerGap: 60, line: 17, linePad: 6};

  function overviewGroups(litSet) {
    var byLayer = {};
    nodes.get({filter: function (n) { return !n.hidden; }}).forEach(function (n) {
      var layer = OVERVIEW_INTO[n.layer] || n.layer;
      (byLayer[layer] = byLayer[layer] || []).push(n);
    });
    return LAYOUT.order.filter(function (layer) { return byLayer[layer]; }).map(function (layer) {
      var members = byLayer[layer];
      var g = {layer: layer, color: LAYER_COLORS[layer], ids: members.map(function (n) { return n.id; })};
      g.hot = g.ids.some(function (id) { return litSet.has(id); });
      g.total = members.reduce(function (sum, n) { return sum + weightOf(n); }, 0);
      var field = CHIP_BY[layer] || 'proj';
      var chips = {};
      members.forEach(function (n) {
        var value = n[field] || 'outros';
        var chip = chips[value] = chips[value] || {name: layer === 'raw' ? value.toUpperCase() : value, value: value,
                                                   ids: [], total: 0, lines: []};
        chip.ids.push(n.id);
        if (LIST_NAMES[layer]) chip.lines.push(n.short || n.label);
        chip.total += weightOf(n);
      });
      g.chips = Object.keys(chips).map(function (key) { return chips[key]; });
      g.chips.sort(function (a, b) { return b.total - a.total || a.name.localeCompare(b.name); });
      g.chips.forEach(function (c) {
        var share = g.total ? 100 * c.total / g.total : 0;
        c.count = String(c.total);
        c.share = share < 1 ? '<1' : String(Math.round(share));
        c.hot = c.ids.some(function (id) { return litSet.has(id); });
        c.lines.sort(function (a, b) { return a.localeCompare(b); });
      });
      // counts and shares zero-padded to the widest of the box (58 and 4 read
      // 58 and 04), so every chip shows the same number of digits
      ['count', 'share'].forEach(function (field) {
        var digits = Math.max.apply(null, g.chips.map(function (c) { return c[field].length; }));
        g.chips.forEach(function (c) { if (c[field] !== '<1') c[field] = c[field].padStart(digits, '0'); });
      });
      g.chips.forEach(function (c) { c.share += '%'; });
      return g;
    });
  }

  function drawOverview(ctx) {
    var scale = network.getScale();
    var frame = document.querySelector('#mynetwork canvas');
    var from = network.DOMtoCanvas({x: 0, y: 0});
    var to = network.DOMtoCanvas({x: frame.clientWidth, y: frame.clientHeight});
    background = background || getComputedStyle(document.getElementById('mynetwork')).backgroundColor;
    var groups = overviewGroups(new Set(lit));
    if (groups.length === 0) return;

    // sizes in screen pixels, measured at the drawing fonts
    function measure(text, px, weight) { ctx.font = weight + ' ' + px + 'px arial'; return ctx.measureText(text).width; }
    var free = freeArea();
    var availableHeight = free.bottom - free.top;
    groups.forEach(function (g) {
      var title = measure(g.layer.toUpperCase(), 15, 'bold');
      function widest(field) { return Math.max.apply(null, g.chips.map(function (c) { return measure(c[field], 12, 'bold'); })); }
      g.nameWidth = widest('name');
      g.countWidth = widest('count');
      g.shareWidth = widest('share');
      g.chipWidth = g.nameWidth + OV.nameGap + g.countWidth + OV.shareGap + g.shareWidth + 2 * OV.padding;
      // a chip that lists names grows to hold them, below its own row
      var lineWidth = 0;
      g.chips.forEach(function (c) {
        c.h = OV.height + (c.lines.length ? c.lines.length * OV.line + OV.linePad : 0);
        c.lines.forEach(function (line) { lineWidth = Math.max(lineWidth, measure('• ' + line, 11, 'normal')); });
      });
      g.chipWidth = Math.max(g.chipWidth, lineWidth + 2 * OV.padding);
      g.listed = lineWidth > 0;
      // one column while the canvas height holds it, then more columns (a
      // box that lists names stays in one column)
      var fit = Math.max(1, Math.floor((availableHeight - OV.title - OV.padding + OV.gap) / (OV.height + OV.gap)));
      g.columns = g.listed ? 1 : Math.ceil(g.chips.length / fit);
      g.rows = Math.ceil(g.chips.length / g.columns);
      var block = g.columns * g.chipWidth + (g.columns - 1) * OV.gap;
      g.width = Math.max(block, title) + 2 * OV.padding;
      g.height = OV.title + (g.listed ? g.chips.reduce(function (sum, c) { return sum + c.h; }, 0)
                                      : g.rows * OV.height) + (g.rows - 1) * OV.gap + OV.padding;
    });

    // the whole layout shrinks together (k) when it would not fit the free part
    // of the canvas, and is centered on it
    var totalWidth = groups.reduce(function (sum, g) { return sum + g.width; }, 0) + (groups.length - 1) * OV.layerGap;
    var totalHeight = Math.max.apply(null, groups.map(function (g) { return g.height; }));
    var k = Math.min(1, (free.right - free.left) / totalWidth, availableHeight / totalHeight);
    // the layout is sized for overviewBase and lives on the
    // canvas, centered where the detailed boxes are: zooming in or out grows
    // or shrinks it like the rest of the graph, and the wheel zooms around the
    // pointer as usual
    var rects = boxRects();
    var center = {x: (Math.min.apply(null, rects.map(function (r) { return r.left; })) +
                      Math.max.apply(null, rects.map(function (r) { return r.right; }))) / 2,
                  y: (Math.min.apply(null, rects.map(function (r) { return r.top; })) +
                      Math.max.apply(null, rects.map(function (r) { return r.bottom; }))) / 2};
    var base = overviewBase();
    var unit = k / base;
    function px(value) { return value * unit; }
    // font sizes for screenText (which takes screen pixels), following the zoom
    var kz = k * scale / base;
    var x = center.x - px(totalWidth) / 2;
    var chipOf = {};
    groups.forEach(function (g) {
      g.left = x;
      g.top = center.y - px(g.height) / 2;
      g.right = x + px(g.width);
      g.bottom = g.top + px(g.height);
      x = g.right + px(OV.layerGap);
      var blockWidth = g.columns * g.chipWidth + (g.columns - 1) * OV.gap;
      var x0 = (g.left + g.right) / 2 - px(blockWidth) / 2;
      var stacked = 0;
      g.chips.forEach(function (c, i) {
        var column = Math.floor(i / g.rows), row = i % g.rows;
        c.left = x0 + px(column * (g.chipWidth + OV.gap));
        c.top = g.top + px(OV.title + (g.listed ? stacked : row * (OV.height + OV.gap)));
        stacked += c.h + OV.gap;
        c.width = px(g.chipWidth);
        c.height = px(c.h);
        // the chip's own row: name, count and share, and where the lines meet it
        c.cy = c.top + px(OV.height) / 2;
        // the merged lines leave a chip by its right side and reach it by its left
        c.outX = c.left + c.width;
        c.inX = c.left;
        c.uid = g.layer + '/' + c.name;
        c.ids.forEach(function (id) { chipOf[id] = c; });
      });
    });

    // the arrows on screen, merged per pair of chips
    var pairs = {};
    edges.get({filter: function (e) { return !e.hidden; }}).forEach(function (e) {
      var a = chipOf[e.from], b = chipOf[e.to];
      if (!a || !b || a === b) return;
      var key = a.uid + '>' + b.uid;
      (pairs[key] = pairs[key] || {from: a, to: b, count: 0}).count++;
    });

    ctx.save();
    ctx.globalAlpha = 1;
    ctx.fillStyle = background;
    ctx.fillRect(from.x, from.y, to.x - from.x, to.y - from.y);
    // the layer boxes under the merged lines, the chips over them
    groups.forEach(function (g) {
      drawFrame(ctx, g.left, g.top, g.right - g.left, g.bottom - g.top, g.color, g.hot, 0.08, px(8));
    });
    ctx.strokeStyle = '#666666';
    Object.keys(pairs).forEach(function (key) {
      var p = pairs[key];
      var middle = (p.from.outX + p.to.inX) / 2;
      ctx.globalAlpha = 0.6;
      ctx.lineWidth = px(Math.min(8, 1 + 1.5 * Math.log2(p.count)));
      ctx.beginPath();
      ctx.moveTo(p.from.outX, p.from.cy);
      ctx.bezierCurveTo(middle, p.from.cy, middle, p.to.cy, p.to.inX, p.to.cy);
      ctx.stroke();
    });
    ctx.textBaseline = 'middle';
    var targets = [];
    groups.forEach(function (g) {
      // the layer title
      ctx.textAlign = 'left';
      screenText(ctx, g.layer.toUpperCase(), g.left + px(OV.padding), g.top + px(OV.title / 2 + 2),
                 15 * kz, 'bold', g.color, g.right - g.left);
      g.chips.forEach(function (c) {
        drawFrame(ctx, c.left, c.top, c.width, c.height, g.color, c.hot, 0.18, px(6));
        ctx.textAlign = 'left';
        screenText(ctx, c.name, c.left + px(OV.padding), c.cy, 12 * kz, 'bold', '#ffffff', px(g.nameWidth + 1));
        // count and share right-aligned in their own columns; the share in a light gray
        var shareRight = c.left + c.width - px(OV.padding);
        ctx.textAlign = 'right';
        screenText(ctx, c.count, shareRight - px(g.shareWidth + OV.shareGap), c.cy, 12 * kz, 'bold', g.color, px(g.countWidth + 1));
        screenText(ctx, c.share, shareRight, c.cy, 12 * kz, 'bold', '#bdbdbd', px(g.shareWidth + 1));
        ctx.textAlign = 'left';
        c.lines.forEach(function (line, i) {
          screenText(ctx, '• ' + line, c.left + px(OV.padding), c.top + px(OV.height + (i + 0.5) * OV.line),
                     11 * kz, 'normal', '#9e9e9e', px(g.chipWidth - 2 * OV.padding));
        });
        // a Raw chip zooms into its platform, with its box focused; a project
        // chip opens its whole layer (inside it the projects are not told
        // apart) with its nodes lit
        var raw = g.layer === 'raw';
        targets.push({left: c.left, right: c.left + c.width, top: c.top, bottom: c.top + c.height,
                      target: nodesRect(raw ? c.ids : g.ids), light: raw ? null : c.ids, focus: raw ? 'raw/' + c.value : null});
      });
    });
    groups.forEach(function (g) {
      targets.push({left: g.left, right: g.right, top: g.top, bottom: g.bottom, target: nodesRect(g.ids)});
    });
    overviewTargets = targets;
    ctx.restore();
  }

  network.on('afterDrawing', function (ctx) {
    var on = inOverview();
    if (on !== overviewShown) {
      overviewShown = on;
      overviewHint.style.display = on ? 'block' : 'none';
      // the covered nodes cannot be dragged around while hidden under the
      // summary (fixed, not setOptions: that one stops a running zoom animation)
      setTimeout(function () {
        nodes.update(nodes.getIds().map(function (id) { return {id: id, fixed: on}; }));
      }, 0);
    }
    if (on) drawOverview(ctx);
    else if (focusBox) drawFocus(ctx);
  });

  // the box of focusBox again, over the edges: its border and name in the
  // highlight color, the name on a dark backing like the node labels, so no
  // line runs across them
  function drawFocus(ctx) {
    var box = boxRects().find(function (r) { return r.key === focusBox; });
    if (!box) return;
    ctx.save();
    ctx.beginPath();
    ctx.roundRect(box.left, box.top, box.right - box.left, box.bottom - box.top, 8);
    ctx.strokeStyle = HIGHLIGHT.color;
    ctx.lineWidth = 2.5;
    ctx.globalAlpha = 1;
    ctx.stroke();
    ctx.font = BOX_FONT;
    ctx.textBaseline = 'middle';
    var x = box.left + LAYOUT.boxPadding;
    var y = box.top + (LAYOUT.boxPadding + LAYOUT.boxLabelHeight) / 2;
    var width = ctx.measureText(box.name).width;
    ctx.fillStyle = 'rgba(0, 0, 0, 0.85)';
    ctx.fillRect(x - 4, y - 11, width + 8, 22);
    ctx.fillStyle = HIGHLIGHT.color;
    ctx.fillText(box.name, x, y);
    ctx.restore();
  }

  // a pointer over a box in the overview says it can be clicked
  var graphCanvas = document.querySelector('#mynetwork canvas');
  graphCanvas.addEventListener('mousemove', function (e) {
    var bounds = graphCanvas.getBoundingClientRect();
    var over = inOverview() && boxAt(network.DOMtoCanvas({x: e.clientX - bounds.left, y: e.clientY - bounds.top}));
    graphCanvas.style.cursor = over ? 'pointer' : '';
  });
})();
</script>
"""



#################################### Part 6: HTML Generation ->

if __name__ == "__main__":
  nodes = load_all()

  # cdn_resources="remote" keeps Pyvis from copying the lib/ folder to
  # disk - it inlines utils.js into the HTML and loads vis-network from the CDN.
  net = Network(
    height="100vh", width="100%", directed=True, bgcolor="#000000", font_color="#ffffff",
    cdn_resources="remote")
  net.from_nx(build_graph(nodes))
  # vis-network's node opacity leaves the label as it is, and pyvis replaces
  # any node font with font_color - so a faded node gets its label faded here
  # (the white of font_color, at the node's opacity)
  for n in net.nodes:
    if n.get("opacity", 1) < 1:
      n["font"] = {"color": f"rgba(255, 255, 255, {n['opacity']})"}
  net.set_options("""
  {
    "physics": { "enabled": false },
    "nodes": { "font": { "background": "rgba(0, 0, 0, 0.85)" } },
    "edges": { "color": "#555555", "smooth": { "type": "cubicBezier", "roundness": 0.5 },
    "arrows": { "to": { "scaleFactor": 0.5 } } }
  }""")

  out_path = os.path.join(ROOT, "DataLake-Graph_Pyvis.html")
  net.write_html(out_path, open_browser=False)

  clients = client_order({rec.get("_client") for rec in nodes.values() if rec.get("_client")})
  # platform_of() folds automation 'target' in, so a platform that only ever
  # appears as an automation target still gets a checkbox
  platforms = sorted({platform_of(rec) for rec in nodes.values() if platform_of(rec)})
  projects = sorted({rec.get("project") for rec in nodes.values() if rec.get("project")})
  # value stays the folder name (the filter compares it to node.client); only the shown text uses client_label()
  client_options = "".join(
    f'<option value="{html.escape(c)}">{html.escape(client_label(c))}</option>'
    for c in clients)

  # empty REPO -> no box at all; otherwise a clickable link, same style as #updated-at
  repo_link = (
    f'<div id="repo-link"><a href="{html.escape(REPO)}" target="_blank" rel="noopener">{html.escape(REPO)}</a></div>'
    if REPO else "")

  side_panel = SIDE_PANEL.format(
    title=html.escape(TITLE),
    client_options=client_options,
    updated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
    repo_link=repo_link,
    status_group=search_group("States", "f-env", STATE_LABELS,
                              swatch=state_opacity if NON_PRD_OPACITY < 1 else None),
    platform_group=search_group("Platforms", "f-plat", [(p, p) for p in platforms]),
    project_group=search_group("Projects", "f-proj", [(p, p) for p in projects]),
    download_group=download_group())

  with open(out_path, encoding="utf-8") as f:
    page = f.read()
  # FILTER_SCRIPT is plain JS (not a format string), so the layout constants
  # its reflow needs, and the click highlight settings, go in as JSON globals
  # defined right before it
  layout = {
    "order": sorted(COLUMN, key=COLUMN.get), "column": COLUMN, "colWidth": COL_WIDTH,
    "rowHeight": ROW_HEIGHT, "maxRows": MAX_ROWS_PER_COLUMN, "subcolumnWidth": SUBCOLUMN_WIDTH,
    "nodeSize": NODE_SIZE, "boxNames": BOX_NAMES, "boxPadding": BOX_PADDING,
    "boxLabelHeight": BOX_LABEL_HEIGHT, "boxGap": BOX_GAP,
    "overviewScale": OVERVIEW_SCALE, "zoomOutLimit": ZOOM_OUT_LIMIT}
  highlight = {"color": HIGHLIGHT_COLOR, "chain": HIGHLIGHT_CHAIN}
  layout_script = f"<script>var LAYOUT = {json.dumps(layout)}; var HIGHLIGHT = {json.dumps(highlight)};</script>\n"
  # side-panel comes after .card in the DOM so it lands on the right (body is a flex row)
  page = page.replace("</body>", side_panel + layout_script + FILTER_SCRIPT + "</body>", 1)
  # pyvis writes no <title> or favicon - the tab would otherwise show the file path and a blank icon
  head_tags = f'<title>{html.escape(TAB_TITLE)}</title>\n<link rel="icon" href="{FAVICON}">'
  page = page.replace("<head>", f"<head>\n{head_tags}", 1)
  with open(out_path, "w", encoding="utf-8") as f: f.write(page)

  # print(f"{len(nodes)} nodes -> {out_path}")