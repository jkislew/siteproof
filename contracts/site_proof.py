# v0.2.17
# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
SiteProof  construction milestone verification by validator consensus.

Owners and architects release progress payments on a contractor's word
and a site visit nobody can audit later. SiteProof registers a project
with 2-6 weighted acceptance checks (basis points summing to 10000)
and ready/review thresholds. The contractor submits a milestone with
public evidence URLs (progress report, inspection note, photo log);
GenLayer validators independently fetch the evidence and rate every
check's completion 0-100, or null when evidence does not settle it.

Consensus pins completion bands (weak/developing/solid/strong) per
check plus the identical gate outcome, so honest assessors within a
band agree. A deterministic gate derives completion_score and READY,
NEEDS_REVIEW, NOT_READY, or INCOMPLETE with the score withheld while
any check is unverified. The contractor may appeal once with new
evidence. Payment workflows read get_verdict; SiteProof custodies no
funds and never replaces licensed inspection or safety sign-off.
"""

import json
from dataclasses import dataclass
from datetime import datetime

from genlayer import *
import genlayer.gl as gl


@allow_storage
@dataclass
class Project:
    owner: str            # hex address of the project_name owner
    project_name: str          # project_name / round name
    checks_json: str    # JSON list of {"n", "text", "weight_bps"}
    ready_threshold: u256  # completion_score >= this -> READY
    review_threshold: u256  # >= this (and < pass) -> NEEDS_REVIEW
    milestones: u256         # milestones submitted against this project
    created_at: str


@allow_storage
@dataclass
class Milestone:
    project_id: u256
    contractor: str          # hex address (submitter; only they may appeal)
    title: str
    summary: str
    evidence_json: str    # JSON list of evidence URLs (grows on appeal)
    status: str           # OPEN | VERIFIED
    outcome: str          # "" | READY | NEEDS_REVIEW | NOT_READY | INCOMPLETE
    completion_score: u256  # 0-100, withheld (0) when INCOMPLETE
    completions_json: str      # JSON audit trail of per-check completions+notes
    unverified_json: str    # JSON list of unverified check numbers
    appeals: u256         # 0 or 1
    created_at: str
    verified_at: str        # "" until first verified


_OUT_READY = "READY"
_OUT_NEEDS_REVIEW = "NEEDS_REVIEW"
_OUT_NOT_READY = "NOT_READY"
_OUT_INCOMPLETE = "INCOMPLETE"

_MIN_CRITERIA = 2
_MAX_CRITERIA = 6
_MIN_EVIDENCE = 1
_MAX_EVIDENCE = 4
_MAX_COMBINED_EVIDENCE = 6
_MAX_PAGE_CHARS = 6000
_MAX_NOTE_CHARS = 240


def _addr_str(addr) -> str:
    if isinstance(addr, Address):
        return addr.as_hex
    return Address(addr).as_hex


def _parse_json_dict(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str):
        return {}
    first = raw.find("{")
    last = raw.rfind("}")
    if first == -1 or last == -1 or last < first:
        return {}
    try:
        parsed = json.loads(raw[first:last + 1])
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _parse_list(raw_json: str) -> list:
    parsed = _parse_json_dict('{"u": ' + raw_json + "}").get("u")
    return parsed if isinstance(parsed, list) else []


def _validate_url(url) -> str:
    if not isinstance(url, str):
        raise gl.vm.UserError("Evidence must be http(s) URLs.")
    cleaned = url.strip()
    if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
        raise gl.vm.UserError("Evidence must be http(s) URLs.")
    if len(cleaned) <= len("https://") or " " in cleaned:
        raise gl.vm.UserError("Evidence must be http(s) URLs.")
    return cleaned


def _band(completion) -> str:
    """Bucket a 0-100 completion; anything unsettled is 'unverified'."""
    if completion is None:
        return "unverified"
    try:
        value = int(completion)
    except Exception:
        return "unverified"
    if value < 0 or value > 100:
        return "unverified"
    if value >= 75:
        return "strong"
    if value >= 50:
        return "solid"
    if value >= 25:
        return "developing"
    return "weak"


def _gate(completions: list, checks: list, pass_t: int, review_t: int) -> tuple:
    """
    Deterministic outcome gate. `completions` is a list of
    {"n": int, "completion": int|None} covering checks by number
    (missing/invalid completions count as unverified). Returns
    (outcome, completion_score, unverified_numbers, bands_by_n).
    The weighted total is withheld (0) while any check is
    unverified, so a partial read can never masquerade as a completion.
    """
    weights = {int(c["n"]): int(c["weight_bps"]) for c in checks}
    by_n = {}
    for s in completions:
        try:
            n = int(s.get("n"))
        except Exception:
            continue
        if n in weights and n not in by_n:
            by_n[n] = s.get("completion")
    bands = {n: _band(by_n.get(n)) for n in weights}
    unverified = sorted(n for n, b in bands.items() if b == "unverified")
    if unverified:
        return _OUT_INCOMPLETE, 0, unverified, bands
    total = sum(int(by_n[n]) * weights[n] for n in weights) // 10000
    if total >= pass_t:
        outcome = _OUT_READY
    elif total >= review_t:
        outcome = _OUT_NEEDS_REVIEW
    else:
        outcome = _OUT_NOT_READY
    return outcome, total, [], bands


def _today_iso() -> str:
    return datetime.now().astimezone().date().isoformat()


class SiteProof(gl.Contract):
    projects: TreeMap[str, Project]
    milestones: TreeMap[str, Milestone]
    next_project_id: u256
    next_milestone_id: u256

    def __init__(self) -> None:
        self.next_project_id = u256(1)
        self.next_milestone_id = u256(1)

    # ------------------------------------------------------------------
    # Project registration
    # ------------------------------------------------------------------

    @gl.public.write
    def register_project(
        self,
        project_name: str,
        checks_json: str,
        ready_threshold: u256,
        review_threshold: u256,
    ) -> u256:
        """
        Register an immutable verification project owned by the caller.
        `checks_json` is a JSON list of 2-6 objects
        {"text": "...", "weight_bps": 4000}; weights must sum to
        exactly 10000. Thresholds are weighted-total cut-offs with
        1 <= review < pass <= 100. Returns the project id.
        """
        owner = _addr_str(gl.message.sender_address)
        clean_project_name = project_name.strip() if isinstance(project_name, str) else ""
        if len(clean_project_name) < 3 or len(clean_project_name) > 120:
            raise gl.vm.UserError("Program must be 3 to 120 characters.")
        pass_t = int(ready_threshold)
        review_t = int(review_threshold)
        if not (1 <= review_t < pass_t <= 100):
            raise gl.vm.UserError(
                "Thresholds must satisfy 1 <= review < pass <= 100."
            )
        raw_checks = _parse_list(checks_json)
        if len(raw_checks) < _MIN_CRITERIA or len(raw_checks) > _MAX_CRITERIA:
            raise gl.vm.UserError("Provide 2 to 6 checks as a JSON list.")
        checks = []
        seen_texts = set()
        total_weight = 0
        for i, item in enumerate(raw_checks):
            if not isinstance(item, dict):
                raise gl.vm.UserError("Each check must be an object.")
            text = str(item.get("text", "")).strip()
            if len(text) < 10 or len(text) > 300:
                raise gl.vm.UserError(
                    "Check text must be 10 to 300 characters."
                )
            if text.lower() in seen_texts:
                raise gl.vm.UserError("Duplicate check text.")
            seen_texts.add(text.lower())
            try:
                weight = int(item.get("weight_bps"))
            except Exception:
                raise gl.vm.UserError("Check weight_bps must be an integer.")
            if weight < 1 or weight > 10000:
                raise gl.vm.UserError("Check weight_bps must be 1 to 10000.")
            total_weight += weight
            checks.append({"n": i + 1, "text": text, "weight_bps": weight})
        if total_weight != 10000:
            raise gl.vm.UserError("Check weights must sum to 10000 bps.")

        project_id = int(self.next_project_id)
        self.projects[str(project_id)] = Project(
            owner=owner,
            project_name=clean_project_name,
            checks_json=json.dumps(checks),
            ready_threshold=u256(pass_t),
            review_threshold=u256(review_t),
            milestones=u256(0),
            created_at=_today_iso(),
        )
        self.next_project_id = u256(project_id + 1)
        return u256(project_id)

    # ------------------------------------------------------------------
    # Entries
    # ------------------------------------------------------------------

    @gl.public.write
    def submit_milestone(
        self, project_id: u256, title: str, summary: str, evidence_json: str
    ) -> u256:
        """
        Submit an milestone against a project. The caller is recorded as
        the contractor (only they may appeal). `evidence_json` is a JSON
        list of 1-4 public evidence URLs. The milestone starts OPEN;
        anyone may then call verify_milestone.
        """
        project = self._get_project(int(project_id))
        contractor = _addr_str(gl.message.sender_address)
        clean_title = title.strip() if isinstance(title, str) else ""
        if len(clean_title) < 3 or len(clean_title) > 120:
            raise gl.vm.UserError("Title must be 3 to 120 characters.")
        clean_summary = summary.strip() if isinstance(summary, str) else ""
        if len(clean_summary) < 20 or len(clean_summary) > 1000:
            raise gl.vm.UserError("Summary must be 20 to 1000 characters.")
        raw_evidence = _parse_list(evidence_json)
        if len(raw_evidence) < _MIN_EVIDENCE or len(raw_evidence) > _MAX_EVIDENCE:
            raise gl.vm.UserError("Provide 1 to 4 evidence URLs as a JSON list.")
        evidence = []
        for url in raw_evidence:
            cleaned = _validate_url(url)
            if cleaned in evidence:
                raise gl.vm.UserError("Duplicate evidence URL.")
            evidence.append(cleaned)

        milestone_id = int(self.next_milestone_id)
        self.milestones[str(milestone_id)] = Milestone(
            project_id=u256(int(project_id)),
            contractor=contractor,
            title=clean_title,
            summary=clean_summary,
            evidence_json=json.dumps(evidence),
            status="OPEN",
            outcome="",
            completion_score=u256(0),
            completions_json="[]",
            unverified_json="[]",
            appeals=u256(0),
            created_at=_today_iso(),
            verified_at="",
        )
        self.next_milestone_id = u256(milestone_id + 1)
        project.milestones = u256(int(project.milestones) + 1)
        self.projects[str(int(project_id))] = project
        return u256(milestone_id)

    @gl.public.write
    def verify_milestone(self, milestone_id: u256) -> None:
        """
        Completion an OPEN milestone: validators fetch the evidence, completion
        every check, and the deterministic gate derives the
        weighted total and outcome. Anyone may call this; the result
        depends only on the registered project and the evidence.
        """
        milestone = self._get_milestone(int(milestone_id))
        if milestone.status != "OPEN":
            raise gl.vm.UserError("Only OPEN milestones can be verified.")
        self._completion(int(milestone_id), milestone)

    @gl.public.write
    def appeal_milestone(self, milestone_id: u256, extra_evidence_json: str) -> None:
        """
        Appeal a VERIFIED milestone exactly once. Only the contractor may
        appeal, with 1-2 genuinely new evidence URLs; the milestone is
        immediately re-verified over the combined evidence and that
        second result is final.
        """
        milestone = self._get_milestone(int(milestone_id))
        sender = _addr_str(gl.message.sender_address)
        if sender != milestone.contractor:
            raise gl.vm.UserError("Only the contractor may appeal.")
        if milestone.status != "VERIFIED" or int(milestone.appeals) >= 1:
            raise gl.vm.UserError("Milestone cannot be appealed (again).")
        raw_extra = _parse_list(extra_evidence_json)
        if len(raw_extra) < 1 or len(raw_extra) > 2:
            raise gl.vm.UserError("Provide 1 to 2 new evidence URLs.")
        existing = json.loads(milestone.evidence_json)
        extra = []
        for url in raw_extra:
            cleaned = _validate_url(url)
            if cleaned in existing or cleaned in extra:
                raise gl.vm.UserError("Appeal evidence must be new URLs.")
            extra.append(cleaned)
        if len(existing) + len(extra) > _MAX_COMBINED_EVIDENCE:
            raise gl.vm.UserError("An milestone can carry at most 6 evidence URLs.")
        milestone.evidence_json = json.dumps(existing + extra)
        milestone.appeals = u256(1)
        milestone.status = "OPEN"
        self.milestones[str(int(milestone_id))] = milestone
        self._completion(int(milestone_id), milestone)

    # ------------------------------------------------------------------
    # Views
    # ------------------------------------------------------------------

    @gl.public.view
    def get_project(self, project_id: u256) -> dict:
        r = self._get_project(int(project_id))
        return {
            "id": int(project_id),
            "owner": r.owner,
            "project_name": r.project_name,
            "checks": json.loads(r.checks_json),
            "ready_threshold": int(r.ready_threshold),
            "review_threshold": int(r.review_threshold),
            "milestones": int(r.milestones),
            "created_at": r.created_at,
        }

    @gl.public.view
    def get_milestone(self, milestone_id: u256) -> dict:
        e = self._get_milestone(int(milestone_id))
        return {
            "id": int(milestone_id),
            "project_id": int(e.project_id),
            "contractor": e.contractor,
            "title": e.title,
            "summary": e.summary,
            "evidence": json.loads(e.evidence_json),
            "status": e.status,
            "outcome": e.outcome,
            "completion_score": int(e.completion_score),
            "completions": json.loads(e.completions_json),
            "unverified": json.loads(e.unverified_json),
            "appeals": int(e.appeals),
            "created_at": e.created_at,
            "verified_at": e.verified_at,
        }

    @gl.public.view
    def get_verdict(self, milestone_id: u256) -> dict:
        """
        The one-call integration point: outcome + completion_score for
        payout/board contracts to branch on. `completion_score` is 0
        while OPEN or INCOMPLETE  never a partial completion.
        """
        e = self._get_milestone(int(milestone_id))
        return {
            "status": e.status,
            "outcome": e.outcome,
            "completion_score": int(e.completion_score),
            "unverified": json.loads(e.unverified_json),
            "final": e.status == "VERIFIED" and int(e.appeals) >= 1,
        }

    @gl.public.view
    def get_counts(self) -> dict:
        return {
            "projects": int(self.next_project_id) - 1,
            "milestones": int(self.next_milestone_id) - 1,
        }

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _get_project(self, project_id: int) -> Project:
        if str(project_id) not in self.projects:
            raise gl.vm.UserError("Unknown project id.")
        return self.projects[str(project_id)]

    def _get_milestone(self, milestone_id: int) -> Milestone:
        if str(milestone_id) not in self.milestones:
            raise gl.vm.UserError("Unknown milestone id.")
        return self.milestones[str(milestone_id)]

    def _completion(self, milestone_id: int, milestone: Milestone) -> None:
        project = self._get_project(int(milestone.project_id))
        checks = json.loads(project.checks_json)
        evidence = json.loads(milestone.evidence_json)
        result = _parse_json_dict(
            self._evaluate(project, checks, milestone, evidence)
        )
        completions = result.get("completions")
        if not isinstance(completions, list):
            completions = []
        outcome, total, unverified, _bands = _gate(
            completions, checks,
            int(project.ready_threshold), int(project.review_threshold),
        )
        milestone.status = "VERIFIED"
        milestone.outcome = outcome
        milestone.completion_score = u256(total)
        milestone.completions_json = json.dumps(completions, sort_keys=True)
        milestone.unverified_json = json.dumps(unverified)
        milestone.verified_at = _today_iso()
        self.milestones[str(milestone_id)] = milestone

    def _evaluate(
        self, project: Project, checks: list, milestone: Milestone, evidence: list
    ) -> str:
        """
        Equivalence rule: leader fetches evidence and completions every
        check; each validator independently re-fetches and
        re-completions. The leader stands only if per-check bands AND
        the gate-derived outcome are identical. Exact completions and
        notes are audit trail; bands are what funding moves on, so
        honest completionrs within a band still reach consensus.
        """

        def assess() -> str:
            pages = []
            for url in evidence:
                try:
                    content = gl.nondet.web.render(url, mode="text") or ""
                except Exception:
                    content = ""
                pages.append(
                    "<evidence url=\"" + url + "\">\n"
                    + content[:_MAX_PAGE_CHARS]
                    + "\n</evidence>"
                )
            checks_lines = "\n".join(
                str(c["n"]) + ". " + c["text"]
                + " (weight " + str(c["weight_bps"]) + " bps)"
                for c in checks
            )
            task = f"""
You are a construction milestone verification worker. Completion EACH numbered check
0-100 against the evidence pages only. Do not use outside knowledge.
- 75-100: evidence strongly satisfies the check.
- 50-74: evidence solidly satisfies it with gaps.
- 25-49: evidence partially addresses it.
- 0-24: evidence shows it is barely or not addressed.
- null: the evidence does not settle the check at all
  (including unreadable or irrelevant pages). When in doubt, null 
  an unverified check is honest, a guessed completion is not.

### Program
{project.project_name}
Criteria:
{checks_lines}

### Milestone
Title: {milestone.title}
Summary: {milestone.summary}

### Evidence fetched from the submitted URLs
{chr(10).join(pages)}

### Output format (valid JSON only, no other text)
{{
    "completions": [
        {{"n": 1, "completion": 80, "note": "<one short evidence note>"}}
    ]
}}
Include exactly one milestone per check number; use null for completion
when the evidence does not settle that check.
"""
            parsed = _parse_json_dict(gl.nondet.exec_prompt(task))
            raw = parsed.get("completions", [])
            by_n = {}
            if isinstance(raw, list):
                for item in raw:
                    if isinstance(item, dict):
                        try:
                            by_n[int(item.get("n"))] = item
                        except Exception:
                            continue
            completions = []
            for c in checks:
                item = by_n.get(int(c["n"]), {})
                raw_completion = item.get("completion")
                band = _band(raw_completion)
                completions.append(
                    {
                        "n": int(c["n"]),
                        "completion": None if band == "unverified" else int(raw_completion),
                        "band": band,
                        "note": str(item.get("note", ""))[:_MAX_NOTE_CHARS],
                    }
                )
            outcome, total, unverified, bands = _gate(
                completions, checks,
                int(project.ready_threshold), int(project.review_threshold),
            )
            return json.dumps(
                {
                    "outcome": outcome,
                    "completion_score": total,
                    "unverified": unverified,
                    "bands": {str(n): b for n, b in bands.items()},
                    "completions": completions,
                },
                sort_keys=True,
            )

        def validator(leader_result: gl.vm.Result) -> bool:
            if not isinstance(leader_result, gl.vm.Return):
                return False
            leader = _parse_json_dict(leader_result.calldata)
            if not leader or "bands" not in leader:
                return False
            leader_completions = leader.get("completions")
            if not isinstance(leader_completions, list):
                return False
            # Steward fix: never trust leader-supplied outcome/bands labels.
            # Run the gate on the leader's own per-check completions inside
            # the validator, require the labels to match that derivation,
            # then compare the derived outcome/bands (not the labels) with
            # this validator's independent assessment. This rejects a leader
            # whose labels match the validator while its completions are
            # inconsistent with both (which get_verdict would otherwise
            # expose as a different verdict).
            derived_outcome, _t, derived_unverified, derived_bands = _gate(
                leader_completions, checks,
                int(project.ready_threshold), int(project.review_threshold),
            )
            derived_bands_str = {str(n): b for n, b in derived_bands.items()}
            if leader.get("outcome") != derived_outcome:
                return False
            if leader.get("bands") != derived_bands_str:
                return False
            if leader.get("unverified") != derived_unverified:
                return False
            try:
                mine = _parse_json_dict(assess())
            except Exception:
                return False
            mine_completions = mine.get("completions")
            if not isinstance(mine_completions, list):
                return False
            mine_outcome, _mt, _mu, mine_bands = _gate(
                mine_completions, checks,
                int(project.ready_threshold), int(project.review_threshold),
            )
            if derived_outcome != mine_outcome:
                return False
            return derived_bands == mine_bands

        return str(gl.vm.run_nondet_unsafe(assess, validator))
