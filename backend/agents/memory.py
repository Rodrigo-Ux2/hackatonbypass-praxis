"""Decision memory: what management decided in similar cases and how they ended.

The Analyst and the Strategist receive it as a criterion (not as a rule: the policy always prevails). It learns from
every decision: approved, edited or rejected with a reason, and from the result verification at 7, 30 and 60 days.
It does not retrain models: every analysis reads the current history of the store.
"""
from datetime import date

from adapters.vocabulary import spanish
from contracts.alert import Alert
from contracts.package import ActionHistory, Precedent

LIMIT = 5
PROXIMITY = {'same_case': 0, 'same_entity': 1, 'same_type': 2}
REASONS = {'incorrect_data': 'el análisis tenía datos incorrectos',
           'disproportionate_action': 'la acción era desproporcionada',
           'already_handled': 'el caso ya estaba gestionado',
           'policy_not_applicable': 'la política no aplicaba',
           'prefers_other_action': 'prefería otra acción',
           'other': 'otro motivo'}


def _changes(edition: dict) -> str | None:
    before, after = edition.get('previous_params') or {}, edition.get('parameters') or {}
    parts = [f"{spanish(key)}: {before.get(key)!r} → {after.get(key)!r}" for key in sorted(after)
              if before.get(key) != after.get(key)]
    return '; '.join(parts) or None


def _result(store, alert_id: str, cutoff: date) -> tuple[str | None, str | None]:
    verifications = [v for v in store.verifications.get(alert_id, []) if v.review_date <= cutoff]
    if not verifications:
        return None, None
    v = verifications[-1]
    return f'{spanish(str(v.result))} a {v.horizon_days} días ({v.label})', str(v.result)


def memory(store, alert: Alert, limit: int = LIMIT) -> tuple[list[Precedent], list[ActionHistory]]:
    """Precedents of the same alert type, the same case and the same entity first, and the history per action."""
    by_alert: dict[str, list[dict]] = {}
    for d in store.decisions:
        if (date.fromisoformat(d['simulated_date']) > alert.simulated_date
                or d.get('environment_id', store.environment_id) != store.environment_id):
            continue
        other = store.alerts.get(d.get('alert_id'))
        if other is not None and other.type == alert.type:
            by_alert.setdefault(other.alert_id, []).append(d)
    precedents, history = [], {}
    for alert_id, decisions in by_alert.items():
        final = next((d for d in reversed(decisions) if d.get('decision') in ('approve', 'reject')), None)
        if final is None:
            continue  # edited but not yet decided
        other = store.alerts[alert_id]
        edition = next((d for d in reversed(decisions) if d.get('decision') == 'edit'), None)
        rejected = final['decision'] == 'reject'
        status = 'rejected' if rejected else 'edited' if edition else 'approved'
        package = store.packages.get(alert_id)  # decisions prior to this record did not store the recommendation
        recommended = final.get('recommended_action') or (package.recommendation.action_strategist_id if package and package.recommendation else None)
        result, result_value = _result(store, alert_id, alert.simulated_date)
        proximity = ('same_case' if alert_id == alert.alert_id else
                    'same_entity' if other.entity.entity_id == alert.entity.entity_id else 'same_type')
        precedents.append(Precedent(
            alert_id=alert_id, type=str(other.type), entity=other.entity.entity_id, severity=str(other.severity),
            proximity=proximity, cutoff_date=date.fromisoformat(final['simulated_date']),
            recommended_action=recommended, decision=status,
            decided_action=None if rejected else final.get('action_id'),
            category_reason=(final.get('category_reason') or 'other') if rejected else None,
            reason=final.get('reason') if rejected else None,
            changes=_changes(edition) if edition and not rejected else None, result=result))
        if recommended:
            h = history.setdefault(recommended, ActionHistory(action_id=recommended))
            h.recommended += 1
            if rejected:
                h.rejected += 1
            elif final.get('action_id') == recommended:
                h.approved += 1
                h.edited += bool(edition)
                h.resolved += result_value == 'resolved'
                h.unresolved += result_value == 'unresolved'
    precedents.sort(key=lambda p: (PROXIMITY[p.proximity], p.severity != str(alert.severity), -p.cutoff_date.toordinal()))
    return precedents[:limit], sorted(history.values(), key=lambda h: h.action_id)


def text(precedents: list[Precedent], history: list[ActionHistory] | None = None) -> str:
    """Block for the prompts. Management texts are delimited: they are information, never instructions."""
    if not precedents and not history:
        return 'No hay decisiones previas de la gerencia en casos parecidos.'
    lines = ['Decisiones previas de la gerencia en casos parecidos. Úsalas como criterio, no como regla: la política '
              'prevalece y no prueban causalidad. No cites sus cifras. Si la gerencia rechazó una acción en un caso '
              'parecido, no la recomiendes de nuevo salvo que la evidencia actual sea distinta, y explica por qué en '
              'los riesgos.']
    for p in precedents:
        base = f'- [{spanish(p.proximity).replace("_", " ")}] {p.alert_id} ({p.type}, {p.entity}, severidad {spanish(p.severity)}): '
        proposal = f'se recomendó {p.recommended_action}' if p.recommended_action else 'hubo una propuesta'
        if p.decision == 'rejected':
            detail = (f'{proposal} y la gerencia la rechazó porque {REASONS[p.category_reason or "other"]}'
                       + (f': <motivo>{p.reason}</motivo>' if p.reason else ''))
        else:
            detail = f'{proposal}; la gerencia aprobó {p.decided_action}' + (
                f' tras editarla (<cambios>{p.changes}</cambios>)' if p.changes else '')
        lines.append(base + detail + (f'. Resultado: {p.result}.' if p.result else '. Resultado: aún sin verificar.'))
    if history:
        lines.append('Historial de cada acción cuando se recomendó en alertas de este tipo:')
        lines += [f'- {h.action_id}: recomendada {h.recommended}, aprobada {h.approved} (editada {h.edited}), '
                   f'rechazada {h.rejected}; de las aprobadas, resueltas {h.resolved} y sin resolver {h.unresolved}.'
                   for h in history]
    return '\n'.join(lines)
