"""Unit & integration tests for Yu-Gi-Oh! Japanese Furigana Tool."""

from __future__ import annotations

import base64
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen

import server as server_mod
from server import FuriganaRequestHandler
from ygo_furigana import (
    BLANK_PLACEHOLDER_PNG_B64,
    DEFAULT_STUDIO_PACKS_DIR,
    FuriganaEngine,
    annotate,
    convert_studio_card,
    list_studio_packs,
    load_cn2jp_dict,
    load_custom_dict,
    load_studio_pack,
    resolve_template_mode,
    save_cn2jp_dict,
    save_custom_dict,
    strip_furigana,
    to_ruby_html,
    translate_cn_to_jp,
)


class TestYGOFurigana(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = FuriganaEngine(custom_dict={})

    def test_user_exact_example(self) -> None:
        src = (
            "Lモンスターを含むサイバース族モンスター2体以上\n"
            "このカード名の②の効果は1ターンに1度しか使用できない。"
            "①：このカードの攻撃力はL素材としたLモンスターのリンクマーカーの数合計×700アップする。"
            "②：このカードがL召喚した場合、フィールドのカード1枚を対象として発動できる。そのカードを除外する。"
            "③：このカードがフィールドから離れた場合に除外する。"
        )
        expected = (
            "[L(リンク)]モンスターを[含(ふく)]むサイバース[族(ぞく)]モンスター2[体(たい)][以(い)][上(じょう)]\n"
            "このカード[名(めい)]の②の[効(こう)][果(か)]は1ターンに1[度(ど)]しか[使(し)][用(よう)]できない。"
            "①：このカードの[攻(こう)][撃(げき)][力(りょく)]は[L(リンク)][素(そ)][材(ざい)]とした[L(リンク)]モンスターのリンクマーカーの[数(かず)][合(ごう)][計(けい)]×700アップする。"
            "②：このカードが[L(リンク)][召(しょう)][喚(かん)]した[場(ば)][合(あい)]、フィールドのカード1[枚(まい)]を[対(たい)][象(しょう)]として[発(はつ)][動(どう)]できる。そのカードを[除(じょ)][外(がい)]する。"
            "③：このカードがフィールドから[離(はな)]れた[場(ば)][合(あい)]に[除(じょ)][外(がい)]する。"
        )
        res = self.engine.annotate(src)
        self.assertEqual(res.text, expected)
        self.assertEqual(res.fallback_hits, [])
        self.assertEqual(res.unknown_kanji, [])
        # Idempotency & strip roundtrip
        self.assertEqual(self.engine.annotate(res.text).text, expected)
        self.assertEqual(strip_furigana(res.text), src)

    def test_ocg_special_races_and_trap(self) -> None:
        src = "獣族・獣戦士族・鳥獣族・雷族・水族・炎族・魚族・魔法使い族・通常罠・永続罠"
        expected = (
            "[獣(けもの)][族(ぞく)]・"
            "[獣(じゅう)][戦(せん)][士(し)][族(ぞく)]・"
            "[鳥(ちょう)][獣(じゅう)][族(ぞく)]・"
            "[雷(いかずち)][族(ぞく)]・"
            "[水(みず)][族(ぞく)]・"
            "[炎(ほのお)][族(ぞく)]・"
            "[魚(さかな)][族(ぞく)]・"
            "[魔(ま)][法(ほう)][使(つか)]い[族(ぞく)]・"
            "[通(つう)][常(じょう)][罠(トラップ)]・"
            "[永(えい)][続(ぞく)][罠(トラップ)]"
        )
        self.assertEqual(self.engine.annotate(src).text, expected)

    def test_abbreviations_and_non_mangling(self) -> None:
        src = "EXデッキの融合・S・X・P・LモンスターとＥＸデッキのＬ召喚。LPを1000払い、LINKやATKはそのまま。"
        res = self.engine.annotate(src)
        self.assertIn("[EX(エクストラ)]デッキ", res.text)
        self.assertIn("[ＥＸ(エクストラ)]デッキ", res.text)
        self.assertIn("[S(シンクロ)]・[X(エクシーズ)]・[P(ペンデュラム)]・[L(リンク)]モンスター", res.text)
        self.assertIn("[Ｌ(リンク)][召(しょう)][喚(かん)]", res.text)
        self.assertIn("LPを1000[払(はら)]い", res.text)
        self.assertIn("LINKやATKはそのまま", res.text)

        res_lp = self.engine.annotate("LPを1000払う", annotate_lp=True)
        self.assertEqual(res_lp.text, "[LP(ライフポイント)]を1000[払(はら)]う")

    def test_context_disambiguations(self) -> None:
        cases = [
            ("表側表示と裏側守備表示", "[表(おもて)][側(がわ)][表(ひょう)][示(じ)]と[裏(うら)][側(がわ)][守(しゅ)][備(び)][表(ひょう)][示(じ)]"),
            ("1度に複数回、発動する度に数が増える", "1[度(ど)]に[複(ふく)][数(すう)][回(かい)]、[発(はつ)][動(どう)]する[度(たび)]に[数(かず)]が[増(ふ)]える"),
            ("バトルフェイズ中にその中から1体を選ぶ", "バトルフェイズ[中(ちゅう)]にその[中(なか)]から1[体(たい)]を[選(えら)]ぶ"),
            ("墓地へは行かず除外される。戦闘を行う。", "[墓(ぼ)][地(ち)]へは[行(い)]かず[除(じょ)][外(がい)]される。[戦(せん)][闘(とう)]を[行(おこな)]う。"),
            ("その後、ダメージ計算前に発動した時、終了時まで無効", "その[後(ご)]、ダメージ[計(けい)][算(さん)][前(まえ)]に[発(はつ)][動(どう)]した[時(とき)]、[終(しゅう)][了(りょう)][時(じ)]まで[無(む)][効(こう)]"),
            ("元々の持ち主の手札に戻し、その内の1枚を取り除く", "[元(もと)][々(もと)]の[持(も)]ち[主(ぬし)]の[手(て)][札(ふだ)]に[戻(もど)]し、その[内(うち)]の1[枚(まい)]を[取(と)]り[除(のぞ)]く"),
            ("①の方法で特殊召喚する", "①の[方(ほう)][法(ほう)]で[特(とく)][殊(しゅ)][召(しょう)][喚(かん)]する"),
            ("ルール上ドラゴン族としても扱う。デッキの上から確認する。", "ルール[上(じょう)]ドラゴン[族(ぞく)]としても[扱(あつか)]う。デッキの[上(うえ)]から[確(かく)][認(にん)]する。"),
        ]
        for src, expected in cases:
            with self.subTest(src=src):
                self.assertEqual(self.engine.annotate(src).text, expected)

    def test_custom_dict_and_quotes_option(self) -> None:
        custom = {
            "星月": "[星月(ジェミニ)]",
            "白辰": "[白(はく)][辰(しん)]",
        }
        eng = FuriganaEngine(custom_dict=custom)
        src = "「星月」モンスターと「白辰」魔法カードと「未知漢字」1枚"
        res_no_q = eng.annotate(src, annotate_quotes=False)
        self.assertEqual(
            res_no_q.text,
            "「[星月(ジェミニ)]」モンスターと「[白(はく)][辰(しん)]」[魔(ま)][法(ほう)]カードと「未知漢字」1[枚(まい)]",
        )

    def test_word_level_and_normalize_width(self) -> None:
        res = self.engine.annotate("Ｌモンスター２体の攻撃力", per_char=False, normalize_width=True)
        self.assertEqual(res.text, "[L(リンク)]モンスター2[体(たい)]の[攻撃力(こうげきりょく)]")

    def test_custom_dict_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "custom_dict.json")
            save_custom_dict({"星月": "[星月(ジェミニ)]", "白辰": "[白(はく)][辰(しん)]"}, p)
            loaded = load_custom_dict(p)
            self.assertEqual(loaded, {"星月": "[星月(ジェミニ)]", "白辰": "[白(はく)][辰(しん)]"})

    def test_ruby_html_escaping(self) -> None:
        h = to_ruby_html("<script>[攻(こう)]</script>\n[撃(げき)]")
        self.assertIn("&lt;script&gt;<ruby>攻<rt>こう</rt></ruby>&lt;/script&gt;<br><ruby>撃<rt>げき</rt></ruby>", h)

    def test_cli_end_to_end(self) -> None:
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "furigana.py")
        proc = subprocess.run(
            [sys.executable, script, "L召喚した場合に除外する"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertEqual(
            proc.stdout.strip(),
            "[L(リンク)][召(しょう)][喚(かん)]した[場(ば)][合(あい)]に[除(じょ)][外(がい)]する",
        )
        proc_strip = subprocess.run(
            [sys.executable, script, "--strip", proc.stdout.strip()],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertEqual(proc_strip.stdout.strip(), "L召喚した場合に除外する")

    def test_web_server_api(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), FuriganaRequestHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            with urlopen(f"http://127.0.0.1:{port}/") as resp:
                self.assertEqual(resp.status, 200)
                body = resp.read().decode("utf-8")
                self.assertIn("游戏王制卡器 JSON 生成", body)

            req = Request(
                f"http://127.0.0.1:{port}/api/annotate",
                data=json.dumps({"text": "Lモンスターを除外する"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["ok"])
                self.assertEqual(data["text"], "[L(リンク)]モンスターを[除(じょ)][外(がい)]する")
                self.assertIn("<ruby>L<rt>リンク</rt></ruby>", data["ruby_html"])
        finally:
            server.shutdown()
            server.server_close()


class TestCN2JPAndCardMaker(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = FuriganaEngine(custom_dict={})
        self.names = {"吉米奈": "ジェミナイ", "极其": "キワメテ"}

    def test_cn2jp_exact_reference_link_card(self) -> None:
        cn = (
            "包含连接怪兽的电子界族怪兽2只以上\n"
            "这个卡名的②的效果1回合只能使用1次。"
            "①：这张卡的攻击力上升作为连接素材的连接怪兽的连接标记数量合计×700。"
            "②：这张卡连接召唤的场合，以场上1张卡为对象才能发动。那张卡除外。"
            "③：这张卡从场上离开的场合除外。"
        )
        jp = translate_cn_to_jp(cn, name_map=self.names, is_extra_deck=True)
        ann = self.engine.annotate(jp)
        expected = (
            "[L(リンク)]モンスターを[含(ふく)]むサイバース[族(ぞく)]モンスター2[体(たい)][以(い)][上(じょう)]\n"
            "このカード[名(めい)]の②の[効(こう)][果(か)]は1ターンに1[度(ど)]しか[使(し)][用(よう)]できない。"
            "①：このカードの[攻(こう)][撃(げき)][力(りょく)]は[L(リンク)][素(そ)][材(ざい)]とした[L(リンク)]モンスターのリンクマーカーの[数(かず)][合(ごう)][計(けい)]×700アップする。"
            "②：このカードが[L(リンク)][召(しょう)][喚(かん)]した[場(ば)][合(あい)]、フィールドのカード1[枚(まい)]を[対(たい)][象(しょう)]として[発(はつ)][動(どう)]できる。そのカードを[除(じょ)][外(がい)]する。"
            "③：このカードがフィールドから[離(はな)]れた[場(ば)][合(あい)]に[除(じょ)][外(がい)]する。"
        )
        self.assertEqual(ann.text, expected)
        self.assertEqual(ann.fallback_hits, [])
        self.assertEqual(ann.unknown_kanji, [])

    def test_cn2jp_synchro_and_bullets(self) -> None:
        synchro_cn = (
            "调整＋调整以外的电子界族怪兽1只以上\n"
            "①：1回合1次，对方把魔法·陷阱·怪兽的效果发动时才能发动。那个发动无效并破坏。"
        )
        jp = translate_cn_to_jp(synchro_cn, name_map=self.names, is_extra_deck=True)
        self.assertIn("チューナー＋チューナー以外のサイバース族モンスター1体以上", jp)
        self.assertIn("その発動を無効にし破壊する。", jp)

        trap_cn = (
            "①：自己·对方回合，根据自己除外状态的「吉米奈」怪兽的种类数量，从以下效果选择1个发动。\n"
            "●4只以上：自己除外状态的2种类「吉米奈」怪兽回到卡组·额外卡组。那之后，自己抽1张。\n"
            "●7只以上：自己除外状态的「吉米奈」怪兽全部回到卡组·额外卡组。那之后，可以选对方场上1张卡里侧除外。"
        )
        trap_jp = translate_cn_to_jp(trap_cn, name_map=self.names, is_extra_deck=False)
        self.assertIn("以下の効果から1つを選択して発動できる。", trap_jp)
        self.assertIn("●4体以上：", trap_jp)
        self.assertIn("裏側で除外できる。", trap_jp)

    def test_cn2jp_dict_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "cn2jp_dict.json")
            save_cn2jp_dict({"吉米奈": "ジェミナイ", "白辰": "ハクシン"}, p)
            loaded = load_cn2jp_dict(p)
            self.assertEqual(loaded, {"吉米奈": "ジェミナイ", "白辰": "ハクシン"})

    def test_template_policy_and_card_types(self) -> None:
        # Default policy: Link -> modern, Pendulum -> series9 (5), rest -> series8 (4)
        self.assertEqual(resolve_template_mode(0x4000021), ("modern", 0))
        self.assertEqual(resolve_template_mode(0x1000021), ("past", 5))
        self.assertEqual(resolve_template_mode(0x21), ("past", 4))
        self.assertEqual(resolve_template_mode(0x2021), ("past", 4))
        self.assertEqual(resolve_template_mode(0x10002), ("past", 4))
        self.assertEqual(resolve_template_mode(0x100004), ("past", 4))

        # Policy overrides
        self.assertEqual(resolve_template_mode(0x21, "modern"), ("modern", 0))
        self.assertEqual(resolve_template_mode(0x21, "series9"), ("past", 5))
        self.assertEqual(resolve_template_mode(0x21, "series10"), ("past", 6))
        self.assertEqual(resolve_template_mode(0x4000021, "series8"), ("modern", 0))

        # Pendulum mock card conversion
        pend_card = {
            "id": 99209999,
            "name": "测试灵摆",
            "type": 0x1000021,  # Monster + Effect + Pendulum
            "atk": -2,
            "def": 1500,
            "level": 4,
            "lscale": 8,
            "race": 0x1000000,
            "attribute": 16,
            "desc": "①：这张卡从场上离开的场合除外。",
            "pend_desc": "①：自己主要阶段才能发动。自己抽1张。",
        }
        res = convert_studio_card(
            pend_card,
            pack_name="TEST",
            index=1,
            furigana_engine=self.engine,
            cn2jp_names=self.names,
        )
        mj = res["maker_json"]
        self.assertEqual(mj["template_index"], 5)
        self.assertNotIn("template", mj)
        self.assertEqual(mj["name"], "测试灵摆")
        self.assertEqual(mj["image"], BLANK_PLACEHOLDER_PNG_B64)
        self.assertTrue(base64.b64decode(mj["image"]).startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(mj["ATK"], "?")
        self.assertEqual(mj["DEF"], "1500")
        self.assertEqual(mj["extra1"], 9)
        self.assertEqual(mj["lb_level"], "8")
        self.assertIn("ドロー", mj["lb_text"])
        self.assertEqual(mj["cardpack"], "TEST-JP001")

        # Counter Trap conversion
        trap_card = {
            "id": 99209998,
            "name": "测试反击",
            "type": 0x100004,
            "desc": "①：对方把怪兽的效果发动时才能发动。那个发动无效并破坏。",
        }
        trap_res = convert_studio_card(
            trap_card,
            pack_name="TEST",
            index=2,
            furigana_engine=self.engine,
            cn2jp_names=self.names,
        )
        tmj = trap_res["maker_json"]
        self.assertEqual(tmj["card_type"], 2)
        self.assertEqual(tmj["mt_type"], 5)
        self.assertEqual(tmj["title_color"], [255, 255, 255])
        self.assertEqual(tmj["template_index"], 4)

    def test_reference_schema_parity_and_real_packs(self) -> None:
        if not os.path.isdir(DEFAULT_STUDIO_PACKS_DIR):
            self.skipTest("DIY Studio packs directory not present")

        packs = list_studio_packs(DEFAULT_STUDIO_PACKS_DIR)
        self.assertGreaterEqual(len(packs), 1)

        # Check all cards across all packs convert cleanly without fallback/unknown kanji
        simplified_only = set("这只张发从将给选连动离牌组击兽")
        for pinfo in packs:
            pack = load_studio_pack(pinfo["pack_name"], DEFAULT_STUDIO_PACKS_DIR)
            for idx, card in enumerate(pack["cards"], 1):
                res = convert_studio_card(
                    card,
                    pack_name=pinfo["pack_name"],
                    index=idx,
                    furigana_engine=self.engine,
                    cn2jp_names=self.names,
                    annotate_quotes=False,
                )
                mj = res["maker_json"]
                self.assertEqual(mj["image"], BLANK_PLACEHOLDER_PNG_B64)
                self.assertEqual(mj["name"], card["name"])
                self.assertEqual(len(mj["cardpass"]), 8)
                self.assertEqual(res["fallback_hits"], [], f"fallback on {card['name']}")
                self.assertEqual(res["unknown_kanji"], [], f"unknown on {card['name']}")
                # Outside 「...」 quotes, no simplified-only Chinese characters should remain
                import re
                stripped = re.sub(r"「[^」]*」", "", res["jp_text"])
                leftovers = [ch for ch in stripped if ch in simplified_only]
                self.assertEqual(leftovers, [], f"untranslated CN chars in {card['name']}: {res['jp_text']}")

        # Exact key-set parity against user's reference JSON files when available
        ref1_path = r"c:\Users\Mrxrm\OneDrive\Dokument\杂物\卡牌\GMN1\星光之吉米奈.json"
        ref7_path = r"c:\Users\Mrxrm\OneDrive\Dokument\杂物\卡牌\GMN1\星月之吉米奈 永恒誓约.json"
        if os.path.isfile(ref1_path) and os.path.isfile(ref7_path):
            gmn1 = load_studio_pack("GMN1", DEFAULT_STUDIO_PACKS_DIR)
            c1 = next(c for c in gmn1["cards"] if c["id"] == 99200001)
            c7 = next(c for c in gmn1["cards"] if c["id"] == 99200007)
            r1 = convert_studio_card(c1, pack_name="GMN1", index=1, furigana_engine=self.engine, cn2jp_names=self.names)
            r7 = convert_studio_card(c7, pack_name="GMN1", index=7, furigana_engine=self.engine, cn2jp_names=self.names)
            with open(ref1_path, "r", encoding="utf-8") as f:
                ref1 = json.load(f)
            with open(ref7_path, "r", encoding="utf-8") as f:
                ref7 = json.load(f)
            self.assertEqual(set(r1["maker_json"].keys()), set(ref1.keys()))
            self.assertEqual(set(r7["maker_json"].keys()), set(ref7.keys()))
            self.assertEqual(r7["maker_json"]["effect_text"], ref7["effect_text"])
            self.assertEqual(r7["maker_json"]["link_status"], ref7["link_status"])
            self.assertEqual(r1["maker_json"]["template_index"], 4)
            self.assertEqual(r7["maker_json"]["template"], 0)

    def test_export_cli_end_to_end(self) -> None:
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "export_cardmaker.py")
        with tempfile.TemporaryDirectory() as td:
            pack_path = os.path.join(td, "DEMO.json")
            out_dir = os.path.join(td, "out")
            sample_pack = {
                "pack_name": "DEMO",
                "cards": [
                    {
                        "id": 99208001,
                        "name": "示例星怪",
                        "type": 0x21,
                        "atk": 700,
                        "def": 700,
                        "level": 1,
                        "race": 0x1000000,
                        "attribute": 16,
                        "desc": "①：这张卡从场上离开的场合除外。",
                    },
                    {
                        "id": 99208002,
                        "name": "示例连接",
                        "type": 0x4000021,
                        "atk": 1400,
                        "def": 0,
                        "level": 2,
                        "link_markers": 5,
                        "race": 0x1000000,
                        "attribute": 32,
                        "desc": "电子界族怪兽2只\n①：这张卡从场上离开的场合除外。",
                    },
                ],
            }
            with open(pack_path, "w", encoding="utf-8") as f:
                json.dump(sample_pack, f, ensure_ascii=False)

            subprocess.run(
                [sys.executable, script, pack_path, "-o", out_dir],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=True,
            )
            f1 = os.path.join(out_dir, "示例星怪.json")
            f2 = os.path.join(out_dir, "示例连接.json")
            self.assertTrue(os.path.isfile(f1))
            self.assertTrue(os.path.isfile(f2))
            with open(f1, "r", encoding="utf-8") as f:
                d1 = json.load(f)
            with open(f2, "r", encoding="utf-8") as f:
                d2 = json.load(f)
            self.assertEqual(d1["template_index"], 4)
            self.assertEqual(d2["template"], 0)
            self.assertEqual(d2["link_status"], [False, False, False, False, False, True, False, True])

            # Test --ids + --name-by-id
            out_dir2 = os.path.join(td, "out2")
            subprocess.run(
                [sys.executable, script, pack_path, "--ids", "99208002", "--name-by-id", "-o", out_dir2],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=True,
            )
            self.assertEqual(os.listdir(out_dir2), ["99208002.json"])

    def test_cardmaker_web_api_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            packs_dir = os.path.join(td, "packs")
            os.makedirs(packs_dir, exist_ok=True)
            sample_pack = {
                "pack_name": "MOCK",
                "cards": [
                    {
                        "id": 99207001,
                        "name": "测试吉米奈",
                        "type": 0x21,
                        "atk": 700,
                        "def": 700,
                        "level": 1,
                        "race": 0x1000000,
                        "attribute": 16,
                        "desc": "①：这张卡召唤的场合才能发动。从卡组把1张「极其」魔法卡加入手卡。",
                    }
                ],
            }
            with open(os.path.join(packs_dir, "MOCK.json"), "w", encoding="utf-8") as f:
                json.dump(sample_pack, f, ensure_ascii=False)

            cn2jp_path = os.path.join(td, "cn2jp_dict.json")
            save_cn2jp_dict({"吉米奈": "ジェミナイ", "极其": "キワメテ"}, cn2jp_path)

            old_packs_dir = FuriganaRequestHandler.studio_packs_dir
            old_cn2jp_path = server_mod.DEFAULT_CN2JP_DICT_PATH
            FuriganaRequestHandler.studio_packs_dir = packs_dir
            server_mod.DEFAULT_CN2JP_DICT_PATH = cn2jp_path

            srv = ThreadingHTTPServer(("127.0.0.1", 0), FuriganaRequestHandler)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                base = f"http://127.0.0.1:{port}"

                # GET /api/studio-packs
                with urlopen(f"{base}/api/studio-packs") as resp:
                    d = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(d["ok"])
                    self.assertEqual([p["pack_name"] for p in d["packs"]], ["MOCK"])

                # GET + POST /api/cn2jp-dict
                with urlopen(f"{base}/api/cn2jp-dict") as resp:
                    d = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(d["names"]["极其"], "キワメテ")

                req = Request(
                    f"{base}/api/cn2jp-dict",
                    data=json.dumps({"names": {"吉米奈": "ジェミナイ", "极其": "キワメテ", "白辰": "ハクシン"}}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(req) as resp:
                    d = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(d["names"]["白辰"], "ハクシン")

                # POST /api/translate
                req = Request(
                    f"{base}/api/translate",
                    data=json.dumps({"text": "①：这张卡从场上离开的场合除外。"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(req) as resp:
                    d = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(d["ok"])
                    self.assertIn("[除(じょ)][外(がい)]する", d["annotated_text"])

                # POST /api/convert-pack
                req = Request(
                    f"{base}/api/convert-pack",
                    data=json.dumps({"pack_name": "MOCK", "template_policy": "series8_link_modern"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(req) as resp:
                    conv = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(conv["ok"])
                    self.assertEqual(len(conv["cards"]), 1)
                    card_item = conv["cards"][0]
                    self.assertEqual(card_item["maker_json"]["name"], "测试吉米奈")
                    self.assertEqual(card_item["maker_json"]["image"], BLANK_PLACEHOLDER_PNG_B64)
                    self.assertEqual(card_item["maker_json"]["template_index"], 4)
                    self.assertIn("「キワメテ」", card_item["jp_text"])

                # POST /api/convert-card with manual JP edit
                req = Request(
                    f"{base}/api/convert-card",
                    data=json.dumps(
                        {
                            "card": sample_pack["cards"][0],
                            "pack_name": "MOCK",
                            "index": 1,
                            "custom_name": "自定义名称",
                            "custom_jp_text": "①：このカードを除外する。",
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(req) as resp:
                    cc = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(cc["card"]["maker_json"]["name"], "自定义名称")
                    self.assertEqual(cc["card"]["annotated_text"], "①：このカードを[除(じょ)][外(がい)]する。")

                # POST /api/export-folder
                export_dir = os.path.join(td, "exported")
                req = Request(
                    f"{base}/api/export-folder",
                    data=json.dumps({"pack_name": "MOCK", "output_dir": export_dir, "cards": conv["cards"]}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(req) as resp:
                    ef = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(ef["ok"])
                    self.assertEqual(ef["count"], 1)
                    self.assertTrue(os.path.isfile(os.path.join(export_dir, "测试吉米奈.json")))

                # POST /api/export-zip
                req = Request(
                    f"{base}/api/export-zip",
                    data=json.dumps({"pack_name": "MOCK", "cards": conv["cards"]}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(req) as resp:
                    zbytes = resp.read()
                    with zipfile.ZipFile(io.BytesIO(zbytes), "r") as zf:
                        self.assertEqual(zf.namelist(), ["测试吉米奈.json"])
                        payload = json.loads(zf.read("测试吉米奈.json").decode("utf-8"))
                        self.assertEqual(payload["cardpass"], "99207001")
            finally:
                srv.shutdown()
                srv.server_close()
                FuriganaRequestHandler.studio_packs_dir = old_packs_dir
                server_mod.DEFAULT_CN2JP_DICT_PATH = old_cn2jp_path


if __name__ == "__main__":
    unittest.main()
