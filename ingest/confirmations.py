"""Pure confirmation-of-currency contract shared by operator status and the public site.

A verified run with no observations is the pipeline's identical-bytes/identical-values
short-circuit: it confirms the data of the run it matched, but it is not a new observation, a
new verification or a new sample. Everything here is derived from stored run receipts; no clock
and no refresh policy is consulted.
"""
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class Confirmation:
    """A publisher retrieval that confirms a series' retained data is current.

    `shortcut` distinguishes the identical-bytes/identical-values re-fetch (no observations,
    verification or sample of its own) from a later collection that wrote observations.
    """
    at: str
    shortcut: bool


def _parse_ts(ts: str | None) -> datetime | None:
    if ts is None:
        return None
    dt = datetime.fromisoformat(ts)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def latest(*stamps: str | None) -> str | None:
    """The chronologically latest stamp (parsed, not compared as text); None if none."""
    dated = [s for s in stamps if s is not None]
    if not dated:
        return None
    epoch = datetime.min.replace(tzinfo=timezone.utc)
    return max(dated, key=lambda s: _parse_ts(s) or epoch)


def shortcut_confirmations(receipts, runs, series_of_runs) -> dict[str, str]:
    """series id -> latest retrieval of a still-verified short-circuit run.

    `receipts` is `Db.verified_run_receipts()` shaped data: (run_id, dataset_key, latest
    raw_fetch.fetched_at, wrote_observations, pinned_bundle). `runs` is `Db.runs_overview()`
    shaped data in id order. The matched run is the immediately previous run of the same
    dataset key (pipeline compares against the previous run; for values the base may be reached
    over earlier verified short-circuits). It must still be verified, must hold observations
    of the series, and must not be pinned-bundle-only: a short-circuit confirms the bytes or
    values it matched, never an unverified or non-audit-grade receipt.
    """
    receipts = {rid: (at, bool(wrote), bool(pinned))
                for rid, _key, at, wrote, pinned in receipts}
    previous: dict[int, int | None] = {}
    last_in_key: dict[str, int] = {}
    for run_id, _src, key, _state, _started, _finished, _origin in runs:  # id order
        if key is not None:
            previous[run_id] = last_in_key.get(key)
            last_in_key[key] = run_id

    def base(run_id: int) -> int | None:
        seen = set()
        while run_id not in seen:
            seen.add(run_id)
            prev = previous.get(run_id)
            if prev is None or prev not in receipts:
                return None  # matched run no longer verified (withdrawn) or absent
            if receipts[prev][1]:
                return None if receipts[prev][2] else prev  # pinned-bundle confirms nothing
            run_id = prev
        return None

    shortcuts = [(rid, at, base(rid)) for rid, (at, wrote, _pinned) in receipts.items()
                 if not wrote and at is not None]
    base_ids = sorted({b for _, _, b in shortcuts if b is not None})
    series_of = series_of_runs(base_ids) if base_ids else {}
    out: dict[str, str] = {}
    for _rid, at, b in shortcuts:
        if at is None:
            continue
        for sid in series_of.get(b, ()) if b is not None else ():
            out[sid] = latest(out.get(sid), at)
    return out
