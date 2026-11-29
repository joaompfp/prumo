"""Delimited editorial updates refuse owner changes and report partial failures."""
import pytest

from backoffice.cms import Cms, CmsRefused
from scripts.apply_cms_review import apply, body_hash


def make_plan(path):
    cms = Cms(path, path)
    original = {'title': 'Página de ensaio', 'section': 'economy',
                'blocks': [{'type': 'text', 'text': 'Texto original.'}]}
    meta = cms.create('page', 'review-plan', original, actor='fixture', note='criar')
    cms.publish('page', 'review-plan', meta['version'], actor='fixture', note='publicar')
    current = cms.get('page', 'review-plan')
    desired = {**original, 'title': 'Página revista'}
    plan = {'version': 1, 'documents': [{
        'kind': 'page', 'slug': 'review-plan',
        'expected_revision': current['meta']['published_revision_id'],
        'expected_sha256': body_hash('page', current['published']), 'body': desired}]}
    return cms, plan, desired


def test_preflight_is_read_only_and_repeated_application_preserves_history(env):
    cms, plan, desired = make_plan(env.db_path)
    before = cms.get('page', 'review-plan')
    assert apply(cms, plan, actor='fixture', reason='pré-verificar')['completed']
    assert cms.get('page', 'review-plan') == before
    first = apply(cms, plan, actor='fixture', reason='aplicar', publish=True)
    assert first['completed'] and first['documents'][0]['state'] == 'published'
    after = cms.get('page', 'review-plan')
    assert body_hash('page', after['published']) == body_hash('page', desired)
    second = apply(cms, plan, actor='fixture', reason='repetir', publish=True)
    assert second['completed'] and second['documents'][0]['state'] == 'preserved'
    assert cms.get('page', 'review-plan') == after


def test_review_refuses_a_different_owner_draft(env):
    cms, plan, desired = make_plan(env.db_path)
    before = cms.get('page', 'review-plan')
    cms.save('page', 'review-plan', before['meta']['version'],
             {**desired, 'title': 'Rascunho do operador'}, actor='owner', note='editar')
    protected = cms.get('page', 'review-plan')
    with pytest.raises(CmsRefused, match='edição diferente'):
        apply(cms, plan, actor='fixture', reason='aplicar', publish=True)
    assert cms.get('page', 'review-plan') == protected


def test_review_refuses_a_changed_publication(env):
    cms, plan, desired = make_plan(env.db_path)
    before = cms.get('page', 'review-plan')
    saved = cms.save('page', 'review-plan', before['meta']['version'],
                     {**desired, 'title': 'Publicação do operador'}, actor='owner', note='editar')
    cms.publish('page', 'review-plan', saved['version'], actor='owner', note='publicar')
    protected = cms.get('page', 'review-plan')
    with pytest.raises(CmsRefused, match='publicação mudou'):
        apply(cms, plan, actor='fixture', reason='aplicar', publish=True)
    assert cms.get('page', 'review-plan') == protected


def test_publish_refusal_reports_incomplete_instead_of_success(env, monkeypatch):
    cms, plan, _ = make_plan(env.db_path)
    original = cms.get('page', 'review-plan')['published']

    def refuse(*args, **kwargs):
        raise CmsRefused('Recusa simulada na porta de publicação')

    monkeypatch.setattr(cms, 'publish', refuse)
    receipt = apply(cms, plan, actor='fixture', reason='aplicar', publish=True)
    assert not receipt['completed']
    assert 'Recusa simulada' in receipt['error']
    assert receipt['documents'] == []
    assert cms.get('page', 'review-plan')['published'] == original
