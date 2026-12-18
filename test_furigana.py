"""Unit & integration tests for Yu-Gi-Oh! Japanese Furigana Tool."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen

from server import FuriganaRequestHandler
from ygo_furigana import (
    FuriganaEngine,
    annotate,
    load_custom_dict,
    save_custom_dict,
    strip_furigana,
    to_ruby_html,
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
                self.assertIn("游戏王日文效果注音工具", body)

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


if __name__ == "__main__":
    unittest.main()
