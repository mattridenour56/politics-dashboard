"""Issue alignment and issue allies (math only; no downloads, no AI).

Inputs:
  - ai/issue_map.json  which bills, roll calls and caucuses belong to each issue, and which
                       side of each is "pro" (written monthly by the Claude task; shape in docs/DATA.md)
  - votes/{chamber}-{congress}.json, bills/{congress}.json, config/caucuses.yaml
  - config/issues.yaml (pro_means / con_means labels), config/scoring.yaml -> allies (every weight)

For each issue and each current member of Congress:
  - alignment: share of their issue actions that went the issue's "pro" way (scoring.alignment)
  - allies:    the other members who most often did the same things (scoring.ally_score)

pipeline/fetchers/allies.py calls compute() and writes allies/{id}.json + allies/summary.json.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta

import scoring


def _in_window(day: str | None, cutoff: str) -> bool:
    return bool(day) and day[:10] >= cutoff


def compute(people: list[dict], issue_map: dict, issues_cfg: list[dict], vote_files: dict[str, dict],
            bills_by_id: dict[str, dict], caucuses: list[dict], cfg: dict, today: date) -> tuple[dict, dict]:
    """Returns (per_person, summary). per_person[id] = list of per-issue dicts."""
    al = cfg.get("allies", {})
    cutoff = (today - timedelta(days=int(al.get("window_days", 730)))).isoformat()
    top_n = int(al.get("top_n", 10))
    pids = [p["id"] for p in people]
    pid_set = set(pids)
    party = {p["id"]: p.get("party") for p in people}
    caucus_members = {c["id"]: {str(m) for m in c.get("members") or []} for c in caucuses}
    caucus_name = {c["id"]: c.get("name", c["id"]) for c in caucuses}
    vote_index: dict[str, tuple[dict, dict]] = {}
    for vf in vote_files.values():
        cols = [m["id"] for m in vf.get("members") or []]
        for v in vf.get("votes") or []:
            vote_index[v["id"]] = (v, {"cols": cols})

    per_person: dict[str, list[dict]] = {pid: [] for pid in pids}
    summary_issues, summary_members = [], defaultdict(dict)
    mapped_all = issue_map.get("issues") or {}

    for issue in issues_cfg:
        iid = issue["id"]
        m = mapped_all.get(iid) or {}
        # ---- votes: pid -> {vote id: "Y"/"N"}; voters[vid][pos] = set of pids
        my_votes: dict[str, dict[str, str]] = defaultdict(dict)
        voters: dict[str, dict[str, set]] = {}
        pro_pos: dict[str, str] = {}
        used_votes = []
        for mv in m.get("votes") or []:
            hit = vote_index.get(mv.get("id"))
            if not hit or mv.get("proPosition") not in ("Y", "N"):
                continue
            v, meta = hit
            if not _in_window(v.get("date"), cutoff):
                continue
            used_votes.append(v["id"])
            pro_pos[v["id"]] = mv["proPosition"]
            voters[v["id"]] = {"Y": set(), "N": set()}
            pos_str = v.get("positions") or ""
            for i, pid in enumerate(meta["cols"]):
                pos = pos_str[i] if i < len(pos_str) else "."
                if pos in ("Y", "N") and pid in pid_set:
                    my_votes[pid][v["id"]] = pos
                    voters[v["id"]][pos].add(pid)
        # ---- bills: participants (sponsor + cosponsors) per bill
        my_bills: dict[str, dict[str, str]] = defaultdict(dict)
        bill_people: dict[str, set] = {}
        used_bills = []
        for mb in m.get("bills") or []:
            b = bills_by_id.get(mb.get("id"))
            if not b or mb.get("stance") not in ("pro", "con"):
                continue
            if not (_in_window(b.get("introduced"), cutoff) or _in_window((b.get("latestAction") or {}).get("date"), cutoff)):
                continue
            used_bills.append(b["id"])
            who = {x for x in [b.get("sponsor"), *(b.get("cosponsors") or [])] if x in pid_set}
            bill_people[b["id"]] = who
            for pid in who:
                my_bills[pid][b["id"]] = mb["stance"]
        # ---- caucuses
        my_caucuses: dict[str, dict[str, str]] = defaultdict(dict)
        used_caucuses = []
        for mc in m.get("caucuses") or []:
            cid = mc.get("id")
            if cid not in caucus_members or mc.get("stance") not in ("pro", "con"):
                continue
            used_caucuses.append(cid)
            for pid in caucus_members[cid] & pid_set:
                my_caucuses[pid][cid] = mc["stance"]

        scores_by_party: dict[str, list[float]] = defaultdict(list)
        for pid in pids:
            mv, mb, mc = my_votes.get(pid, {}), my_bills.get(pid, {}), my_caucuses.get(pid, {})
            vp = sum(1 for vid, pos in mv.items() if pos == pro_pos[vid])
            bp = sum(1 for s in mb.values() if s == "pro")
            cp = sum(1 for s in mc.values() if s == "pro")
            align = scoring.alignment(vp, len(mv), bp, len(mb), cp, len(mc), cfg)
            summary_members[pid][iid] = align["score"]
            if align["score"] is not None and party.get(pid):
                scores_by_party[party[pid]].append(align["score"])

            # allies
            agree, both, sb, sc = Counter(), Counter(), Counter(), Counter()
            for vid, pos in mv.items():
                agree.update(voters[vid][pos])
                both.update(voters[vid]["Y"])
                both.update(voters[vid]["N"])
            for bid in mb:
                sb.update(bill_people[bid])
            for cid in mc:
                sc.update(caucus_members[cid] & pid_set)
            cands = (set(agree) | set(sb) | set(sc)) - {pid}
            ranked = []
            for o in cands:
                s = scoring.ally_score(agree[o], len(mv), sb[o], len(mb), sc[o], len(mc), cfg)
                if s is None:
                    continue
                shared_b = sorted(b for b in mb if o in bill_people[b])
                shared_c = sorted(c for c in mc if o in caucus_members[c])
                why = []
                if both[o]:
                    why.append(f"voted the same way on {agree[o]} of {both[o]} issue votes they both cast")
                if shared_b:
                    why.append(f"(co)sponsored {len(shared_b)} of the same issue bill{'s' if len(shared_b) != 1 else ''}")
                if shared_c:
                    why.append("both in " + ", ".join(caucus_name[c] for c in shared_c))
                ranked.append({"id": o, "score": s, "agree": agree[o], "bothVoted": both[o],
                               "sharedBills": shared_b, "sharedCaucuses": shared_c,
                               "why": "; ".join(why).capitalize() + "."})
            ranked.sort(key=lambda r: (-r["score"], -r["agree"], r["id"]))
            per_person[pid].append({
                "id": iid, "name": issue.get("name"), "proMeans": issue.get("pro_means"), "conMeans": issue.get("con_means"),
                "alignment": align,
                "activity": {
                    "votes": [{"id": vid, "position": pos, "pro": pos == pro_pos[vid]} for vid, pos in mv.items()],
                    "bills": [{"id": bid, "stance": s} for bid, s in mb.items()],
                    "caucuses": [{"id": cid, "stance": s} for cid, s in mc.items()],
                },
                "allies": ranked[:top_n],
            })
        summary_issues.append({
            "id": iid, "name": issue.get("name"), "proMeans": issue.get("pro_means"), "conMeans": issue.get("con_means"),
            "counted": {"votes": len(used_votes), "bills": len(used_bills), "caucuses": len(used_caucuses)},
            "mapped": {"votes": len(m.get("votes") or []), "bills": len(m.get("bills") or []),
                       "caucuses": len(m.get("caucuses") or [])},
            "byParty": {pt: {"members": len(v), "average": round(sum(v) / len(v), 1)} for pt, v in sorted(scores_by_party.items())},
        })
    return per_person, {"issues": summary_issues, "members": dict(summary_members)}
