# TRON public nodes: which ones work now

[中文](#中文) | [Русский](#русский) | [status.json](data/status.json) | [fees.json](data/fees.json) | [history](data/history)

Free TRON mainnet and testnet addresses that need no API key, asked by a script every hour: do they answer, how old is their newest block, and can they simulate a USDT (TRC-20) transfer. The second part shows what the network charges now and if a vote is open that would change it.

<!-- nodes:start -->
Checked 2027-01-02 15:21 UTC.

### Mainnet, TRON HTTP API (`/wallet/...`, for TronWeb and tronpy)

| Address | Operator | State | Seconds behind | Simulates a USDT transfer | `estimateenergy` | From a browser | Limit without a key | Good checks, 7 days |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `https://api.trongrid.io` | [TronGrid](https://developers.tron.network/docs/networks) | ok | 3 | yes | no | yes | 300 Credits a second | 11 of 11 |
| `https://tron-rpc.publicnode.com` | [PublicNode](https://tron.publicnode.com/) | ok | 3 | yes | no | yes | not stated | 11 of 11 |
| `https://tron.api.pocket.network` | [Pocket Network](https://api.pocket.network) | ok | 3 | no | no | yes | not stated | 11 of 11 |
| `https://tron-mainnet.gateway.tatum.io` | [Tatum](https://chainlist.org/chain/728126428) | ok | 3 | yes | yes | yes | 5 requests a minute | 11 of 11 |
| `https://api.zan.top/tron-mainnet` | ZAN | ok | 1 | yes | yes | yes | not stated | 11 of 11 |
| `https://api.tronstack.io` | TronStack | no answer |  | ? | ? | ? | not stated | 3 of 11 |

### Mainnet, JSON-RPC (`eth_...`)

| Address | Operator | State | Seconds behind | Simulates a USDT transfer | From a browser | Limit without a key | Good checks, 7 days |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `https://api.trongrid.io/jsonrpc` | [TronGrid](https://developers.tron.network/docs/networks) | ok | 1 | yes | yes | 300 Credits a second | 11 of 11 |
| `https://tron-evm-rpc.publicnode.com` | [PublicNode](https://tron.publicnode.com/) | ok | 3 | yes | yes | not stated | 11 of 11 |
| `https://tron.api.pocket.network` | [Pocket Network](https://api.pocket.network) | ok | 3 | no | yes | not stated | 11 of 11 |
| `https://tron-mainnet.gateway.tatum.io/jsonrpc` | [Tatum](https://chainlist.org/chain/728126428) | ok | 2 | yes | yes | 5 requests a minute | 11 of 11 |
| `https://api.zan.top/tron-mainnet/jsonrpc` | ZAN | ok | 2 | no | yes | not stated | 11 of 11 |
| `https://tron.drpc.org` | [dRPC](https://drpc.org/chainlist/tron-mainnet-rpc) | number only |  | ? | ? | not stated | 1 of 11 |
| `https://tron.rpc.sentio.xyz` | [Sentio](https://chainlist.org/chain/728126428) | ok | 3 | no | yes | not stated | 11 of 11 |
| `https://rpc.ankr.com/tron_jsonrpc` | [Ankr](https://chainlist.org/chain/728126428) | refused |  | ? | ? | not stated | 0 of 11 |
| `https://lb.routeme.sh/rpc/evm/728126428` | [RouteMe](https://chainlist.org/chain/728126428) | limited |  | ? | ? | not stated | 5 of 11 |

### Test networks

| Address | Operator | State | Seconds behind | From a browser | Limit without a key | Good checks, 7 days |
| --- | --- | --- | --- | --- | --- | --- |
| `https://nile.trongrid.io` | [TronGrid](https://developers.tron.network/docs/networks) | ok | 3 | yes | not stated | 11 of 11 |
| `https://nile.trongrid.io/jsonrpc` | [TronGrid](https://developers.tron.network/docs/networks) | ok | 3 | yes | not stated | 11 of 11 |
| `https://api.nileex.io` | [Nile](https://developers.tron.network/docs/networks) | ok | 1 | yes | not stated | 11 of 11 |
| `https://api.shasta.trongrid.io` | [TronGrid](https://developers.tron.network/docs/networks) | ok | 2 | yes | not stated | 11 of 11 |
| `https://api.shasta.trongrid.io/jsonrpc` | [TronGrid](https://developers.tron.network/docs/networks) | ok | 3 | yes | not stated | 11 of 11 |
<!-- nodes:end -->

## What the network charges

<!-- fees:start -->
Energy costs **100 SUN** per unit, unchanged since 2025-08-29. A USDT transfer without energy burns **6.43 TRX** if the receiver holds USDT and **13.03 TRX** if it holds none. Bandwidth is extra: 1000 SUN per byte when the free daily part is used up.

No open vote of the Super Representatives would change a fee.
<!-- fees:end -->

The two amounts count 64,285 and 130,285 energy. They are a calculation, not a quote for your transfer. Renting energy usually costs less than burning TRX: [price now](https://tronergy.io/price).

## Read the table

| State | Meaning |
| --- | --- |
| `ok` | The newest block is at most 30 seconds old. TRON makes a block about every 3 seconds |
| `late` | The node answers, but its newest block is older. Balances can be old and a new transaction can expire |
| `limited` | HTTP 429, twice. The address may work for you |
| `refused`, `needs key` | HTTP 403, 401 or 402 |
| `no answer` | No usable answer to the question for the newest block, twice |
| `number only` | `eth_blockNumber` works, but the node does not return the newest block |
| `different block` | The node shows another block than most nodes at the same height. Do not use it until you know why |

- **Simulates a USDT transfer**: `triggerconstantcontract`, or `eth_estimateGas` for JSON-RPC, returned the energy. `no` often appears in code as "this node does not support constant". `?` means that the check got no answer.
- **`estimateenergy`**: many nodes switch this call off and answer "this node does not support estimate energy". Use `triggerconstantcontract` there.
- **From a browser**: the node lets a web page of any site read the answer (CORS).

## Use it in code

Ask the node for its newest block before you trust it. One function, no packages, in [live-node.mjs](live-node.mjs):

```js
import { TronWeb } from 'tronweb'
import { liveNode } from './live-node.mjs'

const tronWeb = new TronWeb({ fullHost: await liveNode() })
```

In a shell, with Python 3.10 or newer and no packages:

```sh
python3 nodes.py        # all nodes, checked from your own computer
python3 nodes.py pick   # one address that is fresh and simulates USDT transfers
```

For a program or an AI agent, the same data as JSON:

```
https://raw.githubusercontent.com/Tronergy/tron-public-nodes/main/data/status.json
https://raw.githubusercontent.com/Tronergy/tron-public-nodes/main/data/fees.json
```

Read `checked_at` first. `use_first` lists the mainnet addresses that were fresh and could simulate a USDT transfer.

**Never send a payment again only because a node did not answer.** The first transaction may still be in a block. Look up its ID on a second node, and wait until it has expired.

## What this does not tell you

- One check an hour, from a GitHub server. GitHub can start a check late or leave it out, and a node can fail between two checks. "Good checks" is not an uptime promise of the operator.
- An address can stand for many machines. The next request may reach another one.
- No transaction is sent, so the table does not show if a node passes on your transaction.
- Request limits are not tested. The column repeats what the operator says.
- A public node sees your IP address and the wallets you ask about. For production, use your own node or a plan with a key.
- The list is not complete, and a place in it is not a recommendation.

## Add or correct a node

Open an issue with the address and a page of the operator that offers it without a key. Do you run one of these nodes and do not want the hourly check? Open an issue and we remove it.

## 中文

波场（TRON）免费公共节点列表，无需 API Key。脚本每小时检查一次：节点是否响应、最新区块落后多少秒、能否模拟 USDT（TRC20）转账、是否支持 `estimateenergy`。上方还列出当前能量单价、USDT 转账燃烧的 TRX，以及是否有正在投票、会改变手续费的提案。

- `ok`：最新区块不超过 30 秒；`late`：区块落后；`limited`：HTTP 429 限流；`no answer`：两次都没有可用的响应。
- 报错 “this node does not support estimate energy” 表示该节点关闭了此接口，请改用 `triggerconstantcontract`。
- 节点没有响应时，不要直接重新付款。请先在另一个节点上查询交易 ID，并等待原交易过期。
- 每小时只检查一次，不代表运营方的可用性承诺，也不测试交易广播。生产环境请使用自己的节点或带 Key 的服务。

程序读取：[status.json](data/status.json)、[fees.json](data/fees.json)，请先看 `checked_at`。

## Русский

Бесплатные публичные ноды TRON без API-ключа. Скрипт раз в час проверяет, отвечает ли нода, на сколько секунд отстаёт последний блок, может ли она рассчитать перевод USDT (TRC-20) и работает ли `estimateenergy`. Выше указаны текущая цена энергии, сколько TRX сжигает перевод USDT и идёт ли голосование, которое изменит комиссию.

- `ok`: последнему блоку не больше 30 секунд. `late`: нода отстаёт. `limited`: ответ HTTP 429, превышен лимит. `no answer`: дважды не было пригодного ответа.
- Ошибка «this node does not support estimate energy» значит, что на ноде этот запрос выключен. Используйте `triggerconstantcontract`.
- Нода не ответила? Не отправляйте платёж ещё раз сразу. Найдите ID транзакции на другой ноде и дождитесь, пока истечёт её срок.
- Проверка идёт раз в час и не проверяет отправку транзакций. Это не гарантия оператора. Для рабочей системы нужна своя нода или тариф с ключом.

Данные для программ: [status.json](data/status.json), [fees.json](data/fees.json). Сначала смотрите `checked_at`.

## License

Code: [MIT](LICENSE). Data in `data/`: [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Made by [Tronergy](https://tronergy.io). We rent out TRON energy, run none of these nodes and get no money from their operators.
