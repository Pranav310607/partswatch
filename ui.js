"use strict";
const $ = id => document.getElementById(id);
const fields = ["order_id","part","site","units","stock","lead_days","due_days","supplier_late_pct"];
const size = 10;
let orders = [], filtered = [], page = 0, selected, loadId = 0, planId = 0, scenarioId = 0;

function element(tag, text, cls) {
  const n = document.createElement(tag);
  n.textContent = text;
  if (cls) n.className = cls;
  return n;
}
function original(order) {
  return Object.fromEntries(fields.map(key => [key, order[key]]));
}
async function api(path, payload) {
  const options = payload === undefined ? {} : {method:"POST", body:payload};
  const res = await fetch("/api/" + path, options);
  const result = await res.json();
  if (!res.ok) throw Error(result.error || "Could not read the response");
  return result;
}
const bands = ["High","Watch","Low"];
const bandNames = ["High risk","Watch","Low risk"];
const ids = ["high","watch","low"];
let sortKey = "risk", direction = -1;
let previewTimer;
const sumBands = items => bands.map(b => items.filter(o => o.band === b).length);

function makeLegend() {
  $("legend").replaceChildren();
  bands.forEach((band, i) => {
    const button = element("button","","legendRow");
    button.append(element("i","",band),element("span",bandNames[i]),element("b",""));
    button.lastChild.id = ids[i];
    button.onclick = () => {
      $("band").value = $("band").value === band ? "" : band;
      filter();
    };
    $("legend").append(button);
  });
}

function drawSites() {
  const sites = new Map();
  for (const row of orders) {
    if (!sites.has(row.site)) sites.set(row.site,[0,0,0]);
    sites.get(row.site)[bands.indexOf(row.band)]++;
  }
  const ranked = [...sites.entries()].sort(([a,x],[b,y]) =>
    y[0]-x[0] || y[1]-x[1] || a.localeCompare(b));
  const total = xs => xs.reduce((a,b) => a+b,0);
  const max = ranked.reduce((n,[,counts]) => Math.max(n,total(counts)),1);
  $("siteBars").replaceChildren();
  for (const [site,counts] of ranked) {
    const row = element("button","","siteRow");
    row.dataset.site = site;
    const bar = element("span","","track");
    const detail = counts.map((n,i) => n+" "+bandNames[i].toLowerCase()).join(", ");
    row.title = site+" — "+detail;
    row.setAttribute("aria-label",row.title);
    counts.forEach((count,i) => {
      if (!count) return;
      const block = element("i","",bands[i]);
      block.style.width = count*100/max+"%";
      bar.append(block);
    });
    row.append(element("span",site),bar,element("b",total(counts)));
    row.onclick = () => {
      $("site").value = $("site").value === site ? "" : site;
      filter();
    };
    $("siteBars").append(row);
  }
  $("summaryLine").textContent = orders.length + (orders.length===1 ? " open order" : " open orders") +
    " across " + sites.size + (sites.size===1 ? " site" : " sites");
}

function summary() {
  const site = $("site").value;
  const rows = orders.filter(o => !site || o.site === site);
  const counts = sumBands(rows);
  let cursor = 0;
  const stops = [];
  $("total").textContent = rows.length;
  $("allSites").hidden = !site;
  for (const node of $("siteBars").children) {
    node.setAttribute("aria-pressed",String(node.dataset.site===site));
  }
  counts.forEach((n,i) => {
    const label = $(ids[i]);
    label.textContent = n;
    label.parentNode.setAttribute("aria-pressed",String($("band").value===bands[i]));
    if (n) {
      const hi = cursor + n*360/rows.length;
      const gap = n===rows.length ? 0 : Math.min(1.3,(hi-cursor)/5);
      stops.push("var(--"+ids[i]+") "+cursor+"deg "+(hi-gap)+"deg");
      if (gap) stops.push("white "+(hi-gap)+"deg "+hi+"deg");
      cursor = hi;
    }
  });
  $("donut").style.background = "conic-gradient("+stops.join(",")+")";
  $("clear").hidden = !(site || $("band").value || $("query").value);
  preview();
}

function preview() {
  clearTimeout(previewTimer);
  const snapshot = planId;
  const budget = $("budget").valueAsNumber;
  $("planBudget").textContent = $("budget").checkValidity() ? rupees(budget) : "Set a";
  if (!filtered.length || !$("budget").checkValidity()) {
    $("planHint").textContent = filtered.length ? "Enter a budget to compare plans." : "No matching orders.";
    return;
  }
  $("planHint").textContent = "Calculating options…";
  previewTimer = setTimeout(async () => {
    try {
      const result = await api("plan",JSON.stringify({budget,orders:filtered.map(original)}));
      if (snapshot!==planId) return;
      const count = result.upgrades.length;
      $("planHint").textContent = count ? count + (count===1?" upgrade":" upgrades") +
        " for "+rupees(result.spend)+" · "+filtered.length+" orders reviewed" : "No upgrades within this budget";
    } catch {
      if (snapshot===planId) $("planHint").textContent = "Open the planner to retry.";
    }
  },175);
}

function clearFilters() {
  $("query").value = $("site").value = $("band").value = "";
  filter();
}
function applySort() {
  filtered.sort((a,b) => direction*(a[sortKey]-b[sortKey]) || a.order_id.localeCompare(b.order_id));
  page=0;
}
for (const button of document.querySelectorAll("th button[data-key]")) {
  button.onclick = () => {
    direction = button.dataset.key===sortKey ? -direction : (button.dataset.key==="buffer" ? 1 : -1);
    sortKey = button.dataset.key;
    document.querySelector("th[aria-sort]")?.removeAttribute("aria-sort");
    button.parentNode.setAttribute("aria-sort",direction===1?"ascending":"descending");
    applySort();
    draw();
  };
}
makeLegend();
$("emptyReset").onclick=$("clear").onclick=clearFilters;
$("donut").onclick=()=>{ $("band").value="";filter(); };
$("allSites").onclick=()=>{ $("site").value="";filter(); };
$("planner").addEventListener("close",preview);

function draw() {
  $("rows").replaceChildren();
  const first = page*size;
  for (const o of filtered.slice(first, first+size)) {
    const row = document.createElement("tr");
    const id = element("button",o.order_id,"id");
    row.insertCell().append(id);
    for (const value of [o.part, o.site, o.missing + " units"]) row.insertCell().textContent = value;
    const buffer = row.insertCell();
    buffer.textContent = (o.buffer > 0 ? "+" : "") + o.buffer + (Math.abs(o.buffer)===1 ? " day" : " days");
    if (o.buffer < 0) buffer.className = "negative";
    row.insertCell().append(element("span",o.risk.toFixed(1)+"% · "+o.band,"badge "+o.band));
    row.insertCell().textContent = o.action;
    row.addEventListener("click",() => showScenario(o));
    $("rows").append(row);
  }
  $("count").textContent = filtered.length;
  $("empty").hidden = filtered.length > 0;
  $("range").textContent = filtered.length ?
      (first+1)+"–"+Math.min(first+size, filtered.length)+" of "+filtered.length : "0 orders";
  $("prev").disabled = page === 0;
  $("next").disabled = first+size >= filtered.length;
  $("export").disabled = !filtered.length;
  $("plan").disabled = !filtered.length;
}
function filter() {
  ++planId;
  const search = $("query").value.toLowerCase().trim();
  filtered = orders.filter(o => (!$("site").value || $("site").value === o.site)
    && (!$("band").value || $("band").value === o.band)
    && (o.order_id+" "+o.part).toLowerCase().includes(search));
  applySort();
  summary();
  draw();
}
async function load(file) {
  const id = ++loadId;
  $("message").textContent = "";
  try {
    if (file && file.size > 1048576) throw Error("Select a CSV up to 1 MiB.");
    const data = await (file ? api("analyze",file) : api("sample"));
    if (id !== loadId) return;
    orders = data.orders;
    drawSites();
    $("reset").hidden = !file;
    $("source").textContent = file ? "Imported · "+file.name : "Synthetic sample";
    $("site").replaceChildren(new Option("All sites",""));
    [...new Set(orders.map(o => o.site))].sort().forEach(site => $("site").add(new Option(site,site)));
    $("band").value = $("query").value = "";
    const rejected = $("rejected");
    rejected.hidden = !data.errors.length;
    rejected.open = false;
    rejected.querySelector("summary").textContent = data.errors.length+" rejected rows · view reasons";
    rejected.querySelector("ol").replaceChildren(...data.errors.map(e => element("li","Line "+e.line+" — "+e.reason)));
    filter();
  } catch(e) {
    if (id === loadId) $("message").textContent = e.message+" The current queue has not changed.";
  }
}
function showScenario(o) {
  ++scenarioId;
  selected = o;
  $("detail").textContent = o.order_id+" · "+o.site;
  $("part").textContent = o.part;
  $("context").textContent = o.units+" units due in "+o.due_days+" days. Supplier late rate is "+o.supplier_late_pct+"%.";
  $("stock").value = o.stock;
  $("lead").value = o.lead_days;
  $("estimate").textContent = "Current risk: "+o.risk.toFixed(1)+"%. "+o.action+".";
  $("scenario").showModal();
}
$("change").onsubmit = async event => {
  event.preventDefault();
  const id = ++scenarioId;
  const row = original(selected);
  row.stock = $("stock").value;
  row.lead_days = $("lead").value;
  try {
    const result = await api("scenario", JSON.stringify(row));
    if (id !== scenarioId) return;
    const delta = +(result.risk-selected.risk).toFixed(1);
    $("estimate").textContent = selected.risk.toFixed(1)+"% → "+result.risk.toFixed(1)+"% ("+
      (delta>0?"+":"")+delta+" percentage points). "+result.action+".";
  } catch(e) { if (id===scenarioId) $("estimate").textContent = e.message; }
};
function download(rows, name) {
  if (!rows.length) return;
  const keys = Object.keys(rows[0]);
  const cell = s => '"' + String(s).replaceAll('"','""') + '"';
  const csv = [keys.join(","), ...rows.map(o => keys.map(k => cell(o[k])).join(","))].join("\r\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([csv], {type:"text/csv;charset=utf-8"}));
  link.download = name+".csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href),1000);
}
$("query").oninput = $("site").onchange = $("band").onchange = filter;
$("prev").onclick = () => { if(page>0){page--;draw();} };
$("next").onclick = () => { if((page+1)*size<filtered.length){page++;draw();} };
$("reset").onclick = () => load();
$("upload").onclick = () => $("file").click();
$("file").onchange = e => { const f=e.target.files[0]; if(f) load(f); e.target.value=""; };
$("export").onclick = () => download(filtered,"review-queue");
$("about").onclick = () => $("method").showModal();

const money = new Intl.NumberFormat("en-IN",{
  style: "currency",currency: "INR",maximumFractionDigits: 0
});
const rupees = n => money.format(n);
const fmt = n => n.toLocaleString("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2});
let currentPlan, selectedMethod;

function clearPlan(message) {
  currentPlan = null;
  $("result").textContent = message;
  $("choices").replaceChildren();
  $("compare").hidden = true;
  $("alternatives").hidden = true;
  $("savePlan").disabled = true;
}

function showMethod(method) {
  selectedMethod = method;
  const best = method === "optimized";
  const view = best ? currentPlan : currentPlan.risk_first;
  $("best").setAttribute("aria-pressed",String(best));
  $("greedy").setAttribute("aria-pressed",String(!best));
  $("choices").replaceChildren();
  $("savePlan").disabled = view.upgrades.length === 0;
  for (const u of view.upgrades) {
    const li = element("li","");
    const label = element("div","");
    label.append(element("b",u.order_id+" · "+u.part),
      element("small",u.site+" · "+u.lead_before+" to "+u.lead_after+" days"));
    const figures = element("div","");
    figures.append(element("b",rupees(u.cost)),
      element("small",u.risk_before.toFixed(1)+"% → "+u.risk_after.toFixed(1)+"%"));
    li.append(label,figures);
    $("choices").append(li);
  }
  $("savePlan").textContent = best ? "Export optimized plan" : "Export risk-first plan";
}

function renderComparison(plan) {
  if (!plan.upgrades.length) {
    clearPlan("No beneficial upgrade fits this budget. Try a larger budget or another set of orders.");
    return;
  }
  currentPlan = plan;
  const delta = plan.risk_first.after - plan.after;
  $("result").textContent = "Estimated late orders without express shipping: "+fmt(plan.before)+" out of "+
    plan.orders+". "+(delta > 0.0001 ?
    "The optimized plan predicts "+(delta<0.01?delta.toFixed(3):fmt(delta))+" fewer late orders than the risk-first plan." :
    "Both methods give the same estimated number of late orders.");
  for (const [key,name,result] of [["best","Optimized",plan],["greedy","Highest risk first",plan.risk_first]]) {
    $(key).replaceChildren(element("b",name),element("span",fmt(result.after)+" late orders"),
      element("small",rupees(result.spend)+" · "+result.upgrades.length+
        (result.upgrades.length===1 ? " shipment" : " shipments")));
  }
  $("compare").hidden = false;
  showMethod("optimized");
  // Offer three smaller budgets on the frontier, without asking the server
  // to solve the same problem for every lower value.
  const lower = plan.frontier.filter(p => p.budget > 0 && p.budget < plan.spend);
  $("alternatives").hidden = !lower.length;
  $("lower").replaceChildren();
  const positions = new Set([0,Math.floor(lower.length/2),lower.length-1]);
  if (lower.length) for (const i of positions) {
    const point = lower[i];
    const button = element("button",rupees(point.budget)+" · "+fmt(plan.before-point.reduction)+" late orders");
    button.onclick = () => {
      $("budget").value = point.budget;
      $("budgetForm").requestSubmit();
    };
    $("lower").append(button);
  }
}

$("best").onclick = () => showMethod("optimized");
$("greedy").onclick = () => showMethod("risk_first");
$("plan").onclick = () => {
  $("planner").showModal();
  $("budgetForm").requestSubmit();
};
$("budgetForm").onsubmit = async event => {
  event.preventDefault();
  const id = ++planId;
  clearPlan("Comparing shipping options…");
  const payload = {budget:Number($("budget").value),orders:filtered.map(original)};
  try {
    const plan = await api("plan",JSON.stringify(payload));
    if (id === planId) renderComparison(plan);
  } catch (err) {
    if (id === planId) clearPlan(err.message);
  }
};
$("savePlan").onclick = () => {
  if (!currentPlan) return;
  const best = selectedMethod === "optimized";
  const view = best ? currentPlan : currentPlan.risk_first;
  download(view.upgrades, best ? "shipping-plan" : "risk-first-plan");
};
$("budget").oninput = () => {
  ++planId;
  clearPlan("Recalculate to apply your new budget.");
};
load();
