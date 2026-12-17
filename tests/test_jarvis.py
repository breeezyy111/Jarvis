"""Offline tests for Jarvis. Run with:  python3 -m unittest discover tests"""

import os
import tempfile
import time
import unittest

os.environ["JARVIS_HOME"] = tempfile.mkdtemp(prefix="jarvis-test-")
os.environ.pop("GEMINI_API_KEY", None)
os.environ.pop("GOOGLE_API_KEY", None)

from jarvis import brain, config, skills  # noqa: E402


class SkillTests(unittest.TestCase):
    def setUp(self):
        for f in ("notes.json", "todos.json", "memory.json", "reminders.json"):
            config.save_json(f, [])

    def test_calculate(self):
        self.assertIn("= 14", skills.calculate("2 + 3 * 4"))
        self.assertIn("= 1,024", skills.calculate("2^10"))
        self.assertIn("= 12", skills.calculate("sqrt(144)"))
        self.assertIn("= 12", skills.calculate("15% of 80"))
        self.assertIn("= 42", skills.calculate("6 times 7"))
        self.assertIn("zero", skills.calculate("1/0"))
        self.assertIn("couldn't", skills.calculate("__import__('os')"))

    def test_units(self):
        self.assertIn("1.609", skills.convert_units(1, "mile", "km"))
        self.assertIn("212.00°F", skills.convert_units(100, "C", "F"))
        self.assertIn("Cannot", skills.convert_units(1, "kg", "km"))

    def test_notes_and_todos(self):
        skills.add_note("buy milk")
        self.assertIn("buy milk", skills.list_notes())
        skills.delete_note(1)
        self.assertEqual(skills.list_notes(), "You have no notes.")
        skills.add_todo("homework")
        skills.complete_todo(1)
        self.assertIn("[x] homework", skills.list_todos())
        skills.clear_completed_todos()
        self.assertIn("empty", skills.list_todos())

    def test_memory(self):
        skills.remember_fact("The user's favorite color is blue.")
        self.assertIn("blue", skills.recall_facts())
        self.assertIn("blue", brain.system_prompt(config.load_config()))
        skills.forget_fact("color")
        self.assertIn("haven't", skills.recall_facts())

    def test_reminder_fires(self):
        fired = []
        sched = skills.ReminderScheduler()
        sched.set_notifier(fired.append)
        config.save_json("reminders.json", [{"message": "stretch", "at": time.time() - 1}])
        sched.start()
        time.sleep(2.5)
        sched.stop()
        self.assertTrue(any("stretch" in m for m in fired))

    def test_set_reminder(self):
        self.assertIn("Reminder set", skills.set_reminder("call mom", minutes=10))
        self.assertIn("call mom", skills.list_reminders())

    def test_days_until_and_password(self):
        self.assertIn("days", skills.days_until("2999-01-01"))
        self.assertGreaterEqual(len(skills.generate_password(20).split(": ")[1]), 20)

    def test_time_is_always_eastern(self):
        # Even if the computer's clock is set to another zone, Jarvis uses US Eastern time.
        os.environ["TZ"] = "Asia/Tokyo"
        time.tzset()
        try:
            self.assertIn(config.now().tzname(), ("EST", "EDT"))
            reply = skills.get_current_time()
            self.assertRegex(reply, r" E[SD]T ")
            self.assertIn(config.now().strftime("%A"), reply)
            out = skills.set_reminder("test", at_time="09:30")
            self.assertRegex(out, r"9:30 AM E[SD]T")
            when = config.from_timestamp(config.load_json("reminders.json", [])[0]["at"])
            self.assertEqual((when.hour, when.minute), (9, 30))
        finally:
            os.environ.pop("TZ", None)
            time.tzset()

    def test_tools_have_docstrings(self):
        for tool in skills.TOOLS:
            self.assertTrue(tool.__doc__, tool.__name__)


class OfflineBrainTests(unittest.TestCase):
    def setUp(self):
        self.b = brain.Brain({"honorific": "sir"})

    def test_mode(self):
        self.assertEqual(self.b.mode, "Offline")

    def test_routes(self):
        self.assertIn("It is", self.b.ask("what time is it?"))
        self.assertIn("= 20", self.b.ask("what is 4 * 5"))
        self.assertIn("Note #", self.b.ask("take a note call the bank"))
        self.assertIn("call the bank", self.b.ask("show my notes"))
        self.assertIn("Added", self.b.ask("add essay to my to-do list"))
        self.assertIn("essay", self.b.ask("show my to-do list"))
        self.assertIn("Reminder set", self.b.ask("remind me to drink water in 5 minutes"))
        self.assertIn("Reminder set", self.b.ask("set a timer for 10 minutes"))
        self.assertIn("remember", self.b.ask("remember that my dog is named Rex"))
        self.assertIn("Rex", self.b.ask("what do you remember"))
        self.assertIn("heads", self.b.ask("flip a coin").replace("tails", "heads"))
        self.assertIn("sir", self.b.ask("hello"))
        self.assertIn("km", self.b.ask("convert 10 miles to km"))


if __name__ == "__main__":
    unittest.main()
