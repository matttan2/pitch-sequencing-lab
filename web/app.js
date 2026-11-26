import {auditDetails, el, number, outcomeChart, pitchRows, pitches, policyCards, projectionTable, seasonChart} from "./charts.js";
import {createChain} from "./chain.js";

const byId = id => document.getElementById(id);
const form = byId("analysis-form");
const pitcher = byId("pitcher");
const suggestions = byId("suggestions");
const status = byId("status");
const dataset = byId("dataset");
const counts = byId("counts");
const tabs = [...document.querySelectorAll('[role="tab"]')];
const renderChain = createChain(selectCount);
const siteTitle = document.title;
let modelStarted = false;
let model = null;
let selectedCount = "0-0";
let selectedPitch = null;
let selectedPlayer = null;
let lookupTimer;
let lookupRequest;

async function getJSON(path, options) {
  const response = await fetch(path, options);
  if (!response.headers.get("Content-Type")?.includes("application/json")) {
    throw new Error("The analysis service did not return a result. Try fewer seasons or try again shortly.");
  }
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || `Request failed (${response.status}).`);
  return value;
}

function closeSuggestions() {
  clearTimeout(lookupTimer);
  lookupRequest?.abort();
  suggestions.hidden = true;
  suggestions.replaceChildren();
}

pitcher.addEventListener("input", () => {
  selectedPlayer = null;
  closeSuggestions();
  const name = pitcher.value.trim();
  if (name.length < 3) return;
  lookupTimer = setTimeout(async () => {
    lookupRequest = new AbortController();
    try {
      const people = await getJSON(`/api/players?${new URLSearchParams({q: name})}`, {signal: lookupRequest.signal});
      if (pitcher.value.trim() !== name || document.activeElement !== pitcher) return;
      const choices = people.map(person => {
        const match = el("button", "match");
        match.type = "button";
        match.append(el("strong", "", person.name), el("small", "", [person.position, person.debut, person.id].filter(Boolean).join(" · ")));
        match.addEventListener("click", () => {
          selectedPlayer = person;
          pitcher.value = person.name;
          closeSuggestions();
          pitcher.focus();
        });
        return match;
      });
      byId("lookup-status").textContent = choices.length
        ? `${choices.length} matches. Press Down Arrow to choose a player.` : "No matches for this name.";
      suggestions.replaceChildren(...choices);
      suggestions.hidden = !choices.length;
    } catch (error) {
      if (error.name !== "AbortError") byId("lookup-status").textContent = "Player suggestions are unavailable. Submit a name or player ID.";
    }
  }, 220);
});

form.addEventListener("focusout", event => {
  if (!event.relatedTarget || !event.relatedTarget.closest(".player-field")) closeSuggestions();
});
form.addEventListener("keydown", event => {
  if (event.key === "Escape" && !suggestions.hidden) {
    closeSuggestions();
    pitcher.focus();
  }
  if (event.key === "ArrowDown" && event.target === pitcher && !suggestions.hidden) {
    event.preventDefault();
    suggestions.querySelector("button")?.focus();
  }
});

function selectCount(count, focus = false) {
  selectedCount = count;
  selectedPitch = null;
  render();
  if (focus) counts.querySelector('[aria-pressed="true"]')?.focus();
}

function selectSeason(season) {
  dataset.value = season;
  selectedPitch = null;
  render();
  byId("season-chart").querySelector('[aria-pressed="true"]')?.focus();
}

function render() {
  const activeData = model.datasets[dataset.value];
  const state = activeData.states[selectedCount];
  const active = state.actions.find(action => action.code === selectedPitch) || state.actions[0];
  selectedPitch = active?.code;
  for (const button of counts.children) {
    const count = button.dataset.count;
    button.setAttribute("aria-pressed", String(count === selectedCount));
    button.lastElementChild.textContent = pitches(activeData.states[count].n);
  }
  byId("pitch-total").textContent = number(activeData.n);
  byId("season-total").textContent = `${model.audit.filter(season => season.usable).length} / ${model.audit.length}`;
  byId("pitch-types").textContent = activeData.repertoire.length;
  byId("count-title").textContent = `${selectedCount} pitch choices`;
  byId("count-detail").textContent = `${pitches(state.n)} · Policy minimum ${model.minimum} per pitch type and count`;
  byId("no-count").hidden = state.n > 0;
  byId("pitch-table").hidden = !state.n;
  byId("policies").hidden = !state.n;
  byId("projection").hidden = !state.n;
  byId("transition-detail").textContent = active ? `${active.name} at ${selectedCount} · ${pitches(active.n)}` : "";
  pitchRows(byId("pitch-rows"), state, selectedPitch, code => {
    selectedPitch = code;
    render();
    byId("pitch-rows").querySelector('[aria-pressed="true"]')?.focus();
  });
  outcomeChart(byId("transitions"), active, selectedCount, selectCount);
  policyCards(byId("policies"), state);
  projectionTable(byId("projection-table"), state, active);
  seasonChart(byId("season-chart"), model, selectedCount, byId("comparison").value === "count", dataset.value, selectSeason);
  if (!byId("panel-analytics").hidden) renderChain(activeData, selectedCount, selectedPitch);
}

function showModel(value) {
  model = value;
  selectedCount = "0-0";
  selectedPitch = null;
  const seasons = model.audit.map(season => season.season);
  const start = seasons[0];
  const end = seasons.at(-1);
  selectedPlayer = model.pitcher;
  pitcher.value = model.pitcher.name;
  byId("start").value = start;
  byId("end").value = end;
  byId("min-samples").value = model.minimum;
  byId("player-title").textContent = model.pitcher.name;
  byId("scope").textContent = `MLB regular season · ${start === end ? start : `${start}–${end}`}`;
  dataset.replaceChildren(new Option("All selected seasons", "all"), ...seasons.map(season => {
    const label = `${season}${model.datasets[season].n ? "" : " (no data)"}`;
    return new Option(label, season);
  }));
  counts.replaceChildren(...Object.keys(model.datasets.all.states).map(count => {
    const button = el("button", "count");
    button.type = "button";
    button.dataset.count = count;
    button.append(el("strong", "", count), el("small"));
    button.addEventListener("click", () => selectCount(count));
    return button;
  }));
  auditDetails(byId("audit-rows"), model.audit);
  byId("results").hidden = false;
  byId("model-overview").hidden = false;
  byId("download").hidden = false;
  render();
  status.textContent = model.datasets.all.n ? "" : "No modeled pitches were available for this pitcher and season range.";
  if (location.hash === "#markov-chain") scrollToSection(location.hash);
}

async function load(request) {
  closeSuggestions();
  status.classList.remove("error");
  status.textContent = "Loading pitch data and running the model…";
  form.setAttribute("aria-busy", "true");
  for (const control of form.elements) control.disabled = true;
  try {
    showModel(await request());
  } catch (error) {
    status.classList.add("error");
    status.textContent = error.message;
  } finally {
    form.removeAttribute("aria-busy");
    for (const control of form.elements) control.disabled = false;
  }
}

function analysisPath() {
  const query = new URLSearchParams(new FormData(form));
  if (selectedPlayer?.name === pitcher.value) query.set("pitcher", selectedPlayer.id);
  return `/api/analysis?${query}`;
}

function analyze() {
  const path = analysisPath();
  return load(() => getJSON(path));
}

function startModel() {
  if (modelStarted) return;
  modelStarted = true;
  const path = analysisPath();
  return load(async () => {
    const config = await getJSON("/api/config");
    if (config.maxSeasons) {
      byId("season-limit").textContent = `Analyze up to ${config.maxSeasons} seasons at a time.`;
      byId("season-limit").hidden = false;
    }
    for (const name of ["start", "end"]) {
      byId(name).min = config.minSeason;
      byId(name).max = config.maxSeason;
    }
    return getJSON(config.hasModel ? "/api/model" : path);
  });
}

function showTab(tab) {
  for (const button of tabs) {
    const active = button === tab;
    button.tabIndex = active ? 0 : -1;
    button.setAttribute("aria-selected", String(active));
    byId(button.getAttribute("aria-controls")).hidden = !active;
  }
  const showsModel = tab.id === "tab-analytics";
  byId("model-intro").hidden = !showsModel;
  byId("model-controls").hidden = !showsModel;
  document.title = tab === tabs[0] ? siteTitle : `${tab.textContent.trim()} · ${siteTitle}`;
  if (showsModel) startModel();
  if (model && showsModel) renderChain(model.datasets[dataset.value], selectedCount, selectedPitch);
}

function scrollToSection(path) {
  const section = byId(path.slice(1));
  if (section) section.scrollIntoView({block: "start"});
  else window.scrollTo(0, 0);
}

function selectTab(tab, path = tab.getAttribute("href")) {
  if ((location.hash || "/") !== path) history.pushState(null, "", path);
  showTab(tab);
  scrollToSection(path);
}

function restoreTab() {
  const section = byId(location.hash.slice(1));
  const panel = section?.closest('[role="tabpanel"]');
  const tab = tabs.find(link => link.hash === location.hash)
    || (panel && byId(panel.getAttribute("aria-labelledby"))) || tabs[0];
  showTab(tab);
  if (section) scrollToSection(location.hash);
}

function bindPageLink(link, tab) {
  link.addEventListener("click", event => {
    if (event.button !== 0 || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    const path = link.getAttribute("href");
    selectTab(tab, path);
    if (link !== tab) {
      const section = byId(path.slice(1));
      const panel = byId(tab.getAttribute("aria-controls"));
      const heading = section?.querySelector("h1, h2") || panel.querySelector("h1") || byId("player-title");
      heading.focus({preventScroll: true});
    }
  });
}

tabs.forEach((tab, index) => {
  bindPageLink(tab, tab);
  tab.addEventListener("keydown", event => {
    const adjacent = {
      ArrowLeft: tabs.at(index - 1),
      ArrowRight: tabs[(index + 1) % tabs.length],
      Home: tabs[0],
      End: tabs.at(-1),
      " ": tab,
    }[event.key];
    if (!adjacent) return;
    event.preventDefault();
    selectTab(adjacent);
    adjacent.focus();
  });
});
for (const link of document.querySelectorAll("[data-tab]")) bindPageLink(link, byId(link.dataset.tab));
window.addEventListener("hashchange", restoreTab);

form.addEventListener("submit", event => { event.preventDefault(); analyze(); });
dataset.addEventListener("change", () => { selectedPitch = null; render(); });
byId("comparison").addEventListener("change", render);
byId("download").addEventListener("click", () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify(model, null, 2)], {type: "application/json"}));
  const link = el("a");
  link.href = url;
  link.download = `pitch-model-${model.pitcher.id}-${model.audit[0].season}-${model.audit.at(-1).season}.json`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

restoreTab();
