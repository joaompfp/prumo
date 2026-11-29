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


@pytest.mark.parametrize('stage', ['preview', 'publish'])
def test_refusal_reports_the_saved_unpublished_draft(env, monkeypatch, stage):
    cms, plan, desired = make_plan(env.db_path)
    original = cms.get('page', 'review-plan')
    assert original is not None

    def refuse(*args, **kwargs):
        raise CmsRefused('Recusa simulada na porta de publicação')

    monkeypatch.setattr(cms, stage, refuse)
    receipt = apply(cms, plan, actor='fixture', reason='aplicar', publish=True)
    current = cms.get('page', 'review-plan')
    assert current is not None
    assert not receipt['completed']
    assert 'Recusa simulada' in receipt['error']
    assert receipt['documents'] == [{
        'kind': 'page', 'slug': 'review-plan', 'state': 'draft_saved',
        'draft_revision': current['meta']['draft_revision_id'],
        'version': current['meta']['version'],
    }]
    assert body_hash('page', current['draft']) == body_hash('page', desired)
    assert current['published'] == original['published']
    assert current['meta']['published_revision_id'] == original['meta']['published_revision_id']
    # A partial write is deliberately not resumed over an unpublished draft.
    # Its exact version is reported for an operator to reconcile through the editor.
    with pytest.raises(CmsRefused, match='edição diferente'):
        apply(cms, plan, actor='fixture', reason='repetir', publish=True)
    assert cms.get('page', 'review-plan') == current


def test_failed_readback_identifies_the_publication_that_needs_confirmation(env, monkeypatch):
    cms, plan, _ = make_plan(env.db_path)
    real_get = cms.get
    reads = 0

    def unavailable_after_publish(*args, **kwargs):
        nonlocal reads
        reads += 1
        return None if reads == 2 else real_get(*args, **kwargs)

    monkeypatch.setattr(cms, 'get', unavailable_after_publish)
    receipt = apply(cms, plan, actor='fixture', reason='aplicar', publish=True)
    current = real_get('page', 'review-plan')
    assert current is not None
    assert not receipt['completed']
    result, = receipt['documents']
    assert result == {
        'kind': 'page', 'slug': 'review-plan', 'state': 'published_unconfirmed',
        'draft_revision': current['meta']['draft_revision_id'],
        'revision': current['meta']['published_revision_id'],
        'version': current['meta']['version'],
    }
    assert current['published'] == current['draft']
