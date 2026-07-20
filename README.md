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

### 機器固有の挙動

**Catalyst 9200/9300(スイッチプロファイル)**
- **L2/L3 スイッチポートモデル**: 物理ポートはデフォルト L2 で、`ip address` は `% IP addresses may not be configured on L2 links.` で拒否。`no switchport` で routed port 化、`switchport` に戻すと IP 設定は消える(実機同様)
- `switchport mode access|trunk`、`switchport access vlan`(未作成 VLAN は `% Access VLAN does not exist. Creating vlan N` で自動作成)、`switchport trunk allowed vlan`
- `show interfaces status`(routed / trunk / access VLAN 表示)、`show interfaces trunk`、`show switch`(スタック)、`show inventory`(PID/SN)
- **DNA ライセンス**: `show license summary / status / usage`、`license boot level <base> [addon <addon>]` は「次回リブートで有効」— `reload`(確認プロンプト付き)で初めて反映され、`show version` に Current / Next reboot の両方が表示される

**Catalyst 8300**: ルーターなので switchport なし。network-advantage ライセンス、c8000be ソフトウェア表記

**NX-OS(Nexus 9300v / 9236C)**
- ポートはデフォルト L2(`ERROR: IP addresses may not be configured on L2 links`)
- `checkpoint <name>` / `rollback running-config checkpoint <name>`(hostname・interface・VLAN・feature を巻き戻し)
- `show module`(9236C は 36x100G モジュール表示)、`show license usage`(BGP/OSPF 等の feature 有効化で LAN_ENTERPRISE_SERVICES_PKG が In use に変化)

**SRX(vSRX / SRX345)**
- **security zone**: `set security zones security-zone trust interfaces ge-0/0/1`(1 インターフェース 1 ゾーン制約あり)、`show security zones`、show configuration の security ブロック
- `commit confirmed`: 確認しないまま設定モードを抜けると自動ロールバック(実機は10分タイマー。シミュレーターでは exit 時に発火)
- `show chassis hardware`(SRX345 は RE-SRX345 + 16x GE Base PIC、vSRX は Virtual FPC)、`show system license`(モデルで内容が変化)

**FortiGate**
- **ファイアウォールポリシー**: `config firewall address` / `config firewall policy` の完全なセクション編集。必須属性(srcintf/dstintf/srcaddr/dstaddr/schedule/service)未設定で `next` すると `Attribute 'srcintf' MUST be set.` で拒否され edit に留まる
- 存在しないインターフェース/アドレスオブジェクト参照は `entry not found in datasource`。ポリシーで使用中のアドレスオブジェクトは削除不可
- `get system performance status`、`execute reboot`(y/n 確認)

**全ベンダー共通**: 機種固有の確認プロンプト付き再起動(IOS `[confirm]`、NX-OS `(y/n)? [n]`、Junos `[yes,no] (no)`、FortiOS `(y/n)`、VRP `[Y/N]:`)。再起動で uptime がリセットされ、保留中のライセンス変更が反映される

### ルーティングプロトコル(OSPF / BGP)と BFD

リンクで接続されたデバイス間で、**ベンダーをまたいでネイバーが確立**します。各ベンダーの流儀でコマンドを入力してください:

| | OSPF 設定 | BGP 設定 | BFD 設定 |
|---|---|---|---|
| IOS/IOS-XE, EOS | `router ospf 1` + `network A W area 0`、または `ip ospf 1 area 0`(IF) | `router bgp 65001` + `neighbor IP remote-as AS` | `bfd interval 300 min_rx 300 multiplier 3`(IF) |
| NX-OS | `feature ospf` → `router ospf 1` + `ip router ospf 1 area 0`(IF) | `feature bgp` → 同上 | `feature bfd` → 同上 |
| Junos | `set protocols ospf area 0 interface ge-0/0/0` | `set routing-options autonomous-system` + `set protocols bgp group G neighbor IP peer-as AS` | `... interface X bfd-liveness-detection minimum-interval 300` |
| VRP | `ospf 1` → `area 0` → `network A W` | `bgp 65001` → `peer IP as-number AS` | `bfd`(system)→ `ospf bfd enable`(IF) |
| FortiOS | `config router ospf` → `config area` / `config network` | `config router bgp` → `set as` + `config neighbor` | `set bfd enable`(IF) |

**確立条件を忠実に判定**します:

- **OSPF**: 両端がリンクの同一サブネット・同一エリアで有効なら Full。エリア不一致・インターフェース down で隣接が落ちる。隣接が Full になると相手の connected 経路が O ルートとして各ベンダーのルーティングテーブル表示に載る(直接隣接からの1ホップ学習。エリア全体のフラッディングは簡略化)
- **BGP**: 相手デバイスが到達可能で、AS 番号が双方の `remote-as` 設定と一致し、相手にも自分向きの neighbor 設定があるときだけ Established(それ以外は Active のまま)
- **BFD**: リンク両端で有効なときだけセッション Up。NX-OS は `feature bfd`、VRP はグローバル `bfd` が前提(実機同様のエラーを返す)

確認コマンド: `show ip ospf neighbor` / `show ospf neighbor` / `display ospf peer` / `get router info ospf neighbor`、`show ip bgp summary` / `show bgp summary` / `display bgp peer` / `get router info bgp summary`、`show bfd neighbors` / `show bfd session` / `display bfd session all` / `get router info bfd neighbor`

### スタック(C9200/C9300)

- `switch 2 provision c9300-24t`(config)でメンバー追加 → Gi2/0/1〜24 が生える。`no switch 2 provision` で削除(Active は削除不可)
- `switch 2 priority 15`(exec、y/n 確認付き)で優先度変更 → `show switch` の Active/Standby/Member ロールが優先度順に再計算される
- `show inventory` はメンバーごとに NAME: "Switch N" ブロックを表示

### SRX セキュリティポリシー

- `set security policies from-zone trust to-zone untrust policy P match source-address / destination-address / application` + `then permit|deny|reject`
- **commit 時バリデーション**: match/then が欠けると `error: Missing mandatory statement`、未定義ゾーン参照は `error: Security zone ... does not exist` で `configuration check-out failed`(設定は反映されない)
- `show security policies`(ポリシー無しなら `Default policy: deny-all`)

### FortiGate VDOM

- `config system global` → `set vdom-mode multi-vdom` で有効化(ログアウト相当でトップレベルが `config vdom` / `config global` だけになる)
- `config vdom` → `edit dmz` で VDOM 作成・進入(プロンプトが `FGT1 (dmz) #` になり、その中で firewall policy 等を設定)、`end` で抜ける
- インターフェースの `set vdom <name>`(未定義 VDOM は datasource エラー)、root VDOM は削除不可、`get system status` に VDOM モード・現在の VDOM を表示
- ※ 簡略化: インターフェース/ポリシーテーブル自体は VDOM 間で共有(所属記録のみ)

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

### 5. 機種(ハードウェアモデル)と OS バージョンの選択

各ベンダーは複数のハードウェアプロファイルを持ち、`--model` / `--os-version`(トポロジ JSON では `"model"` / `"os_version"`)で選択できます。機種によって初期インターフェース構成と `show version` 等の出力が変わります。

| ベンダー | モデル | 初期インターフェース | 選択可能OS |
|---|---|---|---|
| `cisco_ios` | `csr1000v`(デフォルト) | Gi0/0〜0/2, Lo0 | IOS-XE 17.3.5 / 16.12.4 |
| | `c9200`(Catalyst 9200) | Gi1/0/1〜1/0/24 | IOS-XE 17.6.5 / 17.9.4 / 17.3.5 |
| | `c9300`(Catalyst 9300) | Gi1/0/1〜1/0/24 | IOS-XE 17.6.5 / 17.9.4 / 17.12.3 |
| | `c8300`(Catalyst 8300) | Gi0/0/0〜0/0/5, Lo0 | IOS-XE 17.9.4 / 17.6.5 / 17.12.3 |
| | `iosv`(classic IOS) | Gi0/0〜0/2, Lo0 | IOS 15.9(3)M6 / 15.7(3)M3 |
| `cisco_nxos` | `n9300v`(デフォルト) | Eth1/1〜1/3, mgmt0 | NX-OS 10.3(3) / 10.2(5) / 9.3(13) |
| | `n9200`(Nexus 9236C) | Eth1/1〜1/36, mgmt0 | NX-OS 10.3(3) / 10.2(5) / 9.3(13) |
| `juniper_junos` | `vsrx`(デフォルト) | ge-0/0/0〜0/0/2, lo0 | Junos 21.4R3.15 / 22.4R2.8 / 20.4R3.8 |
| | `srx345` | ge-0/0/0〜0/0/15, fxp0, lo0 | Junos 21.4R3.15 / 22.4R2.8 / 20.4R3.8 |
| `fortios` | `fortigate-vm64`(デフォルト) | port1〜4 | FortiOS 7.4.4 / 7.2.8 / 7.0.14 |
| | `fortigate-100f` | wan1/2, dmz, mgmt, port1〜16 | FortiOS 7.4.4 / 7.2.8 / 7.0.14 |

```console
$ python -m netsim console --vendor cisco --model c9300 --os-version 17.12.3
$ python -m netsim serve --vendor junos --model srx345 --port 2010
```

モデル名は大文字小文字・記号を無視して照合し、エイリアス(`9300`、`cat9300`、`srx`、`nexus9200`、`100f` など)も使えます。OS バージョンは部分一致でも指定可能です(`--os-version 17.9` → 17.9.4)。一覧は:

```console
$ python -m netsim list-models [vendor]
```

IOS-XE ではバージョンに応じたリリース名([Amsterdam] / [Bengaluru] / [Cupertino] / [Dublin])、NX-OS では 9.x / 10.x でのイメージファイル名の違い(`nxos.9.3.13.bin` / `nxos64-cs.10.3.3.bin`)も再現します。実機モデル指定のトポロジ例は `examples/hardware.json`(C8300 + C9300 + C9200 + SRX345 + Nexus 9236C の5台構成)を参照してください。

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
