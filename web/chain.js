import {el, labels, percent, pitches} from "./charts.js";

const WIDTH = 840;
const HEIGHT = 420;
const CARD = {w: 76, h: 53};
const ENDING = {w: 160, h: 37};
const RAIL = 576;
const endings = {
  strikeout: labels.strikeout,
  in_play_out: labels.in_play_out,
  hit: labels.hit,
  walk: labels.walk,
  hit_by_pitch: labels.hit_by_pitch,
  other: "Other ending",
};
const endingNodes = Object.fromEntries(Object.keys(endings).map((id, index) =>
  [id, {x: 727, y: 78 + index * 56}]));

function svg(tag, attributes = {}, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (text) node.textContent = text;
  return node;
}

function distribution(state, mode, code) {
  if (mode === "observed") {
    const byOutcome = new Map();
    for (const action of state.actions) {
      for (const branch of action.transitions) {
        const n = (byOutcome.get(branch.outcome)?.n || 0) + branch.n;
        byOutcome.set(branch.outcome, {...branch, n, p: n / state.n});
      }
    }
    return {n: state.n, branches: [...byOutcome.values()]};
  }
  const actionCode = mode === "pitch" ? code : state[`${mode}_pitch`];
  const action = state.actions.find(item => item.code === actionCode);
  return {n: action?.n || 0, name: action?.name, branches: action?.transitions || []};
}

function destinations(branches) {
  const grouped = new Map();
  for (const branch of branches) {
    const id = branch.next ?? branch.outcome;
    const group = grouped.get(id) || {id, p: 0, next: branch.next, branches: []};
    group.p += branch.p;
    group.branches.push(branch);
    grouped.set(id, group);
  }
  return [...grouped.values()].sort((a, b) => b.p - a.p);
}

function arrow(path, p, kind, tip = true) {
  const attributes = {
    d: path, class: `graph-edge edge-${kind}`,
    "stroke-width": 1.2 + 4.2 * p,
  };
  if (tip) attributes["marker-end"] = `url(#arrow-${kind})`;
  return svg("path", attributes);
}

function countPath(from, to) {
  const {x, y} = from;
  if (from === to) {
    return [`M ${x - 36} ${y + 13} c -40 27 -18 66 12 15`, x - 38, y + 67];
  }
  const middleX = (from.x + to.x) / 2;
  const middleY = (from.y + to.y) / 2;
  if (from.x === to.x) {
    return [`M ${x} ${y + CARD.h / 2} V ${to.y - CARD.h / 2 - 2}`, x - 24, middleY];
  }
  return [`M ${x + CARD.w / 2} ${y} H ${to.x - CARD.w / 2 - 2}`, middleX, y - 14];
}

function drawEdges(graph, countNodes, groups, selected, allEndings) {
  const underlay = svg("g", {"aria-hidden": "true"});
  const overlay = svg("g", {"aria-hidden": "true"});
  for (const [count, edges] of Object.entries(groups)) {
    const active = count === selected;
    const source = countNodes[count];
    const terminalEdges = edges.filter(edge => !edge.next);
    const {x, y} = source;
    const lane = y + 55;
    const start = `M ${x + 22} ${y + CARD.h / 2} V ${lane - 9}`;
    if (active && terminalEdges.length) {
      const total = terminalEdges.reduce((sum, edge) => sum + edge.p, 0);
      overlay.append(arrow(`${start} q 0 9 9 9 H ${RAIL}`, total, "ending", false));
      overlay.append(svg("circle", {cx: RAIL, cy: lane, r: 3, class: "ending-junction"}));
    }
    for (const edge of edges) {
      if (edge.next) {
        const [path, tx, ty] = countPath(source, countNodes[edge.next]);
        const layer = active ? overlay : underlay;
        layer.append(arrow(path, edge.p, active ? "active" : "context"));
        if (active) layer.append(svg("text", {x: tx, y: ty, class: "edge-label"}, percent(edge.p)));
      } else if (active || allEndings) {
        const target = endingNodes[edge.id];
        const endX = target.x - ENDING.w / 2 - 3;
        const bendX = (RAIL + endX) / 2;
        const path = active
          ? `M ${RAIL} ${lane} C ${bendX} ${lane} ${bendX} ${target.y} ${endX} ${target.y}`
          : `M ${x + CARD.w / 2} ${y + 14} C ${x + 135} ${y + 47} ${RAIL} ${target.y} ${endX} ${target.y}`;
        (active ? overlay : underlay).append(arrow(path, edge.p, active ? "ending" : "context-ending"));
      }
    }
  }
  graph.append(underlay, overlay);
}

function drawGraph(distributions, groups, selected, allEndings, choose) {
  const graph = svg("svg", {viewBox: `0 0 ${WIDTH} ${HEIGHT}`, class: "chain-graph",
    role: "group", "aria-labelledby": "graph-title", "aria-describedby": "graph-desc"});
  graph.append(svg("title", {id: "graph-title"}, "Directed ball-strike count graph"),
    svg("desc", {id: "graph-desc"}, "Balls increase across columns and strikes down rows. Select a count to inspect its outgoing probabilities in the details table."));
  const defs = svg("defs");
  for (const kind of ["active", "ending", "context", "context-ending"]) {
    const marker = svg("marker", {id: `arrow-${kind}`, viewBox: "0 0 10 10", refX: 9, refY: 5,
      markerWidth: 8, markerHeight: 8, orient: "auto", markerUnits: "userSpaceOnUse"});
    marker.append(svg("path", {d: "M 0 0 L 10 5 L 0 10 z", class: `arrow-${kind}`}));
    defs.append(marker);
  }
  graph.append(defs);
  const countNodes = Object.fromEntries(Object.keys(distributions).map(count => {
    const [balls, strikes] = count.split("-").map(Number);
    return [count, {x: 99 + balls * 125, y: 108 + strikes * 114}];
  }));
  const decoration = svg("g", {"aria-hidden": "true"});
  decoration.append(svg("rect", {x: 630, y: 15, width: 194, height: 388, rx: 11, class: "ending-zone"}),
    svg("text", {x: 727, y: 42, class: "axis-ending"}, "PLATE APPEARANCE ENDS"));
  for (let balls = 0; balls < 4; balls++) {
    decoration.append(svg("text", {x: 99 + balls * 125, y: 44, class: "axis-label"}, `${balls} ${balls === 1 ? "ball" : "balls"}`));
  }
  for (let strikes = 0; strikes < 3; strikes++) {
    decoration.append(svg("text", {x: 14, y: 108 + strikes * 114, class: "axis-strike"}, `${strikes} ${strikes === 1 ? "strike" : "strikes"}`));
  }
  graph.append(decoration);
  drawEdges(graph, countNodes, groups, selected, allEndings);

  for (const [id, {x, y}] of Object.entries(endingNodes)) {
    const edge = groups[selected].find(edge => edge.id === id);
    const end = svg("g", {class: edge ? "graph-ending ending-reached" : "graph-ending"});
    const left = x - ENDING.w / 2;
    end.append(svg("rect", {x: left, y: y - ENDING.h / 2, width: ENDING.w, height: ENDING.h, rx: 6}),
      svg("text", {x: left + 11, y, class: "ending-label"}, endings[id]));
    if (edge) end.append(svg("text", {x: left + ENDING.w - 11, y, class: "ending-percent"}, percent(edge.p)));
    graph.append(end);
  }
  for (const [count, {x, y}] of Object.entries(countNodes)) {
    const {n} = distributions[count];
    const labelId = `graph-label-${count}`;
    const samplesId = `graph-samples-${count}`;
    const card = svg("g", {class: n ? "graph-count" : "graph-count graph-no-data",
      "data-count": count, tabindex: 0, role: "button", "aria-pressed": String(count === selected),
      "aria-labelledby": `${labelId} ${samplesId}`});
    card.append(svg("rect", {x: x - CARD.w / 2, y: y - CARD.h / 2, width: CARD.w, height: CARD.h, rx: 8}),
      svg("text", {x, y: y - 4, id: labelId, class: "graph-count-label"}, count.replace("-", "–")),
      document.createTextNode(" "),
      svg("text", {x, y: y + 14, id: samplesId, class: "graph-samples"}, n ? pitches(n) : "No samples"));
    card.addEventListener("click", () => choose(count));
    card.addEventListener("keydown", event => {
      if (event.key !== "Enter" && event.key !== " ") return;
      event.preventDefault();
      choose(count);
    });
    graph.append(card);
  }
  return graph;
}

function renderBranches(target, groups, count, choose) {
  const table = el("table", "chain-table");
  const head = table.createTHead().insertRow();
  for (const value of ["Destination", "Chance"]) {
    const label = el("th", "", value);
    label.scope = "col";
    head.append(label);
  }
  const body = table.createTBody();
  for (const {id, next, p, branches} of groups) {
    const row = body.insertRow();
    const cell = el("th");
    cell.scope = "row";
    const destination = !next ? el("strong", "", labels[id]) : next === count
      ? el("strong", "", `Stays at ${count}`) : el("button", "chain-destination", `Count ${next} →`);
    if (destination instanceof HTMLButtonElement) {
      destination.type = "button";
      destination.addEventListener("click", () => choose(next));
    }
    const breakdown = branches.map(branch => {
      if (!next) return pitches(branch.n);
      const chance = branches.length > 1 ? ` (${percent(branch.p)})` : "";
      return `${labels[branch.outcome]} · ${pitches(branch.n)}${chance}`;
    });
    cell.append(destination, ...breakdown.map(line => el("small", "", line)));
    row.append(cell, el("td", "", percent(p)));
  }
  target.replaceChildren(table);
}

export function createChain(chooseCount) {
  const byId = id => document.getElementById(id);
  const scroll = byId("chain-scroll");
  const mode = byId("chain-mode");
  const pitch = byId("chain-pitch");
  const allEdges = byId("chain-all-edges");
  const details = byId("chain-branches");
  const heading = byId("chain-count-title");
  let activeData, selected;

  function choose(count) {
    chooseCount(count);
    scroll.querySelector(`[data-count="${count}"]`)?.focus({preventScroll: true});
  }

  function draw() {
    const distributions = Object.fromEntries(Object.entries(activeData.states).map(([count, state]) =>
      [count, distribution(state, mode.value, pitch.value)]));
    const groups = Object.fromEntries(Object.entries(distributions).map(([count, {branches}]) =>
      [count, destinations(branches)]));
    byId("chain-pitch-field").hidden = mode.value !== "pitch";
    scroll.replaceChildren(drawGraph(distributions, groups, selected, allEdges.checked, choose));
    const {n, name} = distributions[selected];
    heading.textContent = `From ${selected}`;
    byId("chain-summary").textContent = name ? `${name} · ${pitches(n)}` : pitches(n);
    if (n) {
      renderBranches(details, groups[selected], selected, count => {
        chooseCount(count);
        heading.focus();
      });
    } else {
      const empty = {
        observed: "No modeled pitches at this count.",
        greedy: "No pitch at this count meets the policy sample minimum.",
        optimal: "No eligible pitch has a supported full-PA projection from this count.",
        pitch: "This pitch type has no observations at this count in the selected view.",
      };
      details.replaceChildren(el("p", "empty", empty[mode.value]));
    }
  }

  for (const input of [mode, pitch, allEdges]) input.addEventListener("change", draw);
  return (data, count, activePitch) => {
    if (activeData !== data) {
      const previous = pitch.value || activePitch;
      pitch.replaceChildren(...data.repertoire.map(item => new Option(item.name, item.code)));
      if (data.repertoire.some(item => item.code === previous)) pitch.value = previous;
      pitch.disabled = !data.repertoire.length;
    }
    activeData = data;
    selected = count;
    byId("chain-placeholder").hidden = true;
    byId("chain-controls").hidden = false;
    byId("chain-results").hidden = false;
    draw();
  };
}
