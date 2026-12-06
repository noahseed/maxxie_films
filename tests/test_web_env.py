import importlib.util
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "deploy" / "configure-web-env.py"
SPEC = importlib.util.spec_from_file_location("configure_web_env", SCRIPT)
web_config = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(web_config)


class WebEnvTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bot = Path(tmp.name) / "bot.env"
        self.web = Path(tmp.name) / "web.env"
        self.bot.write_text("BOT_TOKEN=123:dummy-token\nCHANNEL_ID=-10042\nADMIN_USER_IDS=77\nDATABASE_URL=private\n")

    def test_only_allowed_values_and_permissions(self):
        self.web.write_text("WEB_SESSION_KEY=" + "a" * 64 + "\nUNUSED=value\n")
        web_config.sync_web_env(self.bot, self.web)
        self.assertEqual(self.web.read_text(), "WEB_SESSION_KEY=" + "a" * 64 + "\nBOT_TOKEN=123:dummy-token\nCHANNEL_ID=-10042\n")
        self.assertEqual(stat.S_IMODE(self.web.stat().st_mode), 0o600)

    def test_rotation_retains_session(self):
        web_config.sync_web_env(self.bot, self.web)
        key = self.web.read_text().splitlines()[0]
        self.assertRegex(key, r"^WEB_SESSION_KEY=[a-f0-9]{64}$")
        self.bot.write_text("BOT_TOKEN='124:other-dummy'\n")
        web_config.sync_web_env(self.bot, self.web)
        self.assertEqual(self.web.read_text().splitlines(), [key, "BOT_TOKEN=124:other-dummy", "CHANNEL_ID=@maxxie_films"])

    def test_invalid_source_leaves_existing_file_intact(self):
        web_config.sync_web_env(self.bot, self.web)
        previous = self.web.read_bytes()
        self.bot.write_text("BOT_TOKEN=invalid\n")
        with self.assertRaises(ValueError):
            web_config.sync_web_env(self.bot, self.web)
        self.assertEqual(self.web.read_bytes(), previous)
