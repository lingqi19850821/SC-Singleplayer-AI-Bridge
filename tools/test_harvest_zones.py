"""Exercise the ordinary resource and own-unit reads with synthetic native buffers."""
import struct
import unittest

from scapi.resource_sites import ROW, VISIBILITY, VISIBILITY_MAGIC
from tools import test_harvesting, test_observation_delivery


# Among the Ruins: observed positions in the first base, in world pixels.
FIELD = [(352, 1872), (256, 1872), (224, 1904), (288, 1936), (352, 1936),
         (192, 1872), (320, 1904), (160, 1840), (224, 1840), (320, 1840), (192, 1808)]
GAS = (736, 1856)


class TransportAreas(unittest.TestCase):
    def setUp(self):
        f = self.f = test_harvesting.WorkerObservations()
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.rows = [(41, 2)] * 3 + [(131, 3), (132, 3)]
        f.table = [(1, 1, 192, 1808, 4), (2, 2, *GAS, 4), (3, 1, 320, 1840, 4),
                   (4, 3, -1, -1, 0), (5, 3, -1, -1, 0)]
        f.state.update(own_count=5, camera_max_y=2688)
        self.base = {4: (384, 1680), 5: (144, 1680)}
        self.stage = f.stage
        self.state = f.state
        self.original_read = f.read
        self.stage._client.reader.read = self.read
        self.records = []

    def read(self, address, size):
        s = self.state
        if address == s['own_address']:
            raw = bytearray(self.original_read(address, size))
            for number, pos in self.base.items():
                struct.pack_into('<ii', raw, (number-1)*68+8, *pos)
            return raw
        if address == s['view_address']:
            return self.resources
        if address == s['terrain_address']:
            return VISIBILITY.pack(VISIBILITY_MAGIC, 2, size, 8, 27, 99, 96, 96, 3,
                                   96*96, 0, 0, 640, 384) + bytes(size-56)
        if 0x6af898 <= address < 0x6af898+8*228:
            return struct.pack('<4h', 11, 11, 11, 11)
        return self.original_read(address, size)

    def census(self, minerals=FIELD, gas=(GAS,), budget=1700):
        rows = []
        for kind, sites, hw, hh in ((176, minerals, 32, 16), (149, gas, 64, 32)):
            for x, y in sites:
                rows.append(ROW.pack(0, x, y, 4 if kind == 176 else 1, 0, 0, 0, 0, kind, 1,
                                     x-hw, y-hh, x+hw, y+hh, 0, 0, 0, -1, -1, 0))
        self.resources = b''.join(rows)
        self.state.update(operation=48, view_count=len(rows), view_serial=7,
                          terrain_bytes=56+96*96//8)
        try:
            return self.stage.resource_sites(unit_budget=budget)
        finally:
            self.state['operation'] = 38

    def roster(self):
        result = self.f.roster()
        self.assertEqual(result['status'], 'observed')
        self.f.auto._record(self.records, 'own_units', result)
        return result['units']

    def test_first_mission_geometry_is_information_only(self):
        sites = self.census()
        self.assertEqual(sites['status'], 'observed')
        sites['sites'].clear()  # the public return is not the internal geometry
        a, b, c, base, other = self.roster()
        zones = base['harvest_zones']
        self.assertEqual(len(zones['mineral']), 1)
        self.assertEqual(len(zones['gas']), 1)
        self.assertNotIn('harvest_zones', other)
        self.assertEqual(base['gatherers'], {'mineral': 2, 'gas': 1})
        self.assertEqual(a['position'], {'x': 192, 'y': 1808})
        self.assertEqual(b['position_basis'], 'gathering_site')
        self.assertEqual(set(zones), {'mineral', 'gas'})
        self.assertEqual(self.records[0]['result']['units'][base['entity_token']]['harvest_zones'], zones)
        poly = zones['mineral'][0]
        self.assertEqual((min(x for x, y in poly), max(y for x, y in poly)), (117, 1963))
        self.assertTrue(inside(poly, (282, 1756)))  # inside the Den footprint
        self.assertFalse(inside(poly, (320, 1504)))
        self.assertFalse(inside(poly, (140, 1700)))  # inside a naive axis-aligned box
        self.assertTrue(inside(zones['gas'][0], (560, 1768)))
        self.assertFalse(inside(zones['gas'][0], (560, 1700)))
        self.assertEqual([call[0] for call in self.f.requests], ['resource-sites', 'own-overview'])
        self.assertNotIn('harvest_zones', self.stage._last_own_by_command_identity[4])

    def test_no_chatter_and_reassignment_without_changing_selection(self):
        self.census()
        *_, base, _ = self.roster()
        self.assertIn('harvest_zones', base)
        self.records.clear()
        self.f.x += 100
        self.roster()
        self.assertEqual(self.records, [])
        self.f.table[0] = (1, 1, 224, 1840, 4)
        self.assertEqual(self.roster()[-2]['harvest_zones'], base['harvest_zones'])
        # The private _delivery_result retains the baseline. Only the patch is sent.
        self.assertEqual(self.records[0]['update'], 'patch')
        self.assertNotIn('harvest_zones', str(self.records[0]['result']))
        self.records.clear()
        self.f.table[1] = (2, 2, *GAS, 5)
        *_, near, far = self.roster()
        self.assertNotIn('gas', near['harvest_zones'])
        self.assertIn('gas', far['harvest_zones'])
        self.assertIn('harvest_zones', str(self.records[0]['result']))
        self.records.clear()
        self.f.table = [(4, 3, -1, -1, 0), (5, 3, -1, -1, 0)]
        self.assertFalse(any('harvest_zones' in row for row in self.roster()))
        self.assertIn('harvest_zones', str(self.records[-1]['result']['remove']))

    def test_separate_patches_and_geysers_only_at_observed_receivers(self):
        self.census(FIELD + [(1104, 1728)], (GAS, (800, 1344)))
        self.f.table[2] = (3, 2, 800, 1344, 4)
        *_, actual, nearer = self.roster()
        self.assertNotIn('harvest_zones', nearer)
        zones = actual['harvest_zones']
        self.assertEqual(len(zones['gas']), 2)
        self.assertLess(max(x for x, y in zones['mineral'][0]), 420)
        self.f.table[2] = (3, 1, 1104, 1728, 4)
        self.assertEqual(len(self.roster()[-2]['harvest_zones']['mineral']), 2)
        self.f.table[0] = (1, 1, 192, 1808, 0)
        self.f.table[2] = (3, 1, -1, -1, 4)
        self.assertNotIn('mineral', self.roster()[-2]['harvest_zones'])

    def test_missing_census_changed_identity_and_missing_bridge(self):
        self.assertFalse(any('harvest_zones' in row for row in self.roster()))
        self.census()
        self.assertIn('harvest_zones', self.roster()[-2])
        self.stage._creation += 1
        self.assertFalse(any('harvest_zones' in row for row in self.roster()))
        self.census()
        self.state['tile_pointer'] += 4
        self.assertFalse(any('harvest_zones' in row for row in self.roster()))
        self.census()
        self.assertEqual(self.census(budget=1)['status'], 'larger_observation_budget_required')
        self.assertFalse(any('harvest_zones' in row for row in self.roster()))
        self.census()
        self.stage._client.harvest_address = None
        self.assertFalse(any('harvest_zones' in row for row in self.roster()))

    def test_missing_identity_only_omits_optional_geometry(self):
        creation = self.stage._creation
        del self.stage._creation
        sites = self.census()
        self.assertEqual(sites['status'], 'observed')
        self.stage._creation = creation
        base = self.roster()[-2]
        self.assertEqual(base['gatherers'], {'mineral': 2, 'gas': 1})
        self.assertNotIn('harvest_zones', base)

    def test_depletion_lost_base_and_unavailable_location(self):
        self.census()
        self.assertIn('harvest_zones', self.roster()[-2])
        self.census([], ())
        self.assertFalse(any('harvest_zones' in row for row in self.roster()))
        self.census()
        self.f.table.pop(3)
        self.assertFalse(any('harvest_zones' in row for row in self.roster()))

    def test_outbox_retries_geometry_change_without_replaying_a_command(self):
        delivery = test_observation_delivery.TestDelivery()
        delivery.setUp()
        self.addCleanup(delivery.doCleanups)
        self.census()
        before = self.roster()
        base = before[-2]['entity_token']
        delivery.sample(10, before, 'own_units')
        delivery.acknowledge()
        self.census(FIELD[:-1])
        after = self.roster()
        self.assertNotEqual(before[-2]['harvest_zones'], after[-2]['harvest_zones'])
        delivery.fail_write = True
        with self.assertRaises(OSError):
            delivery.sample(20, after, 'own_units')
        delivery.fail_write = False
        delivery.sample(30, after, 'own_units')
        delivery.acknowledge()
        wire = delivery.confirmed['own_units']['units'][base]
        self.assertEqual(wire['harvest_zones'], after[-2]['harvest_zones'])
        self.assertFalse(delivery.sample(40, after, 'own_units'))
        self.assertEqual(len(delivery.records), 2)

    def test_map_edges_and_both_diagonal_directions(self):
        self.base[4] = (64, 48)
        self.f.table[:3] = [(1, 1, 32, 16, 4), (2, 2, 352, 336, 4), (3, 1, 32, 16, 4)]
        self.census([(32, 16)], [(352, 336)])
        zones = self.roster()[-2]['harvest_zones']
        self.assertIn([0, 0], zones['mineral'][0])
        self.assertTrue(inside(zones['gas'][0], (208, 192)))
        self.base[4] = (640, 48)
        zones = self.roster()[-2]['harvest_zones']
        self.assertFalse(inside(zones['gas'][0], (208, 192)))
        self.assertTrue(inside(zones['gas'][0], (496, 192)))


def inside(poly, point):
    return all((b[0]-a[0])*(point[1]-a[1]) >= (b[1]-a[1])*(point[0]-a[0])
               for a, b in zip(poly, poly[1:]+poly[:1]))
