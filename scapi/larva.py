"""Attach only current own brood counts and issue one native selection."""

import secrets
import struct

from tools.stage2_readprobe import ProbeError


_HEADER = struct.Struct('<5I')
_ROW = struct.Struct('<2I')


class BroodChanged(ValueError):
    """The table or its projected mother no longer matches this view."""


def read_broods(client, state):
    address = getattr(client, 'larva_address', None)
    if address is None:
        return {}
    try:
        raw = client.reader.read(address, _HEADER.size)
        magic, epoch, serial, operation, count = _HEADER.unpack(raw)
        if (magic != 0x31564C53 or epoch != state['epoch'] or operation != 15
                or operation != state['operation'] or serial != state['serial']
                or serial != state['completed_serial'] or serial != state['view_serial']
                or not 0 <= count <= state['view_count'] <= 1700):
            raise BroodChanged()
        data = client.reader.read(address + _HEADER.size, count * _ROW.size) if count else b''
        if len(data) != count * _ROW.size or raw != client.reader.read(address, _HEADER.size):
            raise BroodChanged()
        result = {}
        for identity, children in _ROW.iter_unpack(data):
            if not 1 <= identity <= 0x07ffffff or identity in result or children > 1700 - count:
                raise BroodChanged()
            result[identity] = children
        if sum(result.values()) > 1700 - count:
            raise BroodChanged()
        return result
    except (OSError, ProbeError, struct.error) as error:
        raise BroodChanged() from error


def attach_broods(knowledge, units, broods):
    if not broods:
        return
    mothers = {knowledge.token('type', kind) for kind in (131, 132, 133)}
    counts = {knowledge.token('entity', f'lifetime:{identity}'): n for identity, n in broods.items()}
    for unit in units:
        token = unit.get('entity_token')
        if token in counts:
            if unit.get('relation') != 'own' or unit.get('type_token') not in mothers:
                raise BroodChanged()
            unit['larva_count'] = counts.pop(token)
    if counts:
        raise BroodChanged()


def _refused(reason):
    return {'status': 'rejected', 'reason': reason, 'command_sent': False, 'automatic_retry': False}


def select_larva(api, mother_token=None):
    if getattr(api._client, 'larva_address', None) is None:
        return _refused('larva_selection_unavailable')
    if mother_token is None:
        result = api._select('same-larva', 0, 0)
    else:
        # Resolve an opaque entity token privately. This read never changes
        # selection. The sole charged action rechecks the current mother and
        # children on the UI thread, including after a rate-limit wait.
        reply = api._request('observe-view', 0, 0, api._epoch)
        if not reply or reply['result'] != 'ok':
            return _refused(reply['result'] if reply else 'larva_view_unconfirmed')
        state = reply['developer_after']
        if state['epoch'] != api._epoch:
            return _refused('stale_epoch')
        try:
            broods = read_broods(api._client, state)
        except BroodChanged:
            return _refused('observation_changed_during_read')
        matches = [identity for identity in broods
                   if api._knowledge.token('entity', f'lifetime:{identity}') == mother_token]
        if len(matches) != 1:
            return _refused('larva_mother_not_in_view')
        result = api._select('select-larva', matches[0], secrets.randbits(31))
    if result['status'] == 'selected':
        ticket = result['selection']
        if ticket['epoch'] != api._epoch or not 1 <= ticket['count'] <= (12 if mother_token is None else 1):
            return {'status': 'outcome_unknown', 'reason': 'selection_changed_during_read',
                    'automatic_retry': False}
    if result.get('reason') == 'no_selectable_unit':
        return _refused('no_selectable_larva_in_view')
    return result
