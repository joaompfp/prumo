"""Review-round acceptance on an isolated production copy, never the live store."""
import argparse
import hashlib
import json
import re
import sqlite3
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from app.main import create_app
from backoffice.app import create_app as admin_app
from backoffice.cms import Cms
from scripts.apply_cms_review import apply
from tests.app.test_chart_layout import _chromium
from tests.backoffice.test_cms_routes import page_form


def fingerprints(path):
    with sqlite3.connect(path.as_uri() + '?mode=ro&readonly_shm=1', uri=True) as connection:
        tables = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
            if not row[0].startswith(('cms_', 'sqlite_'))]
        result = {}
        for name in tables:
            digest = hashlib.sha256()
            for row in connection.execute('SELECT * FROM "' + name + '" ORDER BY rowid'):
                digest.update(json.dumps(row, ensure_ascii=False, separators=(',', ':'),
                                         default=str).encode() + b'\n')
            result[name] = digest.hexdigest()
        result['schema'] = hashlib.sha256(repr(connection.execute(
            'SELECT type,name,sql FROM sqlite_master ORDER BY type,name').fetchall()).encode()).hexdigest()
        return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--db', required=True, type=Path)
    parser.add_argument('--base', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    path = args.db.resolve(strict=True)
    if not path.is_relative_to(Path('/home/joao/.hermes/cache/scratch')):
        raise ValueError('Isolated scratch database required')
    args.output.mkdir(parents=True, exist_ok=False)
    checks, captures, errors, external = [], [], [], []
    complete = False

    def check(name, value):
        checks.append({'name': name, 'passed': bool(value)})
        assert value, name

    before = {}
    try:
        # Only the offline scratch owner prepares sidecars; readers never recover WAL.
        with sqlite3.connect(path) as connection:
            assert connection.execute("PRAGMA journal_mode=DELETE").fetchone()[0] == "delete"
        before = fingerprints(path)
        root = Path.cwd()
        plan = json.loads((root / 'docs/editorial/review-round-20261128.json').read_text())
        cms = Cms(path, path)
        receipt = apply(cms, plan, actor='qa', reason='Revisão isolada', publish=True)
        check('candidate editorial revisions applied on copy', receipt['completed'])
        repeat = apply(cms, plan, actor='qa', reason='Idempotência isolada', publish=True)
        check('repeat preserves every revision', repeat['completed'] and all(
            item['state'] == 'preserved' for item in repeat['documents']))
        (args.output / 'editorial-copy.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2))

        client = TestClient(admin_app(path, root / 'registry/core.yaml', editorial_db_path=path),
                            base_url='http://localhost', follow_redirects=False)
        public = TestClient(create_app(str(path)))
        headers = {'Origin': 'http://localhost'}
        slug = 'review-' + args.output.name
        response = client.post('/cms/new', data={
            'kind': 'page', 'slug': slug, 'title': 'Ensaio de revisão',
            'introduction': 'Aceitação isolada.', 'section': 'economy', 'note': 'Criar ensaio'}, headers=headers)
        check('native create', response.status_code == 303)
        route = '/cms/page/' + slug

        def version():
            match = re.search(r'name="version" value="(\d+)"', client.get(route).text)
            assert match is not None
            return int(match.group(1))

        blocks = [{'type': 'card', 'series_id': 'ine.hicp_yoy.PT'},
                  {'type': 'chart', 'chart_slug': 'inflacao-e-desemprego'}]
        response = client.post(route + '/save', data=page_form(
            version(), title='Ensaio de revisão', blocks=blocks), headers=headers)
        check('save actual populated form', response.status_code == 303)
        check('draft stays private', public.get('/paginas/' + slug).status_code == 404)
        preview = client.get(route + '/preview')
        check('private static populated preview', preview.status_code == 200 and
              'Definições e fontes das séries' in preview.text and not re.search(
                  r'<script[^>]+src=', preview.text))
        response = client.post(route + '/publish', data={
            'version': str(version()), 'note': 'Publicar ensaio isolado'}, headers=headers)
        check('native publish', response.status_code == 303)
        check('exact public readback', public.get('/paginas/' + slug).status_code == 200)
        response = client.post(route + '/unpublish', data={
            'version': str(version()), 'note': 'Retirar ensaio isolado'}, headers=headers)
        check('native withdraw', response.status_code == 303)
        check('withdrawn public readback', public.get('/paginas/' + slug).status_code == 404)
        # Prepare only this offline copy after CMS writers close their connections.
        with sqlite3.connect(path) as connection:
            check('offline journal ready', connection.execute('PRAGMA journal_mode=DELETE').fetchone()[0] == 'delete')

        with sync_playwright() as driver:
            options = {'headless': True, 'args': ['--no-sandbox']}
            executable = _chromium()
            if executable:
                options['executable_path'] = executable
            browser = driver.chromium.launch(**options)
            for prefix in ('', '/dados'):
                for width in (390, 768, 1440):
                    height = 844 if width == 390 else 900
                    ctx = browser.new_context(viewport={'width': width, 'height': height},
                                              is_mobile=width == 390, has_touch=width == 390)
                    page = ctx.new_page()
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.on('console', lambda message: errors.append(message.text)
                            if message.type == 'error' else None)
                    page.on('request', lambda request: external.append(request.url)
                            if urlsplit(request.url).netloc != urlsplit(args.base).netloc else None)
                    for route in ('/', '/pesquisa?q=electricidade', '/pesquisa?q=desemprego',
                                  '/temas/economy', '/comparar/inflacao-e-desemprego',
                                  '/comparar/taxas-juro-credito-depositos',
                                  '/series/ine.population.PT',
                                  '/caderno?s=ine.hicp_yoy.PT&s=ine.unemployment_monthly.PT&cobertura=all'):
                        response = page.goto(args.base + prefix + route, wait_until='networkidle')
                        check('HTTP200 ' + prefix + route, response is not None and response.status == 200)
                        page.evaluate('document.fonts.ready')
                        check('no overflow ' + route, page.evaluate(
                            'document.documentElement.scrollWidth <= innerWidth + 1'))
                        check('no empty mandatory labels ' + route, page.locator('dt, summary, th').evaluate_all(
                            '(els) => els.every(el => el.textContent.trim().length > 0)'))
                        if route == '/':
                            box = page.locator('.card-value').first.bounding_box()
                            assert box is not None
                            check('complete first value above fold', box['y'] + box['height'] <= height)
                        chart = page.locator('.chart-shell').first
                        if chart.count():
                            expect(chart.locator('canvas')).to_have_count(1)
                            payload_text = chart.locator('.chart-data').text_content()
                            assert payload_text is not None
                            payload = json.loads(payload_text)
                            control = chart.locator('.chart-range')
                            control.focus()
                            control.press('Home')
                            expect(chart.locator('.chart-readout-period')).to_have_text(payload['periods'][0])
                            control.press('End')
                            expect(chart.locator('.chart-readout-period')).to_have_text(payload['periods'][-1])
                            check('all series readable', chart.locator('.chart-readout-row').count() == len(payload['series']))
                            bundle = page.locator('script[src*="prumo-charts.min.js"]').get_attribute('src')
                            assert bundle is not None
                            fetched = page.request.get(urljoin(page.url, bundle))
                            check('actual referenced bundle', fetched.status == 200 and hashlib.sha256(
                                fetched.body()).digest() == hashlib.sha256((root / 'static/js/prumo-charts.min.js').read_bytes()).digest())
                        if width in (390, 1440) and route in ('/', '/comparar/inflacao-e-desemprego') and prefix == '/dados':
                            page.locator('h1').first.click()
                            page.mouse.move(1, 1)
                            page.evaluate('window.scrollTo(0,0)')
                            check('neutral screenshot scroll', page.evaluate('window.scrollY') == 0)
                            name = ('home' if route == '/' else 'comparison') + '-' + str(width) + '.png'
                            page.screenshot(path=str(args.output / name))
                            captures.append(name)
                    ctx.close()
            browser.close()
        check('no browser errors', not errors)
        check('only local requests', not external)
        check('all protected data and schema unchanged', fingerprints(path) == before)
        complete = True
    finally:
        result = {'completed': complete, 'passed': complete and all(x['passed'] for x in checks),
                  'checks': checks, 'captures': captures, 'errors': errors, 'external': external,
                  'protected': before}
        (args.output / 'acceptance.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
        print(json.dumps({'completed': complete, 'checks': len(checks), 'errors': errors}))


if __name__ == '__main__':
    main()
