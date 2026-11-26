const colors = ["#7cb7ff", "#ffbf8c", "#b7a7ec", "#80c9d7", "#ec99b0", "#bdd78e",
  "#f1ce72", "#97b7df", "#d6a5dd", "#eca193", "#b3c5c9", "#d7b29a"];

export const labels = {
  ball: "Ball", strike: "Strike", foul: "Foul", strikeout: "Strikeout", in_play_out: "Out in play",
  hit: "Hit", walk: "Walk", hit_by_pitch: "Hit by pitch", other: "Other PA ending",
};

export const number = value => value.toLocaleString("en-US");
export const percent = value => `${(100 * value).toFixed(1)}%`;
export const pitches = value => `${number(value)} ${value === 1 ? "pitch" : "pitches"}`;
export const reward = value => value == null ? "—" : `${value > 0 ? "+" : ""}${value.toFixed(2)}`;

export function el(tag, className = "", text = "") {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.textContent = text;
  return node;
}

function bar(value, className = "") {
  const track = el("span", `track ${className}`);
  const fill = el("span", "fill");
  fill.style.width = percent(value);
  track.setAttribute("aria-hidden", "true");
  track.append(fill);
  return track;
}

export function pitchRows(target, state, active, choose) {
  target.replaceChildren(...state.actions.map(action => {
    const row = el("tr", action.code === active ? "selected-row" : "");
    const label = el("th");
    label.scope = "row";
    const button = el("button", "pitch-button", action.name);
    button.type = "button";
    button.setAttribute("aria-pressed", String(action.code === active));
    button.addEventListener("click", () => choose(action.code));
    label.append(button);
    if (!action.eligible) label.append(el("small", "sample-tag", "Low sample"));
    const usage = el("td", "usage-cell");
    usage.append(el("span", "", percent(action.usage)), bar(action.usage));
    row.append(label, el("td", "", number(action.n)), usage, el("td", "", reward(action.immediate)),
      el("td", "", reward(action.pa?.reward)));
    return row;
  }));
}

export function outcomeChart(target, active, count, chooseCount) {
  if (!active) {
    target.replaceChildren(el("p", "empty", "Select a count with data to inspect pitch outcomes."));
    return;
  }
  const rows = active.transitions.map(branch => {
    const row = el("div", "outcome-row");
    const title = el("div", "outcome-name");
    title.append(el("strong", "", labels[branch.outcome]), el("small", "", pitches(branch.n)));
    const chance = el("div", "outcome-chance");
    chance.append(bar(branch.p), el("strong", "", percent(branch.p)));
    const destination = !branch.next || branch.next === count
      ? el("span", "destination", branch.next ? `Stays ${count}` : "PA ends")
      : el("button", "destination count-link", `To ${branch.next} →`);
    if (destination instanceof HTMLButtonElement) {
      destination.type = "button";
      destination.addEventListener("click", () => chooseCount(branch.next, true));
    }
    row.append(title, chance, destination);
    return row;
  });
  target.replaceChildren(...rows);
}

export function policyCards(target, state) {
  const name = code => state.actions.find(action => action.code === code)?.name;
  const policies = [
    ["Observed mix", state.observed, "Historical usage"],
    ["Greedy policy", state.greedy, name(state.greedy_pitch)],
    ["Full-PA policy", state.optimal, name(state.optimal_pitch)],
  ];
  target.replaceChildren(...policies.map(([title, value, choice]) => {
    const card = el("div", "policy");
    const line = value ? `${reward(value.reward)} expected reward · ${value.pitches.toFixed(1)} pitches` : "Projection unavailable";
    card.append(el("p", "", title), el("strong", "", choice || "Insufficient data"), el("small", "", line));
    return card;
  }));
}

export function projectionTable(target, state, active) {
  const table = el("table");
  const header = el("tr");
  for (const label of ["End result", "Observed mix", "Greedy policy", "Full-PA policy", active?.name || "Selected pitch"]) {
    const cell = el("th", "", label);
    cell.scope = "col";
    header.append(cell);
  }
  const head = el("thead");
  head.append(header);
  const body = el("tbody");
  for (const outcome of ["strikeout", "in_play_out", "hit", "walk", "hit_by_pitch", "other"]) {
    const row = el("tr");
    const label = el("th", "", labels[outcome]);
    label.scope = "row";
    row.append(label);
    for (const result of [state.observed, state.greedy, state.optimal, active?.pa]) {
      row.append(el("td", "", result ? percent(result.outcomes[outcome]) : "—"));
    }
    body.append(row);
  }
  table.append(head, body);
  target.replaceChildren(table);
}

export function seasonChart(target, model, count, useCount, selected, chooseSeason) {
  const repertoire = model.datasets.all.repertoire;
  const rows = model.audit.map(({season}) => {
    const data = model.datasets[season];
    const slice = useCount ? data.states[count] : data;
    return {season, total: slice.n, frequencies: Object.fromEntries((useCount ? slice.actions : slice.repertoire)
      .map(pitch => [pitch.code, pitch.n]))};
  });
  const legend = el("div", "legend");
  const items = repertoire.map((pitch, index) => ({...pitch, color: colors[index % colors.length]}))
    .filter(pitch => rows.some(row => row.frequencies[pitch.code]));
  for (const pitch of items) {
    const item = el("span", "legend-item", pitch.name);
    const swatch = el("span", "swatch");
    swatch.style.background = pitch.color;
    item.prepend(swatch);
    legend.append(item);
  }
  const bars = rows.map(({season, total, frequencies}) => {
    const row = el("div", "season-row");
    const year = el("button", "season-button", String(season));
    year.type = "button";
    year.setAttribute("aria-pressed", String(String(season) === selected));
    year.addEventListener("click", () => chooseSeason(String(season)));
    const stack = el("div", "stack");
    if (!total) stack.append(el("span", "season-empty", "No modeled pitches"));
    const breakdown = [];
    for (const pitch of items) {
      const size = frequencies[pitch.code] || 0;
      if (!size) continue;
      const share = percent(size / total);
      const segment = el("span", "segment", size / total >= 0.11 ? pitch.code : "");
      segment.style.flexBasis = `${size / total * 100}%`;
      segment.style.background = pitch.color;
      segment.title = `${pitch.name} · ${share} · ${pitches(size)}`;
      breakdown.push(segment.title);
      segment.setAttribute("aria-hidden", "true");
      stack.append(segment);
    }
    if (breakdown.length) stack.append(el("span", "sr-only", breakdown.join(". ")));
    row.append(year, stack, el("span", "season-n", number(total)));
    return row;
  });
  target.replaceChildren(legend, ...bars);
}

export function auditDetails(target, records) {
  target.replaceChildren(...records.map(record => {
    const line = el("div", "audit-line");
    const isSavant = typeof record.source === "string" &&
      record.source.startsWith("https://baseballsavant.mlb.com/statcast_search/csv?");
    const source = isSavant ? el("a", "", `${record.season} source CSV ↗`) : el("span", "", String(record.season));
    if (isSavant) source.href = record.source;
    const exclusions = Object.entries(record.skipped).map(([reason, count]) => `${number(count)} ${reason}`);
    line.append(source, el("span", "", `${number(record.usable)} of ${number(record.raw_rows)} rows modeled`),
      el("small", "", exclusions.length ? `Excluded ${exclusions.join(", ")}` : ""));
    return line;
  }));
}
