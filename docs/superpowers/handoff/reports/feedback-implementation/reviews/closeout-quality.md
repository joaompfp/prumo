# Closeout quality review

- Candidate: `/home/joao/projects/prumo-feedback-roadmap` HEAD `1a2e13a` (as delegated)
- Reviewed: `scripts/apply_cms_review.py` (108 lines), `tests/backoffice/test_cms_review_plan.py` (112 lines), `docs/data/review-round-20261128.md` (66 lines)
- Verdict: **APPROVED**

## Probe

Command:

```bash
env -u PYTHONPATH PYTHONDONTWRITEBYTECODE=1 \
  /home/joao/projects/prumo-pipeline/.venv-ci/bin/python -m pytest \
  tests/backoffice/test_cms_review_plan.py -q -p no:cacheprovider
```

Result:

```text
collected 6 items
tests/backoffice/test_cms_review_plan.py ......                          [100%]
6 passed, 1 warning in 11.64s
```

## Findings

No blocking findings.

- No-write preflight: `apply` calls `preflight` at line 61 and enters the write branch only when `publish` is true (lines 68-85). The CLI default constructs `Cms(args.db, None)` (line 101), and `Cms._write` refuses when `writable_path` is None (`backoffice/cms.py:450-452`). The test compares the complete document before and after preflight (`tests/backoffice/test_cms_review_plan.py:23-27`). Probe passed.
- CAS and owner-draft refusal: preflight rejects a moved publication by pinned revision (`scripts/apply_cms_review.py:48-49`) and rejects any draft whose canonical body differs from the pinned published body (lines 50-51). Tests at `tests/backoffice/test_cms_review_plan.py:37-45` and `:48-57` prove refusal with the document left unchanged. Refusal occurs before any write.
- Idempotency: only when both published and draft hashes equal the desired body is the entry marked `preserved` (`scripts/apply_cms_review.py:45-47`). Replaying the same plan after a successful publish returns `preserved` without a new revision, and the full `cms.get` result including history is unchanged (`tests/backoffice/test_cms_review_plan.py:28-34`).
- Late partial failures: each target is appended to the receipt before its write (`scripts/apply_cms_review.py:67`). A saved draft records `draft_revision` and `version` (lines 73-74); a publication whose readback fails records `revision` and `version` (lines 78-80). Exceptions leave `completed` false (lines 62, 87-89). Tests at `tests/backoffice/test_cms_review_plan.py:60-87` and `:90-112` assert the exact receipt dictionaries and that the prior publication is unchanged.
- No silent replay or draft overwrite: a saved unpublished draft makes the draft hash differ from the published hash, so a rerun refuses at `scripts/apply_cms_review.py:50-51`. The test at `tests/backoffice/test_cms_review_plan.py:85-87` asserts the refusal and that the protected document is unchanged.
- Source data: the helper reads the plan JSON and CMS only; writes are confined to `cms.save` and `cms.publish` for plan targets.
- Documentation: `docs/data/review-round-20261128.md:44` and `:58` match the implemented preflight, refusal, preserved, and partial-receipt states.

Residual non-blocking observation:

- A failure inside `cms.save` itself leaves the receipt entry at `state: pending` without a version (`scripts/apply_cms_review.py:66-74`), because the version/draft fields are added only after a successful save. The exact target is still named and `completed` is false. This is not a late partial write and does not violate the stated late-failure contract.
