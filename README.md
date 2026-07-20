# netsim — マルチベンダー ネットワーク機器シミュレーター

複数ベンダーのネットワーク機器の CLI の挙動を再現するシミュレーターです。
検証・教育・自動化ツール(Ansible / Netmiko / expect スクリプト等)の開発テストに使えます。

**Python 3.9+ の標準ライブラリのみで動作します(外部依存なし)。**

## 対応ベンダー

| パーソナリティ | ベンダー | 特徴 |
|---|---|---|
| `cisco_ios` | Cisco IOS | `enable` / `configure terminal`、`show ip int brief`、`^` マーカー付きエラー |
| `cisco_nxos` | Cisco NX-OS (Nexus) | ログイン直後から特権EXEC、`feature` モデル、CIDR形式の `ip address`、NX-OS 固有の show 出力 |
| `juniper_junos` | Juniper Junos | candidate config モデル(`set` → `commit` / `rollback`)、`show | compare` |
| `arista_eos` | Arista EOS | IOS 風の構文 + EOS 固有の出力(`show version`、Linux 風 ping) |
| `huawei_vrp` | Huawei VRP | `system-view`、`display` コマンド、`undo` 構文 |
| `fortios` | Fortinet FortiOS (FortiGate) | セクション型 CLI(`config` → `edit` → `set` → `next`/`end`、`abort` で破棄)、`get system status`、`execute ping` |

各ベンダー固有の挙動を再現しています:

- プロンプトとモード遷移(`Router>` → `Router#` → `Router(config-if)#`、`<Huawei>` → `[Huawei]`、`admin@host>` → `admin@host#` など)
- コマンドの省略形(`sh ip int br`、`conf t`、`disp ip int brief`)
- `?` によるコンテキストヘルプ
- ベンダー固有のエラーメッセージ(`% Invalid input detected at '^' marker.` / `unknown command.` / `Error: Unrecognized command found at '^' position.`)
- 設定変更が show 系コマンドに反映される状態モデル(interface / IP / VLAN / static route / hostname)
- Junos の 2 段階コミット(commit するまで反映されず、exit で破棄警告)
- FortiOS のステージング(`set` した値は `next` / `end` で反映、`abort` で破棄)
- NX-OS の `feature` 有効化モデル(`feature ospf` → `show feature` / running-config に反映)

## 使い方

### 1. 単体デバイスの対話コンソール

```console
$ python -m netsim console --vendor cisco_ios
Router> enable
Router# conf t
Router(config)# hostname R1
R1(config)# interface gi0/0
R1(config-if)# ip address 192.0.2.1 255.255.255.0
R1(config-if)# end
R1# sh ip int br
```

```console
$ python -m netsim console --vendor junos
admin@juniper> configure
admin@juniper# set system host-name fw1
admin@juniper# commit
commit complete
admin@fw1#
```

### 2. トポロジをTelnetサーバーとして起動(複数台・複数ベンダー同時)

```console
$ python -m netsim serve --topology examples/topology.json
Starting netsim device servers:
  R1           Cisco IOS       telnet 127.0.0.1 2001
  R2           Juniper Junos   telnet 127.0.0.1 2002
  SW1          Arista EOS      telnet 127.0.0.1 2003
  CE1          Huawei VRP      telnet 127.0.0.1 2004
  FW1          Fortinet FortiOS telnet 127.0.0.1 2005
  N9K1         Cisco NX-OS     telnet 127.0.0.1 2006
```

別ターミナルから `telnet 127.0.0.1 2001` や `nc 127.0.0.1 2002` で接続できます。
リンクで接続されたデバイス間は ping が通ります(インターフェースを `shutdown` すると落ちます)。

単体デバイスを1ポートで立てるだけなら:

```console
$ python -m netsim serve --vendor huawei_vrp --port 2004
```

### 3. トポロジファイルの書式

```json
{
  "devices": [
    {
      "name": "R1",
      "vendor": "cisco_ios",
      "port": 2001,
      "interfaces": {
        "GigabitEthernet0/0": {"ip": "10.0.12.1/24", "description": "to R2"}
      }
    },
    {
      "name": "R2",
      "vendor": "juniper_junos",
      "port": 2002,
      "interfaces": {
        "ge-0/0/0": {"ip": "10.0.12.2/24"}
      }
    }
  ],
  "links": [["R1:GigabitEthernet0/0", "R2:ge-0/0/0"]]
}
```

インターフェースのオプション: `ip`(CIDR 形式)、`description`、`shutdown`(true で閉塞)。

### 4. ベンダー一覧

```console
$ python -m netsim list-vendors
arista_eos       Arista EOS
cisco_ios        Cisco IOS
cisco_nxos       Cisco NX-OS
fortios          Fortinet FortiOS
huawei_vrp       Huawei VRP
juniper_junos    Juniper Junos
```

エイリアス(`cisco`、`ios`、`nxos`、`nexus`、`junos`、`arista`、`eos`、`huawei`、`vrp`、`fortigate`、`fortinet`)も使えます。

## アーキテクチャ

```
netsim/
├── state.py        # ベンダー中立のデバイス状態(interface / VLAN / route)
├── engine.py       # 汎用CLIエンジン(前方一致・曖昧判定・不完全判定・?ヘルプ)
├── topology.py     # トポロジ(JSON読込・リンク・到達性判定)
├── server.py       # asyncio TCP(telnet互換)サーバー
├── cli.py          # コマンドラインエントリポイント
└── vendors/
    ├── base.py           # パーソナリティ基底クラス
    ├── cisco_ios.py
    ├── cisco_nxos.py     # cisco_ios を継承し NX-OS 固有部分を上書き
    ├── juniper_junos.py
    ├── arista_eos.py     # cisco_ios を継承し EOS 固有部分を上書き
    ├── huawei_vrp.py
    ├── fortios.py
    └── ifnames.py        # インターフェース名の省略形展開(gi0/0 → GigabitEthernet0/0)
```

設計のポイント:

- **状態と表示の分離** — デバイスの状態(`DeviceState`)はベンダー中立で、各パーソナリティが自ベンダーの書式でレンダリングします。同じ状態を IOS の `show running-config` でも Junos の `show configuration` でも表示できます。
- **汎用コマンドエンジン** — 実機 CLI に共通の挙動(一意な前方一致による省略、`% Ambiguous command`、`% Incomplete command`、`?` ヘルプ)をエンジンが実装し、エラー文言だけを各ベンダーが差し替えます。
- **新ベンダーの追加** — `Personality` を継承して `register_commands()` / `prompt()` / エラー文言を定義し、`vendors/__init__.py` に登録するだけです。

## テスト

```console
$ python -m unittest discover -s tests
```

## 制限事項

- 実際のパケット転送やルーティングプロトコル(OSPF/BGP)の動作は再現しません。ping/traceroute はリンクグラフ上の到達性判定です。
- SSH ではなく Telnet 互換の平文 TCP です(シミュレーターのため認証はありません)。
- 各ベンダーのコマンド体系のうち、検証・学習でよく使うサブセットを実装しています。
