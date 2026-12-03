import json
import unittest

from bot.ollama_profiles import adapt, model_profile, prompt_echo


class ProfileTests(unittest.TestCase):
    def test_sizes(self):
        for model, expected in (("gemma3:1b", "small"), ("qwen3:1.7b", "small"),
                                ("gemma3:4b", "medium"), ("qwen3:8b", "full"),
                                ("unknown", "full")):
            self.assertEqual(model_profile(model), expected)

    def test_echo(self):
        prompt = json.dumps({"viesti": "mp kuvasta?"})
        self.assertTrue(prompt_echo("Viimeisin viesti: “mp kuvasta?”", prompt))
        self.assertFalse(prompt_echo("En näe kuvaa.", prompt))

    def test_small_chat(self):
        prompt = json.dumps({"henkilöt": [], "viesti": "Moi"})
        history = [{"role": "user", "content": "old"}] * 16
        profile, user, system, turns, budget = adapt("gemma3:1b", prompt, "rules", history)
        self.assertEqual(profile, "small")
        self.assertIn("Moi", user)
        self.assertEqual(len(turns), 4)
        self.assertEqual(budget, 128)
        self.assertEqual(system, "rules")

    def test_json_task_unchanged(self):
        prompt = '{"viesti":"test"}'
        self.assertEqual(adapt("gemma3:1b", prompt, "rules", [], json_response=True)[:3],
                         ("full", prompt, "rules"))
