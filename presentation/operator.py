"""PT-PT operator presentation for backoffice codes.

The database and the services store language-neutral codes. This module is the only place
that turns those codes into words an operator reads; the public reader catalog stays in
`presentation.catalog`. Unknown codes fall back to the raw token instead of raising: an
operational screen must still render when a new pipeline state appears, and the raw token
is the honest technical detail.

Colour in the templates is chosen from the code (for example ``state == "stale"``), never
from the translated label.
"""
from __future__ import annotations

RUN_STATES = {
    "verified": "verificado",
    "failed": "falhado",
    "failed-verification": "verificação falhada",
    "failed-fetch": "recolha falhada",
    "failed-operational": "falha operacional",
    "failed-format": "formato inválido",
    "computing": "a calcular",
    "running": "em curso ou interrompido",
    "pending-verification": "à espera de verificação",
    "withdrawn": "retirado",
    "legacy": "legado",
    "blocked": "bloqueado",
    "match": "confere",
    "mismatch": "não confere",
    "pending": "pendente",
}

AVAILABILITY = {
    "verified": "verificada",
    "legacy-unverified": "apenas legado, não verificada",
    "none": "sem dados",
}

STALE_REASONS = {
    "never_fetched": "nunca recolhida",
    "never_verified": "nunca verificada",
    "pinned_bundle_only": "desatualizada (apenas pacote fixo)",
    "legacy_unverified": "apenas legado, não verificada",
}

DERIVED_STATES = {
    "no_base_data": "sem dados de base",
    "never_computed": "nunca calculada",
    "stale": "desatualizada",
    "current": "atual",
    None: "inativa",
}

BLOCKERS = {
    "not_verifiable": "sem canal de verificação independente",
    "licence_withheld": "licença não permite redistribuição",
}

SEVERITIES = {"high": "alta", "medium": "média", "info": "informativa"}

QUEUE_KINDS = {
    "verification_failed": "Falha de verificação",
    "verification_escalated": "Verificação escalada",
    "format_change": "Mudança de formato",
    "stale_refusal": "Recusa por dados desatualizados",
    "operational_failure": "Falha operacional",
    "verifier_outage": "Verificador indisponível",
    "stuck_pending": "Verificação parada",
    "scheduler_streak": "Repetição do agendador",
    "stale_series": "Séries desatualizadas",
    "blocked_source": "Fonte bloqueada",
    "fetch_failure_streak": "Falhas de recolha consecutivas",
    "lagging_series": "Série atrasada",
    "revision_burst": "Revisões em série",
    "new_period_gap": "Lacuna em novos períodos",
    "quarantine": "Quarentena",
}

TRUNCATED_READS = {
    "revision": "revisões",
    "new_periods": "novos períodos",
    "quarantine": "quarentena",
    "verification_failure": "falhas de verificação",
    "verification_escalated": "verificações escaladas",
    "format_change": "mudanças de formato",
    "stale_refusal": "recusas por dados desatualizados",
    "operational_failure": "falhas operacionais",
    "verifier_outage": "falhas do verificador",
}

def label(table: dict, code, fallback: str | None = None) -> str:
    """The table's PT text, else the raw code, else the fallback."""
    if code in table:
        return table[code]
    if code is None or code == "":
        return fallback or "-"
    return str(code)


def run_state(code) -> str:
    return label(RUN_STATES, code)


def availability(code) -> str:
    return label(AVAILABILITY, code)


def stale_reason(code) -> str:
    return label(STALE_REASONS, code)


def derived_state(code) -> str:
    return label(DERIVED_STATES, code)


def blocker(code) -> str:
    return label(BLOCKERS, code)


def blockers(codes) -> str:
    values = [blocker(code) for code in codes or ()]
    return "; ".join(values) if values else "-"


def severity(code) -> str:
    return label(SEVERITIES, code)


def queue_kind(code) -> str:
    return label(QUEUE_KINDS, code)


def truncated_read(code) -> str:
    return label(TRUNCATED_READS, code)


def series_state(availability_code, stale, stale_reason_code) -> str:
    """One honest PT-PT phrase for a series' state, from the status codes."""
    if stale_reason_code == "never_fetched":
        return "nunca recolhida"
    if stale_reason_code == "never_verified":
        return "nunca verificada"
    if availability_code == "legacy-unverified":
        return "apenas legado, não verificada"
    if stale_reason_code == "pinned_bundle_only":
        return "desatualizada (apenas pacote fixo)"
    if stale_reason_code == "legacy_unverified":
        return "apenas legado, não verificada"
    if stale is None:
        return "estado desconhecido"
    return "desatualizada" if stale else "verificada e atual"


def _when(value, fmt) -> str:
    return fmt(value) if value else "-"


def queue_summary(item, fmt=lambda value: value) -> str:
    """The PT-PT sentence for one queue item; `item.detail` stays the technical receipt."""
    kind = item.kind
    detail = item.detail or {}
    if kind == "stuck_pending":
        return (f"Verificação pendente desde {_when(detail.get('started_at'), fmt)}; "
                f"resolver com python -m ingest verify {detail.get('run_id')}")
    if kind == "scheduler_streak":
        return (f"{detail.get('failure_streak')} tentativas consecutivas do agendador por "
                f"verificar (último estado: {run_state(detail.get('last_attempt_state'))}, "
                f"em {_when(detail.get('last_attempt_at'), fmt)})")
    if kind == "stale_series":
        return f"{detail.get('stale')} séries ativas desatualizadas"
    if kind == "blocked_source":
        return f"Fonte bloqueada: {blockers(detail.get('blockers'))}"
    if kind == "fetch_failure_streak":
        return (f"{detail.get('streak')} recolhas consecutivas falhadas "
                f"(última execução {detail.get('last_run_id')}, em "
                f"{_when(detail.get('last_started_at'), fmt)})")
    if kind == "lagging_series":
        return (f"Período mais recente {detail.get('latest_period')}: "
                f"{detail.get('lag')} períodos de atraso "
                f"(margem {detail.get('max_lag')})")
    if kind == "revision_burst":
        return f"{detail.get('revisions')} revisões numa execução"
    if kind == "new_period_gap":
        return (f"Execução {detail.get('run_id')} acrescentou {detail.get('n')} períodos "
                f"entre {detail.get('first')} e {detail.get('last')}, não contíguos: "
                f"faltam {detail.get('holes')} períodos")
    if kind == "quarantine":
        return (f"{detail.get('rows')} linhas em quarentena ({detail.get('reason')}) em "
                f"{detail.get('series')} séries e {detail.get('runs')} execuções; última "
                f"em {_when(detail.get('last_created_at'), fmt)}")
    # Per-event items keep their identifiers and raw reason codes as technical detail.
    nested = detail.get("detail")
    if not isinstance(nested, dict):
        nested = {}
    parts = []
    if nested.get("series_id"):
        parts.append(f"série {nested['series_id']}")
    if nested.get("reason"):
        parts.append(f"motivo {nested['reason']}")
    if nested.get("stage"):
        parts.append(f"etapa {nested['stage']}")
    suffix = f": {', '.join(parts)}" if parts else ""
    when = detail.get("ts")
    when_text = f" em {fmt(when)}" if when else ""
    return f"{queue_kind(kind)} ({item.ref}){when_text}{suffix}"
