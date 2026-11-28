"""Versioned tabular export contracts, separate from statistical preparation.

The original CSV remains the default for existing links. New explicit formats
have no irregular footer; all metadata is available as a separate JSON response.
"""
import csv
import io
from typing import TYPE_CHECKING

from fastapi.responses import JSONResponse, PlainTextResponse, Response

if TYPE_CHECKING:
    from app.reads import CsvExport

FORMATS = frozenset({'legacy', 'tabela', 'pt', 'metadados'})


def metadata(export: 'CsvExport', path: str) -> dict:
    return {
        'schema': 'prumo-tabular-export', 'version': 2,
        'columns': list(export.header), 'rows': len(export.rows),
        'periods': {'first': min((row[0] for row in export.rows), default=None),
                    'last': max((row[0] for row in export.rows), default=None)},
        'encoding': 'UTF-8',
        'formats': {
            'tabela': {'delimiter': ',', 'decimal': '.', 'bom': False,
                       'url': path + '?formato=tabela'},
            'pt': {'delimiter': ';', 'decimal': ',', 'bom': True,
                   'url': path + '?formato=pt'},
            'legacy': {'delimiter': ';', 'decimal': '.', 'bom': True,
                       'metadata_footer': True, 'url': path},
        },
        'precision': 'Tokens integrais; nenhuma limitação de algarismos significativos.',
        'spreadsheet_note': ('Folhas de cálculo podem limitar números a quinze algarismos e '
                             'interpretar períodos como datas. Importe período e valor como '
                             'texto quando precisar de conservar os tokens exatos.'),
        'notes': list(export.footer),
    }


def response(export: 'CsvExport', *, format_code: str = 'legacy', path: str = '') -> Response:
    if format_code not in FORMATS:
        return PlainTextResponse('Formato inválido: escolha tabela, pt ou metadados.',
                                 status_code=400, headers={'X-Robots-Tag': 'noindex, follow'})
    if format_code == 'metadados':
        return JSONResponse(metadata(export, path), headers={
            'X-Robots-Tag': 'noindex, follow', 'Cache-Control': 'no-store'})
    delimiter = ',' if format_code == 'tabela' else ';'
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=delimiter, lineterminator='\r\n')
    writer.writerow(export.header)
    for original in export.rows:
        row = list(original)
        if format_code == 'pt':
            # Only the numeric-value column changes decimal punctuation. Periods,
            # timestamps, units and exact significant digits remain untouched.
            row[1] = row[1].replace('.', ',')
        writer.writerow(row)
    if format_code == 'legacy':
        writer.writerow([])
        for line in export.footer:
            writer.writerow([line])
    bom = '' if format_code == 'tabela' else '\ufeff'
    filename = export.filename if format_code == 'legacy' else (
        export.filename.removesuffix('.csv') + '-' + format_code + '.csv')
    return Response(bom + buffer.getvalue(), media_type='text/csv; charset=utf-8', headers={
        'Content-Disposition': f'attachment; filename="{filename}"',
        'X-Robots-Tag': 'noindex, follow', 'Cache-Control': 'no-store',
        'Link': f'<{path}?formato=metadados>; rel="describedby"; type="application/json"',
    })
