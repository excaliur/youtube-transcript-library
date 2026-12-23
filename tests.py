"""Offline tests: python3 tests.py"""
import json, os, sqlite3, tempfile, unittest
from pathlib import Path
from unittest import mock
tmp = tempfile.TemporaryDirectory()
os.environ["YTLIB_DB"] = tmp.name + "/t.db"
os.environ["YTLIB_EXPORTS"] = tmp.name + "/out"
import library as L

L.PAUSE = 0
f = lambda u: [{"ext": "vtt", "url": "bad"}, {"ext": "json3", "url": u}]
caps = lambda *xs: {"events": [{"tStartMs": s * 1000, "segs": [{"utf8": t}]} for s, t in xs]}


def info(vid, title, **kw):
    return dict({"id": vid, "title": title, "channel_id": "UC1", "channel": "Chan/1", "upload_date": "20200102",
                 "duration": 4000, "language": "en", "automatic_captions": {"en-orig": f("u")}}, **kw)


class T(unittest.TestCase):
    def setUp(self):
        if L.DB_PATH.exists():
            L.DB_PATH.unlink()
        L.init()

    def save(self, d, c):
        with mock.patch.object(L, "ytdlp", return_value=d), mock.patch.object(L, "download_captions", return_value=c):
            return L.fetch_video(d["id"])

    def test_sources(self):
        for s, want in {"@abc": "channel", "youtube.com/@abc/videos": "channel", "https://m.youtube.com/channel/UCx/about": "channel",
                        "https://youtu.be/arj7oStGLkU?si=1": "video", "https://www.youtube.com/watch?v=arj7oStGLkU&list=PL1": "video",
                        "https://www.youtube.com/playlist?list=PL1": "playlist"}.items():
            self.assertEqual(L.parse_source(s)[0], want, s)
        for s in ("https://evil.com/@abc", "https://notyoutube.com/@a", "--exec x", "", "youtube.com"):
            with self.assertRaises(L.LibraryError, msg=s):
                L.parse_source(s)

    def test_track_choice(self):
        P = L.pick_track
        self.assertEqual(P({"language": "en", "subtitles": {"ar": f("a"), "en-GB": f("m")}, "automatic_captions": {"en-orig": f("o")}}), ("en-GB", 0, "m"))
        # a translation by humans must not beat the original speech
        self.assertEqual(P({"language": "zh", "subtitles": {"en": f("m")}, "automatic_captions": {"en": f("t"), "zh-orig": f("o")}}), ("zh", 1, "o"))
        self.assertEqual(P({"subtitles": {"live_chat": f("x"), "zh-Hans": f("z")}}), ("zh-Hans", 0, "z"))
        self.assertIsNone(P({"subtitles": {"live_chat": f("x")}}))

    def test_dubbed_videos(self):
        P = L.pick_track
        auto = {"ar-orig": f("ar"), "en-orig": f("en"), "zh-orig": f("zh"), "en": f("ar-to-en")}
        self.assertEqual(P({"language": "en-US", "automatic_captions": auto}), ("en", 1, "en"))
        self.assertEqual(P({"language": "zh-Hans", "automatic_captions": auto}), ("zh", 1, "zh"))
        self.assertEqual(P({"automatic_captions": auto, "formats": [
            {"language": "ar", "language_preference": -1}, {"language": "zh", "language_preference": 10}]}), ("zh", 1, "zh"))
        self.assertEqual(P({"automatic_captions": auto}), ("en", 1, "en"))

    def test_passages(self):
        p = L.to_passages(caps((0, "hello\nthere"), (5, "\n"), (10, "world"), (31, "next")))
        self.assertEqual(p, [(0, "hello there world"), (31, "next")])
        self.assertEqual(L.to_passages(caps((0, "黑洞"), (3, "是什么"))), [(0, "黑洞是什么")])

    def test_search_and_meta(self):
        self.save(info("aaaaaaaaaaa", "Cooking"), caps((0, "knives start here"), (40, "sharpening 100% steel")))
        self.save(info("bbbbbbbbbbb", "黑洞", language="zh", automatic_captions={"zh-orig": f("u")}), caps((0, "四维空间的黑洞")))
        s = lambda q, **k: [v["id"][0] for v in L.search(q, **k)["videos"]]
        self.assertEqual(s("knife"), []); self.assertEqual(s("sharpen"), ["a"]); self.assertEqual(s("art"), [])
        self.assertEqual(s("空间"), ["b"]); self.assertEqual(s("黑洞"), ["b"]); self.assertEqual(s("cooking"), ["a"])
        self.assertEqual(s('"start here"'), ["a"]); self.assertEqual(s('"here start"'), [])
        for odd in ('"', "a AND", "x*", "%", "-", "it's (", "NEAR(", "???"):
            s(odd)
        self.assertEqual(len(s("")), 2)
        L.set_meta("aaaaaaaaaaa", ["Food ", "food", ""], "my note")
        self.assertEqual(s("", tag="food"), ["a"])
        self.save(info("aaaaaaaaaaa", "Cooking"), caps((0, "replaced")))   # refetch keeps notes, drops old text
        self.assertEqual(L.get_video("aaaaaaaaaaa")["note"], "my note"); self.assertEqual(s("sharpen"), [])
        with self.assertRaises(L.LibraryError):                            # no captions must not erase a transcript
            self.save(info("aaaaaaaaaaa", "Cooking", automatic_captions={}), caps())
        self.assertEqual(s("replaced"), ["a"])
        L.backup(); L.backup()
        copies = list((L.DB_PATH.parent / "backups").glob("*"))
        self.assertEqual(len(copies), 1)
        con = L.sqlite3.connect(str(copies[0]))
        self.assertEqual(con.execute("SELECT count(*) FROM videos").fetchone()[0], 2); con.close()
        folder, n = L.export()
        self.assertEqual((n, len(list(Path(folder).rglob("*.md")))), (2, 2))
        L.remove_channel("UC1")
        self.assertEqual((s(""), s("replaced"), L.overview()["tags"]), ([], [], []))

    def test_bundle(self):
        for n in range(3):
            self.save(info("vid%08d" % n, "Talk %d" % n), caps((0, "word " * 400), (65, "end")))
        self.save(info("novid000000", "Silent", automatic_captions={}), caps())
        ids = L.matching_ids(channel="UC1")
        self.assertEqual(len(ids), 4)
        files, videos, skipped = L.bundle(ids + ids + ["missing"])
        self.assertEqual((len(files), videos, skipped), (1, 3, 1))
        self.assertIn("[1:05] end", files[0])
        files, videos, _ = L.bundle(ids, part_tokens=1200)
        self.assertEqual((len(files), videos), (2, 3))
        self.assertEqual(sum(f.count("## Transcript") for f in files), 3)
        self.assertEqual(L.bundle([])[0], [])
        self.assertGreater(L.tokens("黑洞" * 100), L.tokens("ab" * 100))

    def test_summary(self):
        self.save(info("aaaaaaaaaaa", "T"), caps((0, "secret text")))
        fake = Path(tmp.name) / "claude"

        def claude(result, error=False):
            fake.write_text("#!/bin/sh\ncat > '%s/in'\nprintf '%%s' '%s'\n" % (tmp.name, json.dumps({"result": result, "is_error": error})))
            fake.chmod(0o755)
        with mock.patch.object(L.shutil, "which", return_value=None), self.assertRaises(L.NeedsSetup):
            L.summarize("aaaaaaaaaaa")
        with mock.patch.dict(os.environ, PATH=tmp.name + ":" + os.environ["PATH"]):
            claude("Not logged in. Please run /login", True)
            with self.assertRaises(L.NeedsSetup):
                L.summarize("aaaaaaaaaaa")
            claude("Usage limit reached", True)
            with self.assertRaisesRegex(L.LibraryError, "Usage limit"):
                L.summarize("aaaaaaaaaaa")
            self.assertEqual(L.get_video("aaaaaaaaaaa")["summary"], "")
            claude("A short summary.")
            self.assertEqual(L.summarize("aaaaaaaaaaa"), "A short summary.")
        self.assertIn("secret text", (Path(tmp.name) / "in").read_text())
        self.assertIn("A short summary.", L.bundle(["aaaaaaaaaaa"])[0][0])
        self.save(info("aaaaaaaaaaa", "T"), caps((0, "secret text")))      # same text keeps the summary
        self.assertEqual(L.get_video("aaaaaaaaaaa")["summary"], "A short summary.")
        self.save(info("aaaaaaaaaaa", "T"), caps((0, "different")))        # new text clears it
        self.assertEqual(L.get_video("aaaaaaaaaaa")["summary"], "")

    def test_clean_up(self):
        words = "so um the first point is that you should always test your work before you share it >> "
        raw = [(i * 40, words + "[music]" * (i == 1)) for i in range(4)] + [(200, "[music]")]
        self.save(info("aaaaaaaaaaa", "T"), caps(*raw))
        tidy = "So, the first point is that you should always test your work before you share it."
        get = lambda: L.get_video("aaaaaaaaaaa")
        calls = []

        def reply(lines):
            def ask(system, prompt, source):
                calls.append(source)
                return lines if len(calls) == 1 else "[1] Nope."
            calls.clear()
            return mock.patch.object(L, "ask_claude", ask)
        full = "\n".join("[%d] %s" % (i, tidy) for i in range(1, 5)) + "\n[5]"
        with reply(full):
            self.assertEqual(L.clean_up("aaaaaaaaaaa"), 0)
        v = get()
        self.assertEqual([p["clean"] for p in v["passages"]], [tidy] * 4 + [""])
        self.assertIn(">>", v["passages"][0]["text"])                         # original kept
        self.assertEqual(len(L.spoken(v)), 4); self.assertEqual(len(L.spoken(v, True)), 5)
        self.assertNotIn(">>", L.bundle(["aaaaaaaaaaa"])[0][0]); self.assertIn(">>", L.markdown(v, True))
        self.save(info("aaaaaaaaaaa", "T"), caps(*raw))                       # same captions keep it
        self.assertTrue(get()["cleaned"])
        with reply(full.replace("[3] " + tidy, "[3] Test it.")):              # a shortened passage is refused
            self.assertEqual(L.clean_up("aaaaaaaaaaa"), 1)
        self.assertIsNone(get()["passages"][2]["clean"])
        with reply("I can't do that."), self.assertRaises(L.LibraryError):    # a bad answer changes nothing
            L.clean_up("aaaaaaaaaaa")
        self.assertTrue(get()["cleaned"])
        self.save(info("aaaaaaaaaaa", "T"), caps((0, "different")))
        self.assertFalse(get()["cleaned"])

    def test_old_library_gains_columns(self):
        L.DB_PATH.unlink()
        con = sqlite3.connect(str(L.DB_PATH))
        con.executescript(L.SCHEMA.replace("text TEXT NOT NULL,\n  clean TEXT);", "text TEXT NOT NULL);").replace(""",\n  summary TEXT NOT NULL DEFAULT '');""", ");"))
        con.execute("INSERT INTO channels(id,title,url) VALUES('c','C','u')")
        con.execute("INSERT INTO videos(id,channel_id,title,url,status,note) VALUES('v','c','T','u','ok','keep')")
        con.commit(); con.close()
        L.init(); L.init()
        self.assertFalse(L.get_video("v")["cleaned"])
        self.assertEqual((L.get_video("v")["summary"], L.get_video("v")["note"]), ("", "keep"))

    def test_import_resume_and_block(self):
        ids = ["%011d" % i for i in range(4)]
        fetched = []

        def yt(*a, **k):
            if "--flat-playlist" in a:
                return {"channel_id": "UC1", "channel": "C", "entries": [{"id": i} for i in ids]}
            v = a[-1][-11:]
            fetched.append(v)
            if v == ids[1] and fetched.count(v) == 1:
                raise L.LibraryError("Private video")
            if v == ids[3] and fetched.count(v) == 1:
                raise L.Blocked("limit")
            return info(v, v)
        with mock.patch.object(L, "ytdlp", yt), mock.patch.object(L, "download_captions", return_value=caps((0, "hi"))):
            p = {}
            with self.assertRaises(L.Blocked):
                L.run_import("@c", progress=p)
            self.assertEqual((p["saved"], len(p["failed"])), (2, 1))
            fetched[:] = [ids[1], ids[3]]
            p = L.run_import("@c")
            self.assertEqual((p["saved"], p["known"], p["phase"]), (2, 2, "finished"))


if __name__ == "__main__":
    unittest.main()
