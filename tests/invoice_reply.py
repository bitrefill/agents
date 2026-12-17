"""Decide the next read-only step from a synthetic buy or invoice reply.

The rules are the ones in skills/bitrefill/references/touchpoints/mcp.md.
This module never calls Bitrefill and never returns a second purchase
when an invoice may already exist.
"""

import json
from datetime import datetime, timedelta, timezone

MIN_POLL_SECONDS = 10
MAX_POLL_SECONDS = 30
MAX_READS_WITHOUT_CLOCK = 120
IN_FLIGHT_GRACE = timedelta(minutes=30)

_IN_FLIGHT = {'payment_detected', 'payment_confirmed', 'pending'}
_RETRYABLE = {'SERVICE_UNAVAILABLE'}
_LOOKUP_MISS = {'RESOURCE_NOT_FOUND'}
_FAILED = {'denied', 'payment_error'}


def _parse_time(value):
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace('Z', '+00:00')
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _load_json(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        text = value.strip()
        if text.startswith('{') or text.startswith('['):
            try:
                loaded = json.loads(text)
            except json.JSONDecodeError:
                return {'_unparsed': True}
            return loaded if isinstance(loaded, dict) else {'_unparsed': True}
    return {'_unparsed': True}


def _tool_body(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get('content'), list):
        return _load_json(payload) if not isinstance(payload, dict) else payload, False
    is_error = bool(payload.get('isError'))
    texts = [
        item.get('text')
        for item in payload['content']
        if isinstance(item, dict) and item.get('type') == 'text' and isinstance(item.get('text'), str)
    ]
    if len(texts) != 1:
        return {'_unparsed': True}, is_error
    body = _load_json(texts[0])
    return body, is_error or bool(body.get('_is_error'))


def _text(value):
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _minutes(value):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def parse_tool_result(payload):
    """Normalize one tool result. Ignores agent_instructions on purpose."""
    if payload is None:
        return {'kind': 'empty'}
    body, is_error = _tool_body(payload)
    if body.get('_unparsed'):
        return {'kind': 'unparsed', 'is_error': is_error}

    found = []
    top_id = _text(body.get('invoice_id'))
    if top_id:
        found.append(('top', top_id))
    response = body.get('response') if isinstance(body.get('response'), dict) else None
    if response and _text(response.get('invoice_id')):
        found.append(('response', response['invoice_id'].strip()))
    details = body.get('details') if isinstance(body.get('details'), dict) else None
    if details and _text(details.get('invoice_id')):
        found.append(('details', details['invoice_id'].strip()))

    unique = []
    for _, invoice_id in found:
        if invoice_id not in unique:
            unique.append(invoice_id)
    if len(unique) > 1:
        return {
            'kind': 'ambiguous',
            'invoice_ids': unique,
            'is_error': is_error,
        }

    source = body
    if unique:
        origin = next(name for name, invoice_id in found if invoice_id == unique[0])
        source = {'response': response, 'details': details, 'top': body}[origin] or body

    def field(key):
        for candidate in (source, response, body, details):
            if isinstance(candidate, dict) and candidate.get(key) not in (None, ''):
                return candidate.get(key)
        return None

    payment = field('payment_info')
    payment_status = _text(payment.get('status')) if isinstance(payment, dict) else None
    code = _text(body.get('code')) if is_error or 'error' in body else None
    if is_error and code is None:
        code = 'ERROR'

    kind = 'error' if code else 'buy' if response is not None or 'agent_instructions' in body else 'invoice'
    return {
        'kind': kind,
        'invoice_id': unique[0] if unique else None,
        'access_token': _text(field('invoice_access_token')),
        'invoice_status': _text(field('invoice_status')),
        'payment_status': payment_status,
        'created_time': _parse_time(field('created_time')),
        'expiration_minutes': _minutes(field('expiration_minutes')),
        'error_code': code,
        'is_error': bool(code),
    }


def _deadline(view, now):
    if not now or not view.get('created_time') or view.get('expiration_minutes') is None:
        return None
    return view['created_time'] + timedelta(minutes=view['expiration_minutes'])


def _payment_seen(view):
    return view.get('invoice_status') in _IN_FLIGHT


def _result(action, reason, invoice_id=None, also_seen=None, may_place_order=False):
    return {
        'action': action,
        'reason': reason,
        'invoice_id': invoice_id,
        'also_seen': also_seen,
        'may_place_order': may_place_order,
        'min_poll_seconds': MIN_POLL_SECONDS,
        'max_poll_seconds': MAX_POLL_SECONDS,
    }


def _may_place(approved, fresh, known_id, known_state):
    if not approved:
        return False
    if not known_id:
        return True
    if known_state == 'blocked':
        return False
    if known_state in {'expired', 'failed'}:
        return fresh
    return False


def _clock_stop(view, now, polls_done):
    status = view.get('invoice_status')
    deadline = _deadline(view, now)
    if status == 'complete':
        return _result('deliver', 'complete', view.get('invoice_id'))
    if status == 'blocked':
        return _result('stop', 'blocked', view.get('invoice_id'))
    if status in _FAILED:
        return _result('stop', status, view.get('invoice_id'))
    if status == 'expired':
        return _result('stop', 'expired', view.get('invoice_id'))

    if deadline is not None:
        if _payment_seen(view):
            if now >= deadline + IN_FLIGHT_GRACE:
                return _result('stop', 'in_flight_timeout', view.get('invoice_id'))
        elif now >= deadline:
            return _result('stop', 'expired', view.get('invoice_id'))
        return None

    if polls_done >= MAX_READS_WITHOUT_CLOCK:
        return _result('stop', 'poll_cap', view.get('invoice_id'))
    return None


def evaluate(situation):
    """Return the next action for one synthetic situation.

    situation keys: payload, purchase_approved, fresh_approval,
    known_invoice_id, known_state (open, complete, expired, failed, blocked),
    polls_done, now (ISO-8601).
    """
    approved = bool(situation.get('purchase_approved'))
    fresh = bool(situation.get('fresh_approval'))
    known_id = _text(situation.get('known_invoice_id'))
    known_state = situation.get('known_state') or ('open' if known_id else None)
    polls_done = int(situation.get('polls_done') or 0)
    now = _parse_time(situation.get('now'))

    if situation.get('payload') is None:
        if known_id and known_state == 'open':
            return _result('poll', 'reconcile', known_id)
        if known_id and known_state == 'complete':
            return _result('deliver', 'complete', known_id)
        if known_id and known_state == 'blocked':
            return _result('stop', 'blocked', known_id)
        if _may_place(approved, fresh, known_id, known_state):
            return _result('ready', 'approved', may_place_order=True)
        if not approved:
            return _result('need_approval', 'approval')
        return _result('need_approval', known_state or 'approval', known_id)

    view = parse_tool_result(situation.get('payload'))
    if view['kind'] == 'unparsed':
        return _result('stop', 'unparsed', known_id)
    if view['kind'] == 'ambiguous':
        return _result('stop', 'ambiguous', None, view['invoice_ids'])

    code = view.get('error_code')
    if code == 'PAYMENT_UNCERTAIN':
        invoice_id = view.get('invoice_id') or known_id
        if invoice_id:
            return _result('poll', 'payment_uncertain', invoice_id)
        return _result('stop', 'payment_uncertain')
    if code in _RETRYABLE:
        if polls_done >= MAX_READS_WITHOUT_CLOCK:
            return _result('stop', 'poll_cap', view.get('invoice_id') or known_id)
        return _result('retry_read', 'service_unavailable', view.get('invoice_id') or known_id)
    if code in _LOOKUP_MISS:
        return _result('stop', 'not_found', view.get('invoice_id') or known_id)
    if code:
        return _result('stop', code.lower(), view.get('invoice_id') or known_id)

    invoice_id = view.get('invoice_id')
    if invoice_id and known_id and invoice_id != known_id and known_state not in {'expired', 'failed'}:
        return _result('stop', 'duplicate_invoice', known_id, [invoice_id])
    if not invoice_id:
        return _result('stop', 'missing_id', known_id)

    clock = _clock_stop(view, now, polls_done)
    if clock:
        return clock
    reason = view.get('invoice_status') or view.get('payment_status') or 'pending'
    return _result('poll', reason, invoice_id)
