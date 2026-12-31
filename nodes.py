"""Ask every public TRON node a few read-only questions and write down the answers.

python3 nodes.py          print the state of all nodes now, write nothing
python3 nodes.py pick     print the address of the first mainnet node that is fit for USDT transfers
python3 nodes.py save     also write data/ and the tables in README.md
"""
import csv
import json
import statistics
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
LATE_SECONDS = 30
COMMON_DEPTH = 20
USDT = 'TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t'
USDT_HEX = '0xa614f803b6fd780986a42c78ec9c7f77e6ded13c'
# Two well-known contracts, so that no person's wallet is used: JustLend jUSDT sends, a SunSwap pool receives.
SENDER = 'TXJgMdjVX5dKiQaUi9QobwNxtSQaFqccvd'
SENDER_HEX = '0xea09611b57e89d67fbb33a516eb90508ca95a3e5'
RECEIVER_WORD = '3a10321a4e97a64d9376af42ec07d5fa50294b35'.rjust(64, '0')
TRANSFER = RECEIVER_WORD + '1'.rjust(64, '0')
FEE_PARAMETERS = {
    2: 'getCreateAccountFee', 3: 'getTransactionFee', 7: 'getCreateNewAccountFeeInSystemContract',
    11: 'getEnergyFee', 19: 'getTotalEnergyCurrentLimit', 22: 'getUpdateAccountPermissionFee',
    23: 'getMultiSignFee', 47: 'getMaxFeeLimit', 61: 'getFreeNetLimit', 62: 'getTotalNetLimit',
    68: 'getMemoFee', 72: 'getAllowDynamicEnergy', 73: 'getDynamicEnergyThreshold',
    74: 'getDynamicEnergyIncreaseFactor', 75: 'getDynamicEnergyMaxFactor',
}
HISTORY = ['checked_at', 'id', 'api', 'state', 'seconds_behind', 'answer_ms', 'usdt_simulation']


class NoAnswer(Exception):
    def __init__(self, state, detail):
        super().__init__(detail)
        self.state = state


def post(url, body, timeout=12):
    request = urllib.request.Request(url, json.dumps(body).encode(), {
        'content-type': 'application/json', 'user-agent': 'tron-public-nodes/1.0',
        'origin': 'https://example.com'})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            return json.loads(answer.read()), answer.headers
    except urllib.error.HTTPError as error:
        state = {429: 'limited', 401: 'needs key', 402: 'needs key', 403: 'refused'}.get(error.code, 'no answer')
        raise NoAnswer(state, f'HTTP {error.code}') from None
    except (OSError, ValueError) as error:
        raise NoAnswer('no answer', type(error).__name__) from None


def rpc(url, method, params):
    answer, headers = post(url, {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params})
    if not isinstance(answer, dict) or answer.get('result') is None:
        error = answer.get('error') if isinstance(answer, dict) else None
        raise NoAnswer('no answer', str(error)[:120])
    return answer['result'], headers


def head_of(api, url):
    if api == 'http':
        answer, headers = post(url + '/wallet/getblock', {'detail': False})
        try:
            raw = answer['block_header']['raw_data']
            return raw['number'], raw['timestamp'] / 1000, headers
        except (KeyError, TypeError):
            raise NoAnswer('no answer', 'answer without a block') from None
    block, headers = rpc(url, 'eth_getBlockByNumber', ['latest', False])
    return int(block['number'], 16), int(block['timestamp'], 16), headers


def block_id(api, url, number):
    if api == 'http':
        return post(url + '/wallet/getblock', {'id_or_num': str(number), 'detail': False})[0].get('blockID')
    return rpc(url, 'eth_getBlockByNumber', [hex(number), False])[0]['hash'].removeprefix('0x')


def simulate(api, url):
    """Energy of a USDT transfer, or 0 when the node says that it does not simulate."""
    if api == 'jsonrpc':
        call = {'from': SENDER_HEX, 'to': USDT_HEX, 'data': '0xa9059cbb' + TRANSFER}
        answer, _ = post(url, {'jsonrpc': '2.0', 'id': 1, 'method': 'eth_estimateGas', 'params': [call]})
        return int(answer.get('result') or '0x0', 16)
    answer, _ = post(url + '/wallet/triggerconstantcontract', contract_call())
    if not (answer.get('result') or {}).get('result') or 'message' in answer['result']:
        return 0
    return answer.get('energy_used', 0)


def contract_call():
    return {'owner_address': SENDER, 'contract_address': USDT, 'function_selector': 'transfer(address,uint256)',
            'parameter': TRANSFER, 'visible': True}


def attempt(pause, call, *arguments):
    for wait in (pause, max(5, pause)):
        time.sleep(wait)
        try:
            return call(*arguments)
        except NoAnswer:
            continue
    return None


def estimate_supported(url):
    answer, _ = post(url + '/wallet/estimateenergy', contract_call())
    return bool((answer.get('result') or {}).get('result'))


def probe(node, api):
    url, pause = node[api], node['pause_seconds']
    row = {'id': node['id'], 'operator': node['operator'], 'network': node['network'], 'api': api, 'url': url,
           'source': node['source'], 'limit_without_key': node['limit_without_key'], 'state': 'ok', 'detail': None, 'block': None, 'seconds_behind': None,
           'answer_ms': None, 'usdt_simulation': None, 'energy_for_usdt_transfer': None,
           'estimateenergy': None, 'browser_allowed': None, 'version': None}
    for last in (False, True):
        started = time.monotonic()
        try:
            row['block'], made_at, headers = head_of(api, url)
        except NoAnswer as error:
            row['state'], row['detail'] = error.state, str(error)
            if last:
                if api == 'jsonrpc' and error.state == 'no answer' and attempt(pause, rpc, url, 'eth_blockNumber', []):
                    row['state'] = 'number only'
                return row
            time.sleep(max(10, pause))
            continue
        row['answer_ms'] = round((time.monotonic() - started) * 1000)
        row['seconds_behind'] = max(0, round(time.time() - made_at))
        row['state'], row['detail'] = ('late' if row['seconds_behind'] > LATE_SECONDS else 'ok'), None
        row['browser_allowed'] = headers.get('access-control-allow-origin') in ('*', 'https://example.com')
        break
    if node['network'] == 'mainnet':
        energy = attempt(pause, simulate, api, url)
        row['usdt_simulation'] = None if energy is None else energy > 0
        row['energy_for_usdt_transfer'] = energy or None
        if api == 'http':
            row['estimateenergy'] = attempt(pause, estimate_supported, url)
    if api == 'http':
        info = attempt(pause, post, url + '/wallet/getnodeinfo', {})
        row['version'] = ((info[0].get('configNodeInfo') or {}).get('codeVersion') if info else None)
    return row


def compare_blocks(rows, reader=block_id, pause=1.5):
    """All nodes must show the same block at one height a little below the head."""
    for network in {row['network'] for row in rows}:
        ready = [row for row in rows if row['network'] == network and row['state'] == 'ok']
        if len(ready) < 3:
            continue
        height = min(row['block'] for row in ready) - COMMON_DEPTH
        for row in ready:
            row['_hash'] = attempt(pause, reader, row['api'], row['url'], height)
        seen = [row['_hash'] for row in ready if row['_hash']]
        common = statistics.mode(seen) if seen else None
        agreed = seen.count(common) * 2 > len(seen) if seen else False
        for row in ready:
            found = row.pop('_hash')
            if agreed and found and found != common:
                row['state'], row['detail'] = 'different block', f'height {height}'


def fees(url):
    parameters = {item['key']: item.get('value', 0)
                  for item in post(url + '/wallet/getchainparameters', {})[0]['chainParameter']}
    time.sleep(1.5)
    history = post(url + '/wallet/getenergyprices', {})[0]['prices']
    time.sleep(1.5)
    proposals = post(url + '/wallet/listproposals', {})[0].get('proposals', [])
    return describe_fees(parameters, history, proposals, time.time() * 1000)


def describe_fees(parameters, history, proposals, now_ms):
    changes = [tuple(map(int, item.split(':'))) for item in history.split(',')]
    energy = parameters['getEnergyFee']
    votes = []
    for proposal in proposals:
        waiting = proposal.get('state', 'PENDING') == 'PENDING' and proposal['expiration_time'] > now_ms
        for item in proposal['parameters'] if waiting else []:
            key, value = item.get('key', 0), item.get('value', 0)
            votes.append({'proposal': proposal['proposal_id'], 'parameter': key,
                          'name': FEE_PARAMETERS.get(key), 'changes_a_fee': key in FEE_PARAMETERS,
                          'now': parameters.get(FEE_PARAMETERS.get(key)), 'proposed': value,
                          'approvals': len(proposal.get('approvals', [])),
                          'ends_at': iso(proposal['expiration_time'] / 1000)})
    return {
        'energy_price_sun': energy, 'energy_price_since': iso(changes[-1][0] / 1000)[:10],
        'energy_price_history': [{'from': iso(start / 1000)[:10], 'sun': price} for start, price in changes if start],
        'bandwidth_price_sun': parameters['getTransactionFee'],
        'usdt_transfer_burn_trx': {'receiver_has_usdt': round(64285 * energy / 1e6, 2),
                                   'receiver_has_no_usdt': round(130285 * energy / 1e6, 2)},
        'multisig_fee_trx': parameters['getMultiSignFee'] / 1e6,
        'permission_update_fee_trx': parameters['getUpdateAccountPermissionFee'] / 1e6,
        'open_votes': votes}


def iso(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def look():
    nodes = json.loads((ROOT / 'nodes.json').read_text())
    with ThreadPoolExecutor(8) as pool:
        groups = pool.map(probe_both, nodes)
        rows = [row for group in groups for row in group]
    compare_blocks(rows)
    return rows


def probe_both(node):
    rows = []
    for api in ('http', 'jsonrpc'):
        if node[api]:
            if rows:
                time.sleep(node['pause_seconds'])
            rows.append(probe(node, api))
    return rows


def fit(row):
    return row['network'] == 'mainnet' and row['api'] == 'http' and row['state'] == 'ok' and row['usdt_simulation']


def uptime(history, now, days=7):
    start = iso(now - days * 86400)
    counts = {}
    for item in history:
        if item['checked_at'] >= start:
            good, total = counts.get((item['id'], item['api']), (0, 0))
            counts[item['id'], item['api']] = (good + (item['state'] == 'ok'), total + 1)
    return counts


def read_history(now):
    today = datetime.fromtimestamp(now, timezone.utc)
    months = sorted({(today - timedelta(days=back)).strftime('%Y-%m') for back in (0, 7)})
    rows = []
    for month in months:
        path = DATA / 'history' / f'{month}.csv'
        if path.exists():
            with path.open(newline='') as file:
                rows += csv.DictReader(file)
    return rows


def yes(value):
    return {True: 'yes', False: 'no', None: '?'}[value]


COLUMNS = {
    'usdt_simulation': 'Simulates a USDT transfer', 'estimateenergy': '`estimateenergy`',
    'browser_allowed': 'From a browser'}


def table(rows, counts, shown):
    titles = ['Address', 'Operator', 'State', 'Seconds behind', *(COLUMNS[name] for name in shown),
              'Limit without a key', 'Good checks, 7 days']
    lines = [titles, ['---'] * len(titles)]
    for row in rows:
        good, total = counts.get((row['id'], row['api']), (0, 0))
        lines.append([f"`{row['url']}`", f"[{row['operator']}]({row['source']})" if row['source'] else row['operator'],
                      row['state'], '' if row['seconds_behind'] is None else str(row['seconds_behind']),
                      *(yes(row[name]) for name in shown), row['limit_without_key'] or 'not stated', f'{good} of {total}'])
    return '\n'.join('| ' + ' | '.join(line) + ' |' for line in lines)


def fee_text(fee):
    burn = fee['usdt_transfer_burn_trx']
    text = (f"Energy costs **{fee['energy_price_sun']} SUN** per unit, unchanged since {fee['energy_price_since']}. "
            f"A USDT transfer without energy burns **{burn['receiver_has_usdt']:.2f} TRX** if the receiver holds USDT "
            f"and **{burn['receiver_has_no_usdt']:.2f} TRX** if it holds none. Bandwidth is extra: "
            f"{fee['bandwidth_price_sun']} SUN per byte when the free daily part is used up.\n\n")
    votes = [vote for vote in fee['open_votes'] if vote['changes_a_fee']]
    if not votes:
        return text + 'No open vote of the Super Representatives would change a fee.'
    return text + '\n'.join(
        f"- Open vote [{vote['proposal']}](https://tronscan.org/#/proposal/{vote['proposal']}): `{vote['name']}` "
        f"from {vote['now']} to {vote['proposed']}, {vote['approvals']} approvals, ends {vote['ends_at']}" for vote in votes)


def render(readme, checked_at, rows, counts, fee):
    main = [row for row in rows if row['network'] == 'mainnet']
    parts = {
        'nodes': f'Checked {checked_at[:16].replace("T", " ")} UTC.\n\n### Mainnet, TRON HTTP API (`/wallet/...`, for TronWeb and tronpy)\n\n'
                 + table([row for row in main if row['api'] == 'http'], counts, list(COLUMNS))
                 + '\n\n### Mainnet, JSON-RPC (`eth_...`)\n\n' + table([row for row in main if row['api'] == 'jsonrpc'], counts, ['usdt_simulation', 'browser_allowed'])
                 + '\n\n### Test networks\n\n' + table([row for row in rows if row['network'] != 'mainnet'], counts, ['browser_allowed']),
        'fees': fee_text(fee) if fee else 'The last check could not read the fees.'}
    for name, text in parts.items():
        start, end = f'<!-- {name}:start -->', f'<!-- {name}:end -->'
        before, rest = readme.split(start)
        readme = before + start + '\n' + text + '\n' + end + rest.split(end)[1]
    return readme


def save(rows):
    now = time.time()
    checked_at = iso(now)
    fee = None
    for row in filter(fit, rows):
        try:
            fee = fees(row['url'])
            break
        except (NoAnswer, KeyError):
            continue
    if not any(row['state'] == 'ok' for row in rows):
        raise SystemExit('No node answered. The fault is probably here, so nothing is written.')
    path = DATA / 'history' / f'{checked_at[:7]}.csv'
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = not path.exists()
    with path.open('a', newline='') as file:
        writer = csv.DictWriter(file, HISTORY, extrasaction='ignore', lineterminator='\n')
        if fresh:
            writer.writeheader()
        writer.writerows({**row, 'checked_at': checked_at} for row in rows)
    counts = uptime(read_history(now), now)
    status = {'checked_at': checked_at, 'late_after_seconds': LATE_SECONDS,
              'use_first': [row['url'] for row in rows if fit(row)], 'nodes': rows}
    (DATA / 'status.json').write_text(json.dumps(status, indent=2) + '\n')
    if fee:
        (DATA / 'fees.json').write_text(json.dumps({'checked_at': checked_at, **fee}, indent=2) + '\n')
    readme = ROOT / 'README.md'
    readme.write_text(render(readme.read_text(), checked_at, rows, counts, fee))


def main(command):
    if command not in ('', 'pick', 'save'):
        raise SystemExit(__doc__)
    if command == 'pick':
        for node in json.loads((ROOT / 'nodes.json').read_text()):
            if node['network'] == 'mainnet' and node['http'] and fit(row := probe(node, 'http')):
                print(row['url'])
                return
        raise SystemExit('No public node is fit now.')
    rows = look()
    for row in rows:
        print(f"{row['state']:<16}{str(row['seconds_behind']):>5} s  usdt {yes(row['usdt_simulation']):<4}{row['url']}  {row['detail'] or ''}")
    if command == 'save':
        save(rows)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '')
