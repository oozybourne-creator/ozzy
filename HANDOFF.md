# netsim — プロジェクト引き継ぎサマリー

マルチベンダー・ネットワーク機器 CLI シミュレーター。実機の CLI の挙動
（プロンプト遷移・省略形・エラー文言・設定モデル・ライセンス・ルーティング
プロトコルの隣接確立まで）を再現する。**Python 3.9+ の標準ライブラリのみ**で
動作し、外部依存はゼロ。

- リポジトリ: `oozybourne-creator/ozzy`
- ブランチ: `claude/network-device-simulator-84ylsz`
- 規模: 実装 約 4,900 行 + テスト 約 1,400 行、**テスト 156 件すべて green**
- コミット: 5 個（下記「開発の経緯」参照）

---

## 1. アーキテクチャ

状態（ベンダー中立）とレンダリング（ベンダー固有）を分離しているのが肝。
同じ `DeviceState` を IOS の `show running-config` でも Junos の
`show configuration` でも、それぞれの書式で描画できる。

```
netsim/
├── state.py        # DeviceState: ベンダー中立の機器状態
│                   #   interface(IP/L2L3/BFD)、VLAN、static route、
│                   #   ospf{}、bgp{}、extras{}（zone/policy等）
├── engine.py       # 汎用CLIエンジン
│                   #   - 一意な前方一致による省略(sh ip int br)
│                   #   - ambiguous / incomplete 判定、? コンテキストヘルプ
│                   #   - CommandSpec(pattern, handler, modes)
│                   #   - Session: モード/ctx/対話確認プロンプト機構
├── topology.py     # Topology: JSON読込、リンクグラフ、到達性/隣接判定
│                   #   ping到達性、OSPF/BGP/BFD の隣接成立ロジックはここ
├── server.py       # asyncio TCP(telnet互換)サーバー
├── cli.py          # console / serve / list-vendors / list-models
└── vendors/
    ├── base.py           # Personality基底 + HardwareProfile(機種/OS定義)
    ├── cisco_ios.py      # IOS/IOS-XE (1050行)
    ├── cisco_nxos.py     #   └ 継承: NX-OS (422行)
    ├── arista_eos.py     #   └ 継承: EOS  (111行)
    ├── juniper_junos.py  # Junos (873行) 2段階コミットモデル
    ├── huawei_vrp.py     # VRP (601行)
    ├── fortios.py        # FortiOS (1141行) セクション型CLI
    └── ifnames.py        # インターフェース名省略展開(gi0/0→GigabitEthernet0/0)
```

**新ベンダー追加**は `Personality` を継承し `register_commands()` /
`prompt()` / エラー文言を定義して `vendors/__init__.py` に登録するだけ。

---

## 2. 対応ベンダー（6種）

| personality | ベンダー | CLIモデルの特徴 |
|---|---|---|
| `cisco_ios` | Cisco IOS/IOS-XE | enable→conf t→(config-if)、`^`マーカーエラー |
| `cisco_nxos` | Cisco NX-OS (Nexus) | ログイン直後priv、feature モデル、CIDR ip address |
| `arista_eos` | Arista EOS | IOS風構文+EOS固有出力、Linux風ping |
| `juniper_junos` | Juniper Junos | candidate config(set→commit/rollback)、show \| compare |
| `huawei_vrp` | Huawei VRP | system-view、display系、undo構文 |
| `fortios` | Fortinet FortiOS | config→edit→set→next/end、abort破棄 |

エイリアス多数（cisco/ios/nxos/nexus/junos/arista/eos/huawei/vrp/
fortigate/fortinet など）。

---

## 3. 機種（HardwareProfile）と OS バージョン選択

`--model` / `--os-version`（トポロジJSONでは `model` / `os_version`）で選択。
機種ごとに初期インターフェース構成と show 出力が変わる。

| ベンダー | 機種 | 初期IF | OS選択肢 |
|---|---|---|---|
| cisco_ios | csr1000v(既定) | Gi0/0-2,Lo0 | IOS-XE 17.3.5 / 16.12.4 |
| | **c9200** | Gi1/0/1-24 | IOS-XE 17.6.5 / 17.9.4 / 17.3.5 |
| | **c9300** | Gi1/0/1-24 | IOS-XE 17.6.5 / 17.9.4 / 17.12.3 |
| | **c8300** | Gi0/0/0-5,Lo0 | IOS-XE 17.9.4 / 17.6.5 / 17.12.3 |
| | iosv | Gi0/0-2,Lo0 | IOS 15.9(3)M6 / 15.7(3)M3 |
| cisco_nxos | n9300v(既定) | Eth1/1-3,mgmt0 | NX-OS 10.3(3)/10.2(5)/9.3(13) |
| | **n9200 (9236C)** | Eth1/1-36,mgmt0 | 同上 |
| juniper_junos | vsrx(既定) | ge-0/0/0-2,lo0 | Junos 21.4R3.15/22.4R2.8/20.4R3.8 |
| | **srx345** | ge-0/0/0-15,fxp0,lo0 | 同上 |
| fortios | fortigate-vm64(既定) | port1-4 | FortiOS 7.4.4/7.2.8/7.0.14 |
| | fortigate-100f | wan1/2,dmz,mgmt,port1-16 | 同上 |
| arista_eos | veos(既定) | Eth1-3,Mgmt1 | EOS 4.30.4M/4.28/4.32 |
| huawei_vrp | ne40e(既定) | Gi0/0/0-2,LoopBack0 | VRP 8.180/8.210 |

**ユーザー要望で明示指定された機種**: C9200 / C9300 / C8300 / SRX345 /
Nexus9200 はすべて実装済み（太字）。

IOS-XE は版に応じたリリース名（Amsterdam/Bengaluru/Cupertino/Dublin）、
NX-OS は 9.x/10.x でのイメージファイル名差も再現。

---

## 4. 機種固有の挙動（要望「限界まで再現」で実装した深い部分）

### Catalyst 9200/9300（スイッチ）
- **L2/L3 スイッチポートモデル**: 物理ポートは既定 L2。`ip address` は
  `% IP addresses may not be configured on L2 links.` で拒否。`no switchport`
  で routed port 化、`switchport` に戻すと IP が消える（実機同様）
- `switchport mode access|trunk`、`switchport access vlan`（未作成VLANは
  自動作成メッセージ）、`switchport trunk allowed vlan`
- `show interfaces status`（routed/trunk/vlan表示）、`show interfaces trunk`
- **DNA ライセンス**: `show license summary/status/usage`、
  `license boot level <base> [addon <addon>]` は**次回リブートで有効**
  （show version に Current/Next reboot 表示）。`reload`（[confirm]）で反映
- `show switch`（スタック）、`show inventory`（PID/SN）

### C8300（ルーター）: switchport 無し、network-advantage ライセンス

### NX-OS
- ポート既定L2、`checkpoint <name>` / `rollback running-config checkpoint`
- `show module`（9236Cは36x100G）、`show license usage`（feature連動で
  LAN_ENTERPRISE が In use に変化）

### SRX
- **security zone**（1IF1ゾーン制約）、**security policy**（match/then、
  commit時バリデーション: 必須文欠如→Missing mandatory statement、未定義
  ゾーン→check-out failed で反映されない）
- `commit confirmed`（未確認でconfig抜けると自動ロールバック）
- `show chassis hardware`（SRX345/vSRXで別出力）、`show system license`

### FortiGate
- **ファイアウォールポリシー/アドレスオブジェクト**（必須属性未設定で
  next→`Attribute 'x' MUST be set. / Return code -56`、存在しないIF/objは
  `entry not found in datasource`、使用中objは削除不可）
- **VDOM**（`set vdom-mode multi-vdom`→config vdom/global 二層構造、
  edit で VDOM 作成/進入、IF の set vdom、root削除不可）
- `get system performance status`

### 全ベンダー共通
- 機種固有の確認プロンプト付き再起動（IOS `[confirm]` / NX-OS `(y/n)? [n]`
  / Junos `[yes,no] (no)` / FortiOS `(y/n)` / VRP `[Y/N]:`）。再起動で
  uptime リセット + 保留ライセンス反映

---

## 5. ルーティングプロトコル（OSPF/BGP）と BFD

**リンクで接続されたデバイス間で、ベンダーをまたいで隣接が確立する。**
判定ロジックは `topology.py` に集約。

- **OSPF**: 両端がリンクの同一サブネット・同一エリアで有効なら Full。
  エリア不一致・IF down で落ちる。Full になると相手の connected 経路が
  O ルートとして各ベンダーの経路表示に載る（1ホップ学習。エリア全体の
  フラッディングは未実装＝簡略化）
- **BGP**: 相手が到達可能・AS番号が双方の設定と整合・相手にも自分向き
  neighbor があるときだけ Established（それ以外 Active）
- **BFD**: 両端有効時のみ Up。NX-OSは`feature bfd`、VRPはグローバル`bfd`前提

各ベンダーのネイティブ構文で設定可能（IOS `router ospf`/`router bgp`/
`bfd interval`、NX-OS feature連動、Junos `set protocols ospf/bgp`+
`bfd-liveness-detection`、VRP `ospf`/`bgp`/`bfd`ビュー、FortiOS
`config router ospf/bgp`）。show系も各ベンダー書式。

---

## 6. 使い方

```bash
# 単体デバイスの対話コンソール
python -m netsim console --vendor cisco --model c9300 --os-version 17.12.3

# 複数台・複数ベンダーをTelnetサーバーとして同時起動
python -m netsim serve --topology examples/hardware.json
#   → 各機器が別ポートで listen、telnet/nc で接続。リンク間はping/隣接が通る

# 一覧
python -m netsim list-vendors
python -m netsim list-models [vendor]

# テスト
python -m unittest discover -s tests   # 156 tests, all green
```

トポロジ JSON: `examples/topology.json`（6台）、`examples/hardware.json`
（C8300+C9300+C9200+SRX345+Nexus9236C の実機モデル5台）。

---

## 7. 開発の経緯（コミット単位）

1. `51e2447` 初版: 4ベンダー(IOS/Junos/EOS/VRP)、汎用エンジン、トポロジ、telnetサーバー
2. `f963fd9` FortiOS と NX-OS 追加
3. `ff09b30` HardwareProfile(機種プロファイル)と OS バージョン選択
4. `12e199c` 機種固有挙動: switchportモデル、DNAライセンス、SRXゾーン、FortiGateポリシー、reload確認
5. `050c1de` OSPF/BGP/BFD隣接、スタック、SRXセキュリティポリシー、FortiGate VDOM

---

## 8. 意図的な簡略化（実機との差分・レビュー観点）

- ping/traceroute/隣接は**リンクグラフ上の到達性判定**であり、実際の
  パケット転送はしない
- OSPF はエリア内フラッディング未実装（直接隣接からの1ホップ学習のみ）
- BGP は経路広告（network文→相手経路表のBルート）未実装、状態確立まで
- Junos `commit confirmed` の自動ロールバックは実機の10分タイマーではなく
  「未確認でconfigモードを抜けた時」に発火する簡略化
- FortiGate VDOM はIF/ポリシーの所属記録のみで、テーブル自体の分離はしない
- SSHではなくtelnet互換の平文TCP（シミュレーターのため認証なし）
- 各ベンダーのコマンドは検証・学習でよく使うサブセットを実装

---

## 9. 次の拡張候補

- OSPF のエリア内マルチホップ経路伝搬
- BGP 経路広告（network文 → 相手経路表への反映）
- ゾーン/ポリシーの ping への反映（ゾーン間遮断のシミュレート）
- 追加ベンダー（NX-OS以外のCisco、FortiOS VDOMのテーブル分離 等）
