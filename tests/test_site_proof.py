"""Direct-mode tests for SiteProof. Run: .venv/bin/python -m pytest tests/ -v"""

import json

CONTRACT = "contracts/site_proof.py"
URL_A = "https://github.com/example/project"
URL_B = "https://demo.example.com/app"
URL_C = "https://github.com/example/project/releases"

CRITERIA = json.dumps([
    {"text": "Working software demonstrated end to end", "weight_bps": 4000},
    {"text": "Documentation a new builder can follow", "weight_bps": 3000},
    {"text": "Tests covering the core logic paths", "weight_bps": 3000},
])
SUMMARY = "A working demo with full docs and a test suite for the core logic."


def _completions(*pairs):
    return json.dumps({"completions": [
        {"n": n, "completion": s, "note": "evidence note"} for n, s in pairs
    ]})


STRONG = _completions((1, 90), (2, 80), (3, 85))       # total 86 -> READY
SOLID = _completions((1, 60), (2, 55), (3, 65))        # total 60 -> NEEDS_REVIEW
WEAK = _completions((1, 20), (2, 30), (3, 10))         # total 20 -> NOT_READY
PARTIAL = _completions((1, 90), (2, None), (3, 85))    # INCOMPLETE
GARBAGE = json.dumps({"completions": [{"n": 1, "completion": "great"}]})


def setup_milestone(direct_vm, direct_deploy, contractor):
    contract = direct_deploy(CONTRACT)
    rid = contract.register_project("Example Grant Round 1", CRITERIA, 75, 50)
    assert rid == 1
    with direct_vm.prank(contractor):
        eid = contract.submit_milestone(
            1, "Example Project", SUMMARY, json.dumps([URL_A, URL_B]))
    assert eid == 1
    return contract


def mock_pages(direct_vm):
    for host in (r"github\.com", r"demo\.example\.com"):
        direct_vm.mock_web(host, {
            "method": "GET", "status": 200,
            "body": "Working demo, README with setup steps, 42 tests passing.",
        })


def test_register_and_views(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    rid = contract.register_project("Example Grant Round 1", CRITERIA, 75, 50)
    assert rid == 1
    r = contract.get_project(1)
    assert r["project_name"] == "Example Grant Round 1"
    assert [c["n"] for c in r["checks"]] == [1, 2, 3]
    assert sum(c["weight_bps"] for c in r["checks"]) == 10000
    assert contract.get_counts() == {"projects": 1, "milestones": 0}


def test_register_validation(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    with direct_vm.expect_revert("sum to 10000"):
        contract.register_project("Example Grant Round 1", json.dumps([
            {"text": "Working software demonstrated end to end", "weight_bps": 4000},
            {"text": "Documentation a new builder can follow", "weight_bps": 3000},
        ]), 75, 50)
    with direct_vm.expect_revert("review < pass"):
        contract.register_project("Example Grant Round 1", CRITERIA, 50, 75)
    with direct_vm.expect_revert("2 to 6 checks"):
        contract.register_project("Example Grant Round 1", json.dumps([
            {"text": "Working software demonstrated end to end", "weight_bps": 10000},
        ]), 75, 50)
    assert contract.get_counts()["projects"] == 0


def test_pass_completion_score(direct_vm, direct_deploy, direct_bob):
    contract = setup_milestone(direct_vm, direct_deploy, direct_bob)
    mock_pages(direct_vm)
    direct_vm.mock_llm(r"construction milestone verification worker", STRONG)
    contract.verify_milestone(1)
    # (90*4000 + 80*3000 + 85*3000) / 10000 = 85.5 -> floor 85
    assert contract.get_verdict(1) == {
        "status": "VERIFIED", "outcome": "READY", "completion_score": 85,
        "unverified": [], "final": False}
    assert direct_vm.run_validator() is True


def test_review_and_fail(direct_vm, direct_deploy, direct_bob):
    contract = setup_milestone(direct_vm, direct_deploy, direct_bob)
    mock_pages(direct_vm)
    direct_vm.mock_llm(r"construction milestone verification worker", SOLID)
    contract.verify_milestone(1)
    r = contract.get_verdict(1)
    assert r["outcome"] == "NEEDS_REVIEW" and r["completion_score"] == 60


def test_fail_outcome(direct_vm, direct_deploy, direct_bob):
    contract = setup_milestone(direct_vm, direct_deploy, direct_bob)
    mock_pages(direct_vm)
    direct_vm.mock_llm(r"construction milestone verification worker", WEAK)
    contract.verify_milestone(1)
    r = contract.get_verdict(1)
    assert r["outcome"] == "NOT_READY" and r["completion_score"] == 20


def test_unverified_withholds_total(direct_vm, direct_deploy, direct_bob):
    contract = setup_milestone(direct_vm, direct_deploy, direct_bob)
    mock_pages(direct_vm)
    direct_vm.mock_llm(r"construction milestone verification worker", PARTIAL)
    contract.verify_milestone(1)
    r = contract.get_verdict(1)
    assert r["outcome"] == "INCOMPLETE"
    assert r["completion_score"] == 0 and r["unverified"] == [2]


def test_garbage_completions_never_pass(direct_vm, direct_deploy, direct_bob):
    contract = setup_milestone(direct_vm, direct_deploy, direct_bob)
    mock_pages(direct_vm)
    direct_vm.mock_llm(r"construction milestone verification worker", GARBAGE)
    contract.verify_milestone(1)
    r = contract.get_verdict(1)
    assert r["outcome"] == "INCOMPLETE" and r["unverified"] == [1, 2, 3]


def test_validator_band_equivalence(direct_vm, direct_deploy, direct_bob):
    # Same bands, different exact completions -> consensus holds.
    contract = setup_milestone(direct_vm, direct_deploy, direct_bob)
    mock_pages(direct_vm)
    direct_vm.mock_llm(r"construction milestone verification worker", STRONG)
    contract.verify_milestone(1)
    direct_vm.clear_mocks()
    mock_pages(direct_vm)
    direct_vm.mock_llm(r"construction milestone verification worker",
                       _completions((1, 78), (2, 99), (3, 76)))
    assert direct_vm.run_validator() is True
    # Different band on one check -> consensus breaks.
    direct_vm.clear_mocks()
    mock_pages(direct_vm)
    direct_vm.mock_llm(r"construction milestone verification worker",
                       _completions((1, 90), (2, 40), (3, 85)))
    assert direct_vm.run_validator() is False


def test_appeal_once_by_contractor_only(
        direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = setup_milestone(direct_vm, direct_deploy, direct_bob)
    mock_pages(direct_vm)
    direct_vm.mock_llm(r"construction milestone verification worker", WEAK)
    contract.verify_milestone(1)
    assert contract.get_verdict(1)["outcome"] == "NOT_READY"

    with direct_vm.prank(direct_alice):
        with direct_vm.expect_revert("Only the contractor"):
            contract.appeal_milestone(1, json.dumps([URL_C]))
    direct_vm.clear_mocks()
    mock_pages(direct_vm)
    direct_vm.mock_llm(r"construction milestone verification worker", STRONG)
    with direct_vm.prank(direct_bob):
        contract.appeal_milestone(1, json.dumps([URL_C]))
    r = contract.get_verdict(1)
    assert r["outcome"] == "READY" and r["final"] is True
    assert contract.get_milestone(1)["evidence"] == [URL_A, URL_B, URL_C]

    with direct_vm.prank(direct_bob):
        with direct_vm.expect_revert("cannot be appealed"):
            contract.appeal_milestone(
                1, json.dumps(["https://github.com/example/more"]))


def test_double_completion_rejected(direct_vm, direct_deploy, direct_bob):
    contract = setup_milestone(direct_vm, direct_deploy, direct_bob)
    mock_pages(direct_vm)
    direct_vm.mock_llm(r"construction milestone verification worker", STRONG)
    contract.verify_milestone(1)
    with direct_vm.expect_revert("Only OPEN milestones"):
        contract.verify_milestone(1)


def test_validator_rejects_derived_outcome_mismatch(direct_vm, direct_deploy, direct_bob):
    # Steward regression: leader completions derive READY/strong; a
    # validator whose own assessment is INCOMPLETE/unverified must
    # reject, because derived bands/outcome are compared, not labels.
    contract = setup_milestone(direct_vm, direct_deploy, direct_bob)
    mock_pages(direct_vm)
    direct_vm.mock_llm(r"construction milestone verification worker",
                       _completions((1, 100), (2, 100), (3, 100)))
    contract.verify_milestone(1)
    assert contract.get_verdict(1)["outcome"] == "READY"
    direct_vm.clear_mocks()
    mock_pages(direct_vm)
    direct_vm.mock_llm(r"construction milestone verification worker", PARTIAL)
    assert direct_vm.run_validator() is False
