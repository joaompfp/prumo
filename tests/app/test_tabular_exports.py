import csv
import io

import pytest

from app import exports
from app.main import _csv_response
from app.reads import CsvExport
from tests.app.conftest import HICP


@pytest.fixture
def original_export():
    return CsvExport(filename='exemplo.csv', header=('periodo', 'valor', 'estado'),
        rows=(('2026-01', '-2.356736', ''), ('2026-02', '11424031', 'provisório'),
              ('2026-03', '0.00000000001234567890123456789', '')),
        footer=('Unidade: habitantes', 'Licença e atribuição', 'Exportado a instante real'))


def test_existing_default_keeps_original_csv_contract(original_export):
    body = _csv_response(original_export).body.decode('utf-8-sig')
    rows = list(csv.reader(io.StringIO(body), delimiter=';'))
    assert rows[1:4] == [list(row) for row in original_export.rows]
    assert rows[4] == [] and rows[5:] == [[line] for line in original_export.footer]


@pytest.mark.parametrize('format_code,delimiter', [('tabela', ','), ('pt', ';')])
def test_new_formats_are_rectangular_and_preserve_every_digit(original_export, format_code, delimiter):
    response = exports.response(original_export, format_code=format_code, path='/dados/series/a.csv')
    body = response.body.decode('utf-8-sig')
    rows = list(csv.reader(io.StringIO(body), delimiter=delimiter))
    assert len(rows) == 4 and all(len(row) == 3 for row in rows)
    for exported, raw in zip(rows[1:], original_export.rows):
        assert exported[0] == raw[0] and exported[2] == raw[2]
        assert exported[1] == (raw[1].replace('.', ',') if format_code == 'pt' else raw[1])
    assert 'describedby' in response.headers['link']


def test_metadata_is_separate_complete_and_versioned(original_export):
    data = exports.metadata(original_export, '/dados/series/a.csv')
    assert data['version'] == 2 and data['rows'] == 3
    assert data['notes'] == list(original_export.footer)
    assert data['formats']['pt']['decimal'] == ','
    assert data['formats']['tabela']['delimiter'] == ','
    assert 'quinze' in data['spreadsheet_note']


def test_public_export_routes_and_metadata_share_eligibility(client):
    for format_code in ('legacy', 'tabela', 'pt', 'metadados'):
        response = client.get(f'/series/{HICP}.csv?formato={format_code}')
        assert response.status_code == 200
        assert response.headers['X-Robots-Tag'] == 'noindex, follow'
        assert client.get(f'/series/does-not-exist.csv?formato={format_code}').status_code == 404
    response = client.get(f'/series/{HICP}.csv?formato=metadados')
    data = response.json()
    assert data['rows'] > 0 and data['columns'] == ['periodo', 'valor', 'estado', 'recolhido_em']
    assert client.get(f'/series/{HICP}.csv?formato=invalid').status_code == 400
