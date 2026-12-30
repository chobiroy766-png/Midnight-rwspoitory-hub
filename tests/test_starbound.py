import io
import unittest
from unittest.mock import AsyncMock

from PIL import Image

from cogs import chest
from utils import chest as K, sets as ST


class StarboundTests(unittest.IsolatedAsyncioTestCase):
    def test_crews_and_assets(self):
        crews = [s for s in ST.all_sets() if s["game"] == "Starbound"]
        self.assertEqual(len(crews), 10)
        keys = [key for s in crews for key in s["items"]]
        self.assertEqual(len(set(keys)), 50)
        self.assertCountEqual(keys, [i["id"] for i in K.catalog().values() if i["game"] == "Starbound"])
        for key in keys:
            with Image.open(K.image(key)) as portrait:
                self.assertEqual(portrait.size, (512, 512))
                portrait.verify()
            with Image.open(K.ROOT.parent / "emojis" / f"ci_{key}.png") as emoji:
                self.assertEqual(emoji.size, (96, 96))
                emoji.verify()

    async def test_each_album_page(self):
        db = AsyncMock()
        db.fetch_all.return_value = []
        for crew in ST.all_sets():
            if crew["game"] != "Starbound":
                continue
            self.assertEqual(len(crew["items"]), 5)
            card, file = await chest.album_card(db, 100, crew["id"])
            with Image.open(io.BytesIO(file.fp.read())) as strip:
                self.assertEqual(strip.size, (1000, 240))
            file.close()
            self.assertIn(crew["name"], str(card.to_components()))
            picker = card.children[0].children[-1].pick
            self.assertEqual(len(picker.options), 10)
            self.assertEqual([o.value for o in picker.options if o.default], [crew["id"]])

    async def test_invalid_favorite(self):
        db = AsyncMock()
        self.assertFalse(await K.favorite(db, 100, "unknown_item"))
        db.fetch_one.assert_not_called()
        db.fetch_one.return_value = None
        self.assertFalse(await K.favorite(db, 100, "sb_soot"))
        self.assertTrue(await K.favorite(db, 100, None))

    def test_commands(self):
        for name in ("item", "favorite"):
            command = chest.Chest.chest.get_command(name)
            self.assertTrue(command.parameters[0].autocomplete)
        self.assertFalse(chest.Chest.chest.get_command("favorite").parameters[0].required)
