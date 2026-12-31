import http.server
import json
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nodes


class Fake(http.server.BaseHTTPRequestHandler):
    code, age, simulates = 200, 3, True

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['content-length'])))
        kind = type(self)
        if self.path.endswith('/getblock'):
            answer = {'blockID': 'aa', 'block_header': {'raw_data': {
                'number': 500, 'timestamp': (time.time() - kind.age) * 1000}}}
        elif self.path.endswith('/triggerconstantcontract'):
            answer = ({'result': {'result': True}, 'energy_used': 64285} if kind.simulates else
                      {'result': {'code': 'CONTRACT_VALIDATE_ERROR', 'message': 'this node does not support constant'}})
        elif self.path.endswith('/estimateenergy'):
            answer = {'result': {'code': 'CONTRACT_VALIDATE_ERROR'}}
        elif self.path.endswith('/getnodeinfo'):
            answer = {'configNodeInfo': {'codeVersion': '4.8.3'}}
        elif body.get('method') == 'eth_getBlockByNumber':
            answer = {'result': {'number': hex(500), 'timestamp': hex(int(time.time() - kind.age)), 'hash': '0xaa'}}
        else:
            answer = {'result': hex(64285)} if kind.simulates else {'error': {'message': 'no'}}
        text = json.dumps(answer).encode()
        self.send_response(kind.code)
        self.send_header('access-control-allow-origin', '*')
        self.send_header('content-length', str(len(text)))
        self.end_headers()
        self.wfile.write(text)

    def log_message(self, *_):
        pass


class ProbeTest(unittest.TestCase):
    def setUp(self):
        Fake.code, Fake.age, Fake.simulates = 200, 3, True
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Fake)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        url = f'http://127.0.0.1:{self.server.server_port}'
        self.node = {'id': 'x', 'operator': 'X', 'network': 'mainnet', 'http': url, 'jsonrpc': url, 'source': None,
                     'limit_without_key': None, 'pause_seconds': 0}
        patch = mock.patch.object(nodes.time, 'sleep')
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def test_good_node(self):
        for api in ('http', 'jsonrpc'):
            row = nodes.probe(self.node, api)
            self.assertEqual((row['state'], row['block'], row['energy_for_usdt_transfer']), ('ok', 500, 64285))
        row = nodes.probe(self.node, 'http')
        self.assertTrue(nodes.fit(row))
        self.assertIs(row['estimateenergy'], False)
        self.assertEqual(row['version'], '4.8.3')

    def test_late_node_is_not_fit(self):
        Fake.age = 52
        row = nodes.probe(self.node, 'http')
        self.assertEqual(row['state'], 'late')
        self.assertFalse(nodes.fit(row))

    def test_node_without_simulation_is_not_fit(self):
        Fake.simulates = False
        row = nodes.probe(self.node, 'http')
        self.assertEqual((row['state'], row['usdt_simulation']), ('ok', False))
        self.assertFalse(nodes.fit(row))

    def test_refusals_have_their_own_state(self):
        for code, state in ((429, 'limited'), (403, 'refused'), (401, 'needs key'), (500, 'no answer')):
            Fake.code = code
            self.assertEqual(nodes.probe(self.node, 'http')['state'], state)

    def test_node_that_knows_the_number_but_gives_no_block(self):
        with mock.patch.object(nodes, 'head_of', side_effect=nodes.NoAnswer('no answer', 'HTTP 500')):
            self.assertEqual(nodes.probe(self.node, 'jsonrpc')['state'], 'number only')
            self.assertEqual(nodes.probe(self.node, 'http')['state'], 'no answer')

    def test_limit_during_simulation_is_unknown_and_not_a_no(self):
        with mock.patch.object(nodes, 'simulate', side_effect=nodes.NoAnswer('limited', 'HTTP 429')):
            self.assertIsNone(nodes.probe(self.node, 'http')['usdt_simulation'])


class CompareTest(unittest.TestCase):
    def rows(self, count):
        return [{'network': 'mainnet', 'api': 'http', 'url': str(i), 'state': 'ok', 'block': 100 + i, 'detail': None}
                for i in range(count)]

    def run_with(self, hashes):
        rows = self.rows(len(hashes))
        nodes.compare_blocks(rows, lambda api, url, height: hashes[int(url)], pause=0)
        return [row['state'] for row in rows]

    def test_one_node_on_another_chain(self):
        self.assertEqual(self.run_with(['a', 'a', 'b']), ['ok', 'ok', 'different block'])

    def test_no_majority_accuses_nobody(self):
        self.assertEqual(self.run_with(['a', 'a', 'b', 'b']), ['ok'] * 4)

    def test_missing_answer_accuses_nobody(self):
        self.assertEqual(self.run_with(['a', 'a', None]), ['ok'] * 3)


class FeesTest(unittest.TestCase):
    parameters = {'getEnergyFee': 100, 'getTransactionFee': 1000, 'getMultiSignFee': 1000000,
                  'getUpdateAccountPermissionFee': 100000000}
    history = '0:100,1726747200000:210,1756468800000:100'

    def describe(self, proposals):
        return nodes.describe_fees(self.parameters, self.history, proposals, 1000)

    def test_burn_and_date(self):
        fee = self.describe([])
        self.assertEqual(fee['usdt_transfer_burn_trx'], {'receiver_has_usdt': 6.43, 'receiver_has_no_usdt': 13.03})
        self.assertEqual(fee['energy_price_since'], '2025-08-29')
        self.assertIn('No open vote', nodes.fee_text(fee))

    def test_only_open_votes_on_fees_are_shown(self):
        votes = [{'proposal_id': 1, 'expiration_time': 2000, 'parameters': [{'key': 11, 'value': 50}], 'approvals': ['a']},
                 {'proposal_id': 2, 'expiration_time': 2000, 'parameters': [{'key': 104, 'value': 1}]},
                 {'proposal_id': 3, 'expiration_time': 2000, 'state': 'APPROVED', 'parameters': [{'key': 11, 'value': 9}]},
                 {'proposal_id': 4, 'expiration_time': 500, 'parameters': [{'key': 11, 'value': 9}]}]
        fee = self.describe(votes)
        self.assertEqual([vote['proposal'] for vote in fee['open_votes']], [1, 2])
        text = nodes.fee_text(fee)
        self.assertIn('`getEnergyFee` from 100 to 50, 1 approvals', text)
        self.assertNotIn('proposal/2', text)


class HistoryTest(unittest.TestCase):
    def test_only_seven_days_count(self):
        now = 1_800_000_000
        rows = [{'checked_at': nodes.iso(now - days * 86400), 'id': 'x', 'api': 'http', 'state': state}
                for days, state in ((1, 'ok'), (2, 'late'), (8, 'ok'))]
        self.assertEqual(nodes.uptime(rows, now), {('x', 'http'): (1, 2)})

    def test_list_is_complete(self):
        for node in json.loads((nodes.ROOT / 'nodes.json').read_text()):
            self.assertTrue(node['http'] or node['jsonrpc'])
            self.assertIn(node['network'], ('mainnet', 'nile', 'shasta'))


if __name__ == '__main__':
    unittest.main()
