"""Compatibility with data written before the English translation: IDs, persisted state and data versions."""
import hashlib
import json
from datetime import date

from adapters import app_state
from adapters.ids import key_hash, legacy_key
from adapters.vocabulary import english
from data.customers import Snapshot
from lookout import below_cost, discounts, margin, stockout

# (ID stored by the original version, key the translated code writes): taken from a replay of the kit.
STORED_IDS = [
    ('F-3a143e1a5511', 'churning_customer:C0013:2026-07-31'),
    ('F-2e6b343c370f', 'deterioration_customer:C0153:2026-09-30'),
    ('MG-61517796870d', 'margin:cost:PR08:2026-08-15'),
    ('MG-9b0589503cc3', 'margin:min_value:Alimentos:2026-09'),
    ('MG-03827c8bf0e3', 'margin:drift:Alimentos:2026-09'),
    ('QS-b298e128c720', 'stockout:P0119:BOD-MDE:2026-09-30'),
    ('BC-7af057d9f88c', 'below_cost:V10:2026-09-30'),
]


def test_legacy_key_restores_the_original_wording():
    assert legacy_key('churning_customer:C0013:2026-07-31') == 'cliente_en_fuga:C0013:2026-07-31'
    assert legacy_key('customer:C0063:bucket:over_60:escalado') == 'cliente:C0063:tramo:mas_60:escalado'
    assert legacy_key('price_outside_list|sku:P0097:price') == 'precio_fuera_lista|sku:P0097:precio'
    # data inside the key is never translated
    assert legacy_key('line:Hogar') == 'linea:Hogar'


def test_alert_ids_match_the_ones_already_stored():
    for stored, key in STORED_IDS:
        prefix = stored.split('-')[0]
        assert f'{prefix}-{key_hash(key)}' == stored
    assert margin.alert_id('erosion_margin', 'margin:drift:Alimentos:2026-09') == 'MG-03827c8bf0e3'
    assert stockout.alert_id('stockout:P0119:BOD-MDE:2026-09-30') == 'QS-b298e128c720'
    assert below_cost.alert_id('below_cost:V10:2026-09-30') == 'BC-7af057d9f88c'
    assert discounts.alert_id('V03', date(2026, 9, 21)) == 'D-29e02cbbfc2a'


def test_stored_cause_keys_convert_to_what_the_detectors_write():
    """A redetection finds the stored alert by its cause key, so the conversion must match the detectors."""
    for legacy, current in [('cliente_deterioro:C0153:2026-09-30', 'deterioration_customer:C0153:2026-09-30'),
                            ('cliente_en_fuga:C0013:2026-07-31', 'churning_customer:C0013:2026-07-31'),
                            ('margen:deriva:Alimentos:2026-09', 'margin:drift:Alimentos:2026-09'),
                            ('cliente:C0063:tramo:mas_60:escalado', 'customer:C0063:bucket:over_60:escalado'),
                            ('sku_bodega:P0119:BOD-MDE', 'warehouse_sku:P0119:BOD-MDE'),
                            ('vendedor:V10', 'salesperson:V10'), ('linea:Hogar', 'line:Hogar')]:
        state = app_state.to_english({'alertas': {'X': {'clave_causa': legacy, 'episodio': legacy}}})
        assert state['alerts']['X'] == {'cause_key': current, 'episode': current}
        assert legacy_key(current) == legacy


def test_vocabulary_matches_the_values_written_by_the_code():
    assert english('cliente_deterioro') == 'deterioration_customer'
    assert english('control_cartera') == 'control_receivables'


def test_data_version_is_hashed_with_the_original_column_names():
    """Packages store the data version they were analyzed with; it must not change with the translation."""
    order = {'order_id': 'P1', 'date': '2026-01-05', 'customer_id': 'C1', 'status': 'Entregado'}
    customer = {'customer_id': 'C1', 'signup_date': '2025-01-01'}
    snapshot = Snapshot(date(2026, 1, 31), [order], [], [customer])
    legacy_order = {'pedido_id': 'P1', 'fecha': '2026-01-05', 'cliente_id': 'C1', 'estado': 'Entregado'}
    legacy_customer = {'cliente_id': 'C1', 'fecha_alta': '2025-01-01'}
    payload = [[legacy_order], [], {'C1': legacy_customer}, [], [], [], [], []]
    assert snapshot.version == hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
