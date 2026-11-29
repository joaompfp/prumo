"""Apply a reviewed, compare-and-swap CMS correction without replacing owner drafts.

Preflight is the default. A plan pins each currently published revision and its
canonical body hash. Every changed document uses the existing save/preview/publish
service and is read back. A partial failure is reported as incomplete, never success.
"""
import argparse
import hashlib
import json
from pathlib import Path

from backoffice.cms import Cms, CmsRefused
from ingest import cms as documents


def body_hash(kind: str, body) -> str:
    if not isinstance(body, dict):
        body = json.loads(documents.canonical_body(body))
    return hashlib.sha256(documents.canonical_for(kind, body).encode()).hexdigest()


def preflight(cms: Cms, plan: dict) -> tuple[dict, ...]:
    if plan.get('version') != 1 or set(plan) != {'version', 'documents'}:
        raise CmsRefused('Plano de revisão inválido.')
    entries = plan['documents']
    if not isinstance(entries, list) or not 1 <= len(entries) <= 40:
        raise CmsRefused('Plano fora dos limites.')
    seen = set()
    prepared = []
    for entry in entries:
        if set(entry) != {'kind', 'slug', 'expected_revision', 'expected_sha256', 'body'}:
            raise CmsRefused('Campos inesperados no plano.')
        kind = documents.validate_kind(entry['kind'])
        slug = documents.validate_slug(entry['slug'])
        if (kind, slug) in seen:
            raise CmsRefused('Documento repetido.')
        seen.add((kind, slug))
        desired = body_hash(kind, entry['body'])
        current = cms.get(kind, slug)
        if current is None or current['published'] is None:
            raise CmsRefused(f'{kind}/{slug}: não tem revisão publicada.')
        meta = current['meta']
        published_hash = body_hash(kind, current['published'])
        draft_hash = body_hash(kind, current['draft'])
        if published_hash == desired and draft_hash == desired:
            prepared.append({**entry, 'state': 'preserved', 'version': meta['version']})
            continue
        if meta['published_revision_id'] != entry['expected_revision']:
            raise CmsRefused(f'{kind}/{slug}: a publicação mudou; nada substituído.')
        if published_hash != entry['expected_sha256'] or draft_hash != published_hash:
            raise CmsRefused(f'{kind}/{slug}: existe uma edição diferente; nada substituído.')
        prepared.append({**entry, 'state': 'pending', 'version': meta['version']})
    return tuple(prepared)


def apply(cms: Cms, plan: dict, *, actor: str, reason: str, publish: bool = False) -> dict:
    if not actor.strip() or not reason.strip():
        raise CmsRefused('Ator e motivo obrigatórios.')
    if publish and (cms.writable_path is None or not cms.db_path.samefile(cms.writable_path)):
        raise CmsRefused('A leitura e a escrita devem apontar para a mesma base.')
    prepared = preflight(cms, plan)
    receipt = {'completed': False, 'published': publish, 'documents': []}
    try:
        for entry in prepared:
            kind, slug = entry['kind'], entry['slug']
            result = {'kind': kind, 'slug': slug, 'state': entry['state']}
            receipt['documents'].append(result)
            if publish and entry['state'] != 'preserved':
                # Record each completed write before attempting the next operation.
                # A partial failure needs exact editor targets, never an empty receipt.
                saved = cms.save(kind, slug, entry['version'], entry['body'],
                                 actor=actor, note=reason)
                result.update(state='draft_saved', draft_revision=saved['draft_revision_id'],
                              version=saved['version'])
                if cms.preview(kind, slug) is None:
                    raise CmsRefused(f'{kind}/{slug}: pré-visualização indisponível.')
                published = cms.publish(kind, slug, saved['version'], actor=actor, note=reason)
                result.update(state='published_unconfirmed',
                              revision=published['published_revision_id'],
                              version=published['version'])
                current = cms.get(kind, slug)
                if current is None or current['published'] is None or body_hash(
                        kind, current['published']) != body_hash(kind, entry['body']):
                    raise CmsRefused(f'{kind}/{slug}: leitura da publicação não coincide.')
                result['state'] = 'published'
        receipt['completed'] = True
    except Exception as exc:
        receipt['error'] = str(exc)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True, type=Path)
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--actor', required=True)
    parser.add_argument('--reason', required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    cms = Cms(args.db, args.db if args.apply else None)
    receipt = apply(cms, plan, actor=args.actor, reason=args.reason, publish=args.apply)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0 if receipt['completed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
