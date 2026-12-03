import unittest
from bot.image_context import recheck_question, recheck_answer


class ImageRecheckTests(unittest.TestCase):
    def test_detail_requests(self):
        for question in ("Montako tölkkiä kuvassa on?", "Mitä kuvassa lukee?",
                         "Oletko varma?", "se on miku siinä kuvassa", "How many cans?"):
            with self.subTest(question=question):
                self.assertTrue(recheck_question(question))

    def test_opinion(self):
        self.assertFalse(recheck_question("mp kuvasta?"))

    def test_uncertainty(self):
        for answer in ("KUVATARKISTUS", "En näe tarkkaa määrää.", "Kuvaus ei riitä."):
            self.assertTrue(recheck_answer(answer))
        self.assertFalse(recheck_answer("Hauska meemi!"))
