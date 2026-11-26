"""Estimate count transitions and solve the finite-state plate-appearance model."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from common import write_json


COUNTS = [f"{balls}-{strikes}" for balls in range(4) for strikes in range(3)]
ENDINGS = ("strikeout", "in_play_out", "hit", "walk", "hit_by_pitch", "other")
REWARDS = {"ball": -1, "strike": 1, "strikeout": 5, "in_play_out": 5,
           "hit": -5, "walk": -3, "hit_by_pitch": -3, "other": 0}


def transition(balls, strikes, outcome):
    if outcome == "ball":
        return f"{balls + 1}-{strikes}", REWARDS[outcome]
    if outcome == "strike":
        return f"{balls}-{strikes + 1}", REWARDS[outcome]
    if outcome == "foul":
        return f"{balls}-{min(strikes + 1, 2)}", int(strikes < 2)
    return None, REWARDS[outcome]


def make_transitions(balls, strikes, outcomes):
    samples = sum(outcomes.values())
    result = []
    for outcome, size in outcomes.most_common():
        next_count, reward = transition(balls, strikes, outcome)
        result.append({"outcome": outcome, "n": size, "p": size / samples,
                       "next": next_count, "reward": reward})
    return result


def project(count, branches, continuation, repeat=False):
    """Evaluate one action, or analytically sum its self-loops under a fixed policy."""
    if not branches:
        return None
    endings = dict.fromkeys(ENDINGS, 0.0)
    reward = 0.0
    pitches = 1.0
    escape = 0.0
    for branch in branches:
        next_count, probability = branch["next"], branch["p"]
        reward += probability * branch["reward"]
        if repeat and next_count == count:
            continue
        escape += probability
        if next_count is None:
            endings[branch["outcome"]] += probability
            continue
        next_value = continuation.get(next_count)
        if next_value is None:
            return None
        reward += probability * next_value["reward"]
        pitches += probability * next_value["pitches"]
        for outcome, value in next_value["outcomes"].items():
            endings[outcome] += probability * value
    if not escape:
        return None
    scale = escape if repeat else 1.0
    return {"reward": reward / scale, "pitches": pitches / scale,
            "outcomes": {outcome: value / scale for outcome, value in endings.items()}}


def fit(pitches, minimum):
    by_count = defaultdict(lambda: defaultdict(Counter))
    names = defaultdict(Counter)
    for pitch in pitches:
        by_count[f"{pitch['balls']}-{pitch['strikes']}"][pitch["type"]][pitch["outcome"]] += 1
        names[pitch["type"]][pitch["name"]] += 1

    repertoire = {code: {"code": code, "name": labels.most_common(1)[0][0], "n": sum(labels.values())}
                  for code, labels in names.items()}
    observed, greedy, optimal = {}, {}, {}
    states = {}
    for count in reversed(COUNTS):
        balls, strikes = map(int, count.split("-"))
        count_outcomes = Counter()
        for outcomes in by_count[count].values():
            count_outcomes.update(outcomes)
        total = sum(count_outcomes.values())
        actions = []
        for code, outcomes in by_count[count].items():
            size = sum(outcomes.values())
            branches = make_transitions(balls, strikes, outcomes)
            actions.append({"code": code, "name": repertoire[code]["name"], "n": size,
                            "usage": size / total, "eligible": size >= minimum,
                            "immediate": sum(branch["p"] * branch["reward"] for branch in branches),
                            "transitions": branches})
        actions.sort(key=lambda action: (-action["n"], action["code"]))

        # Count increases on every nonterminal transition except an ordinary two-strike foul.
        # For one candidate action, divide its downstream value by the chance of leaving
        # the count. The largest such value solves the Bellman equation at this count.
        observed[count] = project(count, make_transitions(balls, strikes, count_outcomes), observed, repeat=True)
        eligible = [action for action in actions if action["eligible"]]
        greedy_choice = max(eligible, key=lambda action: action["immediate"], default=None)
        greedy[count] = project(count, greedy_choice["transitions"], greedy, repeat=True) if greedy_choice else None
        best_action, best_value = None, None
        for action in eligible:
            value = project(count, action["transitions"], optimal, repeat=True)
            if value is not None and (best_value is None or value["reward"] > best_value["reward"] + 1e-12):
                best_action, best_value = action, value
        optimal[count] = best_value
        for action in actions:
            action["pa"] = project(count, action["transitions"], optimal)
        states[count] = {
            "n": total, "actions": actions, "observed": observed[count],
            "greedy": greedy[count], "optimal": optimal[count],
            "greedy_pitch": greedy_choice["code"] if greedy_choice else None,
            "optimal_pitch": best_action["code"] if best_action else None,
        }

    return {"n": len(pitches), "repertoire": sorted(repertoire.values(), key=lambda p: (-p["n"], p["code"])),
            "states": {count: states[count] for count in COUNTS}}


def build_model(cleaned, minimum=10):
    if not 1 <= minimum <= 1000:
        raise ValueError("Minimum samples must be from 1 to 1000.")
    by_year = defaultdict(list)
    for pitch in cleaned["pitches"]:
        by_year[pitch["season"]].append(pitch)
    return {
        "pitcher": cleaned["pitcher"], "audit": cleaned["audit"], "minimum": minimum,
        "datasets": {"all": fit(cleaned["pitches"], minimum),
                     **{str(audit["season"]): fit(by_year[audit["season"]], minimum)
                        for audit in cleaned["audit"]}},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cleaned", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--min-samples", type=int, default=10)
    args = parser.parse_args()
    try:
        with args.cleaned.open(encoding="utf-8") as stream:
            cleaned = json.load(stream)
        write_json(args.output, build_model(cleaned, args.min_samples))
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")
    print(args.output)


if __name__ == "__main__":
    main()
