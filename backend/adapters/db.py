"""PostgreSQL access to the external schema (Spanish names) exposing English names to the code.

The SQL text, the views of the kit and the platform tables keep their original names. Named parameters are
renamed on the way in and result columns / SQL-produced values on the way out.
"""
import psycopg

from adapters.names import english_column, english_value, sql_parameters


class Cursor(psycopg.Cursor):
    """Client cursor that accepts the English parameter names used by the Python code."""

    def execute(self, query, params=None, **kwargs):
        return super().execute(query, sql_parameters(params), **kwargs)

    def executemany(self, query, params_seq, **kwargs):
        return super().executemany(query, [sql_parameters(p) for p in params_seq], **kwargs)


def column_names(cursor) -> list[str]:
    return [english_column(d.name) for d in cursor.description]


def english_row(cursor):
    """Row factory: dict rows keyed by the English column names."""
    names = column_names(cursor)

    def make_row(values):
        return {name: english_value(value) for name, value in zip(names, values)}

    return make_row


def english_cells(row):
    return [english_value(value) for value in row]


def connect(url: str, **kwargs) -> psycopg.Connection:
    kwargs.setdefault('cursor_factory', Cursor)
    return psycopg.connect(url, **kwargs)
