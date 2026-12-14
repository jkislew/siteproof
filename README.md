# SiteProof

Construction milestone verification by GenLayer validator consensus.
Owners register weighted acceptance checks; contractors submit public
evidence; validators independently fetch it and rate completion per
check; a deterministic gate returns READY, NEEDS_REVIEW, NOT_READY, or
INCOMPLETE. Appeal once with new evidence. No custody; not a substitute
for licensed inspection or safety sign-off.

Live app: https://jkislew.github.io/siteproof/
Contract: `0xCB43792277795bd61903e47819334441A121b6F2` on StudioNet.

## Run tests
```bash
python3 -m venv .venv
.venv/bin/pip install "genlayer-test==0.29.2"
.venv/bin/python -m pytest tests/ -v
```
10 Direct Mode tests cover registration, validation, gate outcomes,
unverified checks withholding the score, band equivalence, appeal, and
double-verification rejection.

## API
register_project(name, checks_json, ready_threshold, review_threshold)
submit_milestone(project_id, title, summary, evidence_json)
verify_milestone(id), appeal_milestone(id, extra_evidence_json)
get_project(id), get_milestone(id), get_verdict(id), get_counts()
