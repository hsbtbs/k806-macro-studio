<p align="center">
<img src="docs/logo.png" alt="K806 Macro Studio ロゴ" width="110" />
</p>

<h1 align="center">K806 Macro Studio</h1>

<p align="center">
<strong>K806 / X806 8キーUSBマクロパッド向け、<code>X806.exe</code>に代わるモダンなオープンソース・ソフトウェア</strong><br/>
マクロ、ショートカット、テキストスニペット、F13〜F24キー、メディアコントロールなどを記録し、デバイス内のEEPROMに直接書き込むことができます。<br/>
<em>一度書き込んでしまえば、バックグラウンドでソフトウェアを常駐させる必要はありません。Windows、macOS、およびLinuxで動作します。</em>
</p>プログラミング後のLinux環境にて。</em>
</p>

<p align="center">
<a href="https://github.com/RidhwanHossainAfridi/k806-macro-studio/releases/latest">
<img src="https://img.shields.io/github/v/release/RidhwanHossainAfridi/k806-macro-studio?style=for-the-badge&color=0284C7&label=Download%20EXE" alt="最新リリースをダウンロード" />
</a>
<img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-10B981?style=for-the-badge" alt="Windows 10/11" />
<img src="https://img.shields.io/badge/Hardware-K806%20%2F%20X806%20(VID%2030FA%20%2F%2018F8)-818CF8?style=for-the-badge" alt="K806 ハードウェア" />
<img src="https://img.shields.io/badge/License-MIT-F59E0B?style=for-the-badge" alt="MIT ライセンス" />
</p>

---

<p align="center">
<img src="docs/screenshot-main.png" alt="K806 Macro Studio メインインターフェース — ライブマクロレコーダー" width="960" />
</p>

## なぜ K806 Macro Studio なのか？

安価な8キー・マクロパッド「**K806 / X806**」（Wuxi Instant社製チップ `VID_30FA` / `PID_1340` および `VID_18F8` を搭載）は優れたハードウェアですが、純正ソフトウェア『X806.exe』は動作が重く、使い方が分かりにくいうえ、安全に入手できる場所を見つけるのも困難です。

「**K806 Macro Studio**」は、この『X806.exe』に代わる、高速で洗練されたオープンソースのWindows用アプリケーションです。主な特徴は以下の通りです。
- **ポータブルな単一実行ファイル（.exe）** — Pythonのインストールやドライバーの導入、インストーラーの実行、管理者権限は一切不要です。
- **オンボードEEPROMへの直接書き込み** — マクロパッド内蔵の2KBまたは4KBのEEPROMに直接データを書き込みます（3つのオンボード・プロファイル、合計24個のキー割り当てが可能）。アプリを終了して別のWindows、Mac、またはLinuxマシンに接続しても、設定したマクロはそのまま機能し続けます。
- **競合のないグローバル・キーキャプチャ** — `Alt+F4`、`Win+Shift+S`、`Ctrl+Shift+Esc`、`Win+L` といったキーの割り当て時も、Windows側の動作を誘発することなく安全にキャプチャできます。
- **あらゆるK806リビジョンに対応** — 「8回タップによる自動検出キャリブレーション・ウィザード」を搭載。また、PCBのスイッチ配置やデスク上での向きが標準と異なる場合でも、「ワンクリックで180度回転」させる機能で対応可能です。
- **自動バックアップと安全保護機能** — 書き込み前にEEPROMヘッダーを検証し、初回接続時に自動バックアップを作成します。書き込み後のデータ照合（ベリファイ）も行われるほか、純正の『X806.exe』がバックグラウンドで起動している場合には警告を表示します。

---

## 対応ハードウェア

<p align="center">
<img src="docs/k806-hardware-layout.png" alt="K806 / X806 8キーUSBマクロパッドのハードウェアレイアウトおよびスロットマップ" width="960" />
</p>

| 項目 | 対応値 |
|---|---|
| **モデル** | K806、X806、およびWuxi Instant製8キーマクロパッド（ホワイトラベル品を含む） |
| **USBベンダーID / プロダクトID** | `VID 0x30FA / PID 0x1340`（メイン）、および互換性のある `VID 0x30FA` / `VID 0x18F8`（`UsagePage 0xFF01`、8バイトのフィーチャーレポートを使用するもの） |
| **オンボードEEPROM** | **2KB** (`0x07F8`) および **4KB** (`0x0FF8`) のチップを自動検出 |
| **プロファイル** | 3つのハードウェアプロファイルすべて（合計24個のキー割り当て） |
| **対応OS** | **設定用ソフトウェア:** Windows 10 / 11 (x64) &nbsp;•&nbsp; **設定書き込み後の動作:** Windows、macOS、Linux、Android（標準USB HIDキーボード/メディア/マウスとして動作） |

---

## クイックスタート（スタンドアロン版 `.exe`）

1. [**最新リリース**](https://github.com/RidhwanHossainAfridi/k806-macro-studio/releases/latest) から **`K806_Macro_Studio_v2.0_Windows_x64.zip`** をダウンロードし、任意の場所（USBメモリなどでも可）に解凍します。
2. 標準の `X806.exe` ソフトウェアがインストールされている場合は、終了させて​​ください（Windowsのシステムトレイに常駐しているものも含みます）。
3. K806マクロパッドをUSBで接続します。Windows標準のHIDドライバーが自動的に適用されます。 4. **`K806_Macro_Studio.exe`** をダブルクリックします。デバイスが自動的に検出・読み込まれます（アプリの起動後に接続した場合でも認識されます）。
5. `1`～`8`のいずれかのキーを選択し、アクションを記録または指定してから、**「⚡ Flash to Pad」**をクリックします。
6. *(任意)* **`Create_Desktop_Shortcut.bat`** を実行すると、アプリのアイコンが付いたデスクトップショートカットを作成できます。

> **Windows SmartScreenに関する注意:** 本ソフトは無料のオープンソース・ソフトウェアであり、デジタル署名が付与されていない `.exe` ファイルであるため、初回実行時にWindowsから「WindowsによってPCが保護されました」という警告が表示される場合があります。その際は「詳細情報」→「実行」を選択してください。また、`SHA256SUMS.txt` に記載されたSHA-256チェックサムを確認するか、リポジトリ内のPythonソースコードを直接確認した上で、`build_exe.bat` を使用してご自身で `.exe` ファイルをビルドすることも可能です。

---

## スクリーンショットと機能

### ショートカットの即時登録と20種類のワンクリック・プリセット
`Ctrl+Shift+V`（書式なし貼り付け）、`Win+Shift+S`（スクリーンショット）、`Alt+F4`、仮想デスクトップの切り替えといった複雑なキーの組み合わせを、ワンタッチで実行できるように設定できます。
<p align="center">
<img src="docs/screenshot-shortcuts.png" alt="ショートカットの即時登録とプリセット" width="900" />
</p>

### テキスト入力マクロとF13～F24キーへの対応
メールアドレス、URL、ターミナルコマンド（`git status`など）、定型文などをワンキーで入力できるように設定可能です。また、**`F13`～`F24`** キーを割り当てることで、OBS、Discord、AutoHotkeyなどで他のキーと競合することなくトリガーとして利用できます。
<p align="center">
<img src="docs/screenshot-text.png" alt="テキスト入力マクロ生成" width="465" />
&nbsp;
<img src="docs/screenshot-single.png" alt="単一キーおよびF13～F24キーのサポート" width="465" />
</p>

### 8つのキーのキャリブレーションと…マルチデバイス診断
パッドの向きが回転している（LEDが左側にある）場合や、K806 PCBの製造ロットが異なる場合、あるいはパッドと同時に「Instant」ゲーミングマウスを接続している場合でも大丈夫です。8つの物理キーすべてをわずか5秒でキャリブレーションしたり、デバイスをスムーズに切り替えたりすることができます。
<p align="center">
<img src="docs/screenshot-calibrate.png" alt="物理キー配置キャリブレーション・ウィザード" width="440" />
&nbsp;
<img src="docs/screenshot-devices.png" alt="マルチデバイス選択・ハードウェア診断" width="470" />
</p>

---
## オンボードプロファイル3種の設定アイデア

- **プロファイル1（生産性向上）:** メールアドレスやURLの定型文入力、プレーンテキストとして貼り付け（`Ctrl+Shift+V`）、Snipping Tool（`Win+Shift+S`）、クリップボード履歴（`Win+V`）、閉じたタブを再度開く（`Ctrl+Shift+T`）、PCのロック（`Win+L`）、プロファイルの切り替え。
- **プロファイル2（コーディング／開発）:** `git status` + Enter、コマンドパレット（`Ctrl+Shift+P`）、ターミナルの表示／非表示（`` Ctrl+` ``）、ドキュメントのフォーマット（`Shift+Alt+F`）、行のコメントアウト（`Ctrl+/`）、タスクマネージャー（`Ctrl+Shift+Esc`）。
- **プロファイル3（メディア／通話／配信）:** 前のトラック、再生／一時停止、次のトラック、ミュート、音量調整（下げ／上げ）、`F13`（Discord／Zoomのマイクミュート）、`F14`（OBSの録画／インスタントリプレイ）。 ---

## ソースコードからの実行・ビルド

Windows環境で **Python 3.10以降** が必要です。サードパーティ製のランタイムパッケージは一切不要で、Python標準ライブラリと `ctypes`（Win32 HID/SetupAPI/Hooks用）のみを使用します。

```bash
git clone https://github.com/RidhwanHossainAfridi/k806-macro-studio.git
cd k806-macro-studio

# ソースコードから直接実行する場合:
pythonw K806_Macro_Studio.pyw

# スタンドアロンの実行ファイル（K806_Macro_Studio.exe）をビルドする場合:
build_exe.bat
```

---

## 技術プロトコルリファレンス (K806 / Wuxi Instant HID)

ハードウェアハッカーやオープンソース開発者向けに、[k806_hid.py](k806_hid.py) にてK806のネイティブEEPROMプロトコルの詳細と実装を公開しています。
- **設定インターフェース:** `UsagePage = 0xFF01`, `Usage = 0x0001`, 8バイトのフィーチャーレポート (`Report ID = 0x07`)。
- **EEPROMの読み取り・書き込み・再読み込み:** フィーチャーコマンド `0x18 0x05`（1バイト読み取り + アイドル `0x00`）、`0x18 0x03` / `0x18 0x09`（1〜8バイトの書き込み準備および確定）、`0x18 0x10`（ファームウェアの再読み込み）。
- **アクションコード:** `0x0D`（通常のユーザーマクロ：指定回数実行／長押し）、`0x0E`（単一キーまたはトグルマクロ）、`0x0F`（コンシューマーコントロール／メディアキー）、`0x01`〜`0x05`（マウスボタン）、`0x17`（プロファイル切り替え／`| 0x20` を付加することでLED反応機能が有効化）。 - **通知インターフェース:** `UsagePage = 0xFF00`、`Usage = 0x0001`、3バイトの入力レポート（`Report ID = 0x06`、ハードウェアスロット `0xF1`～`0xF9`）。

---

## トラブルシューティング

| 問題 | 解決策 |
|---|---|
| 物理的な位置と異なるキーが反応する | **🎯 Calibrate Keys（キーのキャリブレーション）→ Start 8-Key Auto-Detect Wizard（8キー自動検出ウィザードを開始）**をクリックし、キー `1` から `8` の順にタップしてください。 |
| パッドが検出されない | システムトレイから純正の `X806.exe` を終了させるか、USBケーブルを一度抜いてから差し直してください。または、**🔌 Devices（デバイス）→ Rescan USB（USBの再スキャン）**をクリックしてください。 |
| 複数のInstant社製デバイスが接続されている | **🔌 Devices（デバイス）**をクリックし、Instant社製ゲーミングマウスではなく、対象のK806パッドを選択してください。 |
| 工場出荷時の状態に戻したい | **🛡 Restore Backup（バックアップの復元）**をクリックしてパッドのEEPROMを工場出荷時の状態に戻すか、**↺ Reset Profile (1-8)（プロファイル1～8のリセット）**を選択してから **⚡ Flash（書き込み）**を実行してください。 |

---

## ライセンス

[MITライセンス](LICENSE)の下で公開されています。


---

## 修正内容

- **外部定義ファイルによるUIの日本語化対応**（`k806_i18n.py`, `k806_studio_lang.json`, `K806_Macro_Studio.pyw`, `k806_hid.py`）
  - 実行ファイル（`.exe` / `.pyw`）と同じフォルダに `k806_studio_lang.json` が存在する場合、アプリ名・機種名を除いたUI表示および進捗・ダイアログメッセージを日本語化するように対応。
  - 定義ファイルが存在しない場合は、内蔵の英語デフォルト内容を `k806_studio_lang.json` として自動出力し、英語表示で起動。
  - 言語切り替えUIは設けず、一部キーの欠損や読込エラー時は英語デフォルトへフォールバック。
  - マクロ再生モードの判定を文字列比較からコンボボックスのインデックス判定へ変更し、翻訳時でも正しく動作するように修正。
- **パッドプロファイル 1〜3 個別切替の追加とアクションコード修正**（`k806_hid.py`, `k806_i18n.py`, `k806_studio_lang.json`）
  - 従来の「パッドプロファイル切替（`0x17`）」を「パッドプロファイル1に切替」「パッドプロファイル2に切替」「パッドプロファイル3に切替」の3ボタンへ拡張。
  - 実機検証に基づき、ハードウェアプロファイルID `[0, 2, 3]` に対応するアクションコードを `0x17`（プロファイル1）・`0x19`（プロファイル2）・`0x1A`（プロファイル3）に修正。

