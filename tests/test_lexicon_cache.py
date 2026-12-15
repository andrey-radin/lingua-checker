import asyncio

from app.analysis.lexicon import Lexicon
from app.services import lexicon_cache


async def test_concurrent_checks_share_one_dictionary_load(monkeypatch):
    loads = 0

    async def load(session):
        nonlocal loads
        loads += 1
        await asyncio.sleep(0)
        return Lexicon(total_words=1)

    async def references(session):
        pass

    monkeypatch.setattr(lexicon_cache, "_lexicon", None)
    monkeypatch.setattr(lexicon_cache, "load_lexicon", load)
    monkeypatch.setattr(lexicon_cache.references, "load_references", references)
    results = await asyncio.gather(*(lexicon_cache.get_lexicon(None) for _ in range(3)))
    assert loads == 1
    assert all(result is results[0] for result in results)
    assert await lexicon_cache.reload_lexicon(None) is not results[0]
