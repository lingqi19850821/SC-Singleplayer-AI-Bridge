"""Unit Tips require new durable learning and a delivered public name.

Startup instructions and guidance about visible effects have separate gates.
"""
import json
from pathlib import Path

from .experience import _bytes, _connect, _now, _positive, _text


class TipsRuntime:
    def __init__(self, store, *, profile_id, panel_scope=None):
        self.profile = _text(profile_id, 'profile_id')
        self.db, self._owns = _connect(store)
        scope = getattr(store, 'scope', panel_scope)
        self._tips = json.loads(Path(__file__).with_name('tips_runtime.json').read_text(encoding='utf-8'))['items']
        self._seen_signals = set()
        self.isolated = getattr(store, 'knowledge_mode', None) == 'isolated_scope'
        self._shared = not self.isolated and getattr(store, '_shared_attached', False)
        self._unit_tips = {}
        for tip in self._tips:
            if tip['gate'] == 'any_known_name':
                for name in tip['unit_names']:
                    self._unit_tips.setdefault(name.casefold(), set()).add(tip['id'])
        for statement in (
            '''CREATE TABLE IF NOT EXISTS tips_reference_v1(tip_id TEXT PRIMARY KEY,payload TEXT NOT NULL)''',
            '''CREATE TABLE IF NOT EXISTS tips_panel_scope_v1(
               profile TEXT NOT NULL, scope TEXT NOT NULL, PRIMARY KEY(profile,scope))''',
            '''CREATE TABLE IF NOT EXISTS tips_button_name_v1(
               profile TEXT NOT NULL, name TEXT NOT NULL, source_ref TEXT NOT NULL,
               observed_at_utc TEXT NOT NULL, PRIMARY KEY(profile,name))''',
            '''CREATE TABLE IF NOT EXISTS tips_delivery_v1(
               profile TEXT NOT NULL, tip_id TEXT NOT NULL, offered_at_utc TEXT NOT NULL,
               delivered_at_utc TEXT, PRIMARY KEY(profile,tip_id))''',
            '''CREATE TABLE IF NOT EXISTS tips_public_gate_v1(
               profile TEXT NOT NULL, tip_id TEXT NOT NULL, source_ref TEXT NOT NULL,
               observed_at_utc TEXT NOT NULL, PRIMARY KEY(profile,tip_id))''',
            '''CREATE TABLE IF NOT EXISTS tips_learning_start_v1(
               profile TEXT PRIMARY KEY, prior_kinds TEXT NOT NULL)''',
            '''CREATE TABLE IF NOT EXISTS tips_unit_gate_v2(
               profile TEXT NOT NULL, tip_id TEXT NOT NULL, source_ref TEXT NOT NULL,
               PRIMARY KEY(profile,tip_id))''',
        ):
            self.db.execute(statement)
        self.db.executemany('INSERT OR REPLACE INTO tips_reference_v1 VALUES(?,?)',
                           [(tip['id'],json.dumps(tip,ensure_ascii=False)) for tip in self._tips])
        self._bind_learning(store)
        self.db.commit()
        if scope is not None:
            self.bind_panel_scope(scope)

    def _bind_learning(self, store):
        # A suspended Host can reopen only the panel DB to finish a receipt.
        # Reuse its original boundary. Never take a new snapshot on reattach.
        row = self.db.execute('SELECT prior_kinds FROM tips_learning_start_v1 WHERE profile=?',
                              (self.profile,)).fetchone()
        if row is None and callable(getattr(store, '_durable_kinds', None)):
            # The catalog assigns every durable kind either partial_learned or
            # fully_known. No card, stat threshold or observation timer here.
            prior = None if self.isolated else sorted(store._durable_kinds())
            row = (json.dumps(prior),)
            self.db.execute('INSERT INTO tips_learning_start_v1 VALUES(?,?)', (self.profile, row[0]))
        kinds = json.loads(row[0]) if row else None
        self._prior = frozenset(kinds or ())
        if row and kinds is None:
            self.isolated = True
        if self.isolated or kinds is None:
            self._unit_tips.clear()
            return
        # A single Tip can match several names. Even with a pre-upgrade DB
        # where only the learning records survive, don't offer a previously
        # matched Tip again for another unit. Do not invent delivery receipts.
        blocked = {r[0] for r in self.db.execute(
            'SELECT tip_id FROM tips_unit_gate_v2 WHERE profile=?', (self.profile,))}
        for schema in (('main', 'shared') if self._shared else ('main',)):
            for kind, name in self.db.execute(f'SELECT kind,name FROM {schema}.learned_unit_name_v1'):
                if kind in self._prior:
                    blocked.update(self._unit_tips.get(name.casefold(), ()))
        self._exclude_matches(blocked)
        if not self._shared:
            return
        self.db.execute('''CREATE TABLE IF NOT EXISTS shared.tips_unit_history_v1(
            tip_id TEXT PRIMARY KEY, profile TEXT NOT NULL, delivered_at_utc TEXT)''')
        # Reconcile acknowledgements that arrived while the main API was suspended.
        self._sync_receipts()

    def _exclude_matches(self, ids):
        if ids:
            self._unit_tips = {name: tips - ids for name, tips in self._unit_tips.items()
                               if not tips.issubset(ids)}

    def _sync_receipts(self):
        if self._shared and not self.isolated:
            self.db.execute('''INSERT INTO shared.tips_unit_history_v1
                SELECT d.tip_id, d.profile, d.delivered_at_utc FROM main.tips_delivery_v1 d
                JOIN main.tips_reference_v1 t ON d.tip_id=t.tip_id
                WHERE d.profile=? AND d.delivered_at_utc IS NOT NULL
                AND json_extract(t.payload,'$.gate')='any_known_name'
                ON CONFLICT(tip_id) DO UPDATE SET delivered_at_utc=excluded.delivered_at_utc
                WHERE delivered_at_utc IS NULL''', (self.profile,))

    def _readable(self):
        source = 'SELECT tip_id FROM main.tips_delivery_v1 WHERE profile=?'
        if self._shared and not self.isolated:
            source += ' UNION SELECT tip_id FROM shared.tips_unit_history_v1 WHERE delivered_at_utc IS NOT NULL'
        return '(' + source + ')'

    def close(self):
        if self._owns:
            self.db.close()

    def reference_read(self, *, tip_id=None, query=None, cursor=None, limit=32):
        """Read local offers and acknowledged unit Tips in the same shared knowledge store.

        ``query`` searches offered Tips only (never ``tips_reference_v1``
        rows that were not offered), case-insensitively. The complete query
        matches as a substring of id/text/unit or button names, or every
        whitespace-separated token matches at least one of those fields.
        """
        if tip_id is not None:
            if query is not None:
                return {'status':'rejected','reason':'invalid_reference_arguments','source':'tips'}
            row=self.db.execute(f'SELECT r.payload FROM tips_reference_v1 r JOIN {self._readable()} d '
                'ON d.tip_id=r.tip_id WHERE r.tip_id=?',(self.profile,tip_id)).fetchone()
            return ({'status':'ok','source':'tips','entry':json.loads(row[0])} if row else
                    {'status':'not_learned','source':'tips','tip_id':tip_id})
        if query is not None:
            if not isinstance(query,str) or not query.strip() or cursor is not None:
                return {'status':'rejected','reason':'invalid_reference_arguments','source':'tips'}
            rows=self.db.execute('SELECT r.tip_id, r.payload FROM tips_reference_v1 r '
                f'JOIN {self._readable()} d ON d.tip_id=r.tip_id ORDER BY r.tip_id',
                (self.profile,)).fetchall()
            folded=query.strip().casefold();tokens=folded.split();matched=[]
            for offered_id,payload in rows:
                tip=json.loads(payload)
                fields=[offered_id,str(tip.get('text',''))]
                fields+=[str(name) for name in tip.get('unit_names') or () if isinstance(name,str)]
                fields+=[str(name) for name in tip.get('button_names') or () if isinstance(name,str)]
                fields=[field.casefold() for field in fields]
                if (any(folded in field for field in fields)
                        or all(any(token in field for field in fields) for token in tokens)):
                    matched.append({'id':offered_id,'text':tip.get('text')})
            return {'status':'ok','source':'tips','query':query,
                    'tip_ids':[item['id'] for item in matched],'tips':matched}
        if cursor is not None and not self.db.execute(f'SELECT 1 FROM {self._readable()} WHERE tip_id=?',
                                                     (self.profile,cursor)).fetchone():
            return {'status':'rejected','reason':'invalid_reference_cursor','source':'tips'}
        rows=self.db.execute(f'SELECT d.tip_id, r.payload FROM {self._readable()} d JOIN tips_reference_v1 r '
                             'ON r.tip_id=d.tip_id WHERE d.tip_id>? ORDER BY d.tip_id LIMIT ?',
                             (self.profile,cursor or '',limit+1)).fetchall()
        page=rows[:limit]
        return {'status':'ok','source':'tips','entries':[{'tip_id':row[0]} for row in page],
                'tips':[{'id':row[0],'text':json.loads(row[1]).get('text')} for row in page],
                'next_cursor':rows[limit-1][0] if len(rows)>limit else None}

    def bind_panel_scope(self, scope):
        """Record scope provenance only; internal panel names grant no Tip gates."""
        scope = _text(scope, 'panel_scope')
        exists = self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='panel_name'").fetchone()
        if not exists:
            raise ValueError('panel_name table required: use the existing PanelKnowledge SQLite')
        self.db.execute('INSERT OR IGNORE INTO tips_panel_scope_v1 VALUES(?,?)',
                        (self.profile, scope))
        self.db.commit()

    def observe_button_names(self, names, *, source_ref):
        """Compatibility hook. A command card cannot trigger a unit Tip."""
        _text(source_ref, 'source_ref')
        if not isinstance(names, list):
            raise ValueError('names must be a list of legal public button labels')
        for name in names:
            _text(name, 'button name')

    def observe_public_names(self, names, *, source_ref):
        """Match a delivered name only after the unit entered this knowledge history."""
        _text(source_ref, 'source_ref')
        if not isinstance(names, list):
            raise ValueError('names must be a list of legal public names')
        known = {_text(name, 'public name').casefold() for name in names}
        matched = known.intersection(self._unit_tips)
        if not matched:
            return
        # An observed name or completion message alone isn't a learning record.
        # Local name rows belong to the same durable catalog as the prior kinds.
        new_names = {name.casefold() for kind, name in self.db.execute(
            'SELECT kind,name FROM main.learned_unit_name_v1') if kind not in self._prior}
        unlocked = set().union(*(self._unit_tips[name] for name in matched & new_names))
        if unlocked:
            with self.db:
                self.db.executemany('INSERT OR IGNORE INTO tips_unit_gate_v2 VALUES(?,?,?)',
                    [(self.profile, tip_id, source_ref) for tip_id in sorted(unlocked)])
            self._exclude_matches(unlocked)

    def observe_view_signals(self, view, *, source_ref):
        """Only called for an acknowledged public view. Never infer a launch from a Carrier."""
        if self.isolated or view.get('status') != 'observed' or view.get('temporal') == 'last_observed_not_current':
            return
        if len(self._seen_signals) == 3:
            return
        signals = set()
        fighters = view.get('interceptors')
        if isinstance(fighters, dict) and any(isinstance(g, dict) and type(g.get('count')) is int
                                              and g['count'] > 0 for g in fighters.values()):
            signals.add('API-INTERCEPTORS')
        rows = view.get('units') or ()
        for row in rows.values() if isinstance(rows, dict) else rows:
            if not isinstance(row, dict):
                continue
            if row.get('relation') == 'own' and type(row.get('larva_count')) is int:
                signals.add('API-LARVA')
            if 'irradiated' in (row.get('visible_states') or ()):
                signals.add('API-IRRADIATED')
        fresh = signals - self._seen_signals
        if fresh:
            self.db.executemany('INSERT OR IGNORE INTO tips_public_gate_v1 VALUES(?,?,?,?)',
                                [(self.profile, key, source_ref, _now()) for key in fresh])
            self.db.commit()
            self._seen_signals.update(fresh)

    def pending(self, *, limit, text_budget_bytes, capabilities=(), startup_only=False):
        """Budgeted offers. Only acknowledge after the response reaches the player.

        capabilities must come from the host's actual lifecycle implementation;
        values are restart/objectives/save/load, not inferred from Tip text.
        Byte budget covers compact UTF-8 JSON of the complete items array.
        """
        _positive(limit, 'limit'); _positive(text_budget_bytes, 'text_budget_bytes')
        if type(startup_only) is not bool:
            raise ValueError('startup_only must be bool')
        if not isinstance(capabilities, (tuple, list, set, frozenset)):
            raise ValueError('capabilities must be an explicit collection')
        if any(not isinstance(c, str) for c in capabilities):
            raise ValueError('capability names must be strings')
        capabilities = set(capabilities)
        unit_gates = {r[0] for r in self.db.execute(
            'SELECT tip_id FROM tips_unit_gate_v2 WHERE profile=?', (self.profile,))}
        public_gates = {r[0] for r in self.db.execute(
            'SELECT tip_id FROM tips_public_gate_v1 WHERE profile=?', (self.profile,))}
        delivered = {r[0] for r in self.db.execute('''SELECT tip_id FROM tips_delivery_v1
            WHERE profile=? AND delivered_at_utc IS NOT NULL''', (self.profile,))}
        if self._shared and not self.isolated and unit_gates:
            delivered.update(r[0] for r in self.db.execute('''SELECT tip_id FROM shared.tips_unit_history_v1
                WHERE profile<>? OR delivered_at_utc IS NOT NULL''', (self.profile,)))
        candidates = []
        for tip in self._tips:
            if tip['id'] in delivered or not set(tip['requires']).issubset(capabilities):
                continue
            if (startup_only or self.isolated) and tip['gate'] != 'startup':
                continue
            if tip['gate'] == 'visible_signal' and tip['id'] not in public_gates:
                continue
            if tip['gate'] == 'any_known_name' and tip['id'] not in unit_gates:
                continue
            candidates.append(tip)
        chosen = candidates[:limit]
        items = [dict(id=t['id'], source_ids=t['source_ids'], text=t['text'],
                      source_kind=t.get('source_kind','user_selected_original_game_tip'),
                      effect_runtime_verified=False) for t in chosen]
        required = _bytes(items)
        if required > text_budget_bytes:
            return dict(status='budget_required', required_text_budget_bytes=required,
                        text_budget_bytes=text_budget_bytes, items=[],
                        has_more=bool(candidates))
        with self.db:
            if self._shared and not self.isolated and any(t['id'] in unit_gates for t in chosen):
                self.db.executemany('INSERT OR IGNORE INTO shared.tips_unit_history_v1 VALUES(?,?,NULL)',
                    [(t['id'], self.profile) for t in chosen if t['id'] in unit_gates])
                reserved = {r[0] for r in self.db.execute('''SELECT tip_id FROM shared.tips_unit_history_v1
                    WHERE profile=? AND delivered_at_utc IS NULL''', (self.profile,))}
                items = [r for r in items if r['id'] not in unit_gates or r['id'] in reserved]
                required = _bytes(items)
            self.db.executemany('''INSERT OR IGNORE INTO tips_delivery_v1
                (profile,tip_id,offered_at_utc) VALUES(?,?,?)''',
                [(self.profile, tip['id'], _now()) for tip in items])
        return dict(status='ok', items=items, text_bytes=required,
                    has_more=len(candidates) > len(chosen))

    def acknowledge(self, tip_ids):
        """Acknowledge only previously offered IDs; no name or skill unlocks."""
        if not isinstance(tip_ids, list):
            raise ValueError('tip_ids must be a list')
        for tip_id in tip_ids:
            _text(tip_id, 'tip_id')
            if not self.db.execute('SELECT 1 FROM tips_delivery_v1 WHERE profile=? AND tip_id=?',
                                   (self.profile, tip_id)).fetchone():
                raise ValueError('tip was never offered to this profile')
        with self.db:
            self.db.executemany('''UPDATE tips_delivery_v1 SET delivered_at_utc=?
                WHERE profile=? AND tip_id=? AND delivered_at_utc IS NULL''',
                [(_now(), self.profile, tip_id) for tip_id in tip_ids])
            self._sync_receipts()
