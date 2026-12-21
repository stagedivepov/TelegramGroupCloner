import asyncio
from types import SimpleNamespace as NS
from pathlib import Path
import pytest
from telethon import types as T
from config import DEFAULTS, validate, Profiles
from storage import Checkpoint
from topics import topic_id, stable_id
from messages import groups, async_groups, reply_for
from cloner import result_ids, Control, Cancelled, Cloner

def test_validation():
    with pytest.raises(ValueError): validate(DEFAULTS)
    validate(dict(DEFAULTS,api_id="123",api_hash="a"*32))
    with pytest.raises(ValueError): validate(dict(DEFAULTS,api_id="123",api_hash="z"*32))

def test_checkpoint_resume(tmp_path):
    p=tmp_path/"state.sqlite"
    s=Checkpoint(p)
    s.set_topic(1,2,3,4)
    target,rid=s.reserve(1,2,10)
    assert target is None and rid
    s.close()
    s=Checkpoint(p)
    assert s.topic(1,2,3)==4
    assert s.reserve(1,2,10)==(None,rid)
    s.complete(1,2,10,99)
    assert s.mapped(1,2,10)==99 and s.has_pair(1,2)
    assert s.mapped(2,1,10) is None
    s.close()

def test_album_grouping():
    seq=[NS(id=i,grouped_id=g) for i,g in enumerate([None,7,7,8,8,None])]
    assert [[x.id for x in b] for b in groups(seq)]==[[0],[1,2],[3,4],[5]]
    async def run():
        async def stream():
            for x in seq: yield x
        return [[x.id for x in b] async for b in async_groups(stream())]
    assert asyncio.run(run())==[[0],[1,2],[3,4],[5]]

def test_topics_and_replies():
    m=NS(reply_to=NS(forum_topic=True,reply_to_top_id=42,reply_to_msg_id=15))
    assert topic_id(m)==42
    assert topic_id(NS(reply_to=None))==1
    r=reply_for(m,lambda i:100 if i==15 else None,80,True)
    assert (r.reply_to_msg_id,r.top_msg_id)==(100,80)
    assert reply_for(m,lambda _:None,80,True).reply_to_msg_id==80
    assert stable_id(1,2,3)==stable_id(1,2,3)!=stable_id(1,2,4)

def test_result_ids():
    r=NS(updates=[T.UpdateMessageID(id=8,random_id=9)])
    assert result_ids(r)=={9:8}

def test_profile_dpapi(tmp_path):
    p=Profiles(tmp_path)
    p.save("A",dict(DEFAULTS,api_hash="a"*32))
    assert "a"*32 not in p.path.read_text(encoding="utf-8")
    assert p.load("A")["api_hash"]=="a"*32
    p.export("A",p.load("A"),tmp_path/"export.json")
    assert "a"*32 not in (tmp_path/"export.json").read_text(encoding="utf-8")

def test_cancel_control():
    async def run():
        c=Control(); c.running.clear(); c.cancelled.set()
        with pytest.raises(Cancelled): await c.check()
    asyncio.run(run())

def test_copy_checkpoint_without_network(tmp_path):
    from datetime import datetime, timezone
    class Client:
        calls=0
        async def __call__(self,req):
            self.calls+=1
            return NS(updates=[T.UpdateMessageID(id=100,random_id=req.random_id[0])])
    client=Client()
    cl=Cloner(NS(client=client),dict(DEFAULTS,delay=0),lambda *_:None,Control())
    m=T.Message(id=10,peer_id=T.PeerChannel(1),date=datetime.now(timezone.utc),message="Olá")
    store=Checkpoint(tmp_path/"copy.sqlite")
    async def run():
        await cl.send([m],"source","destination",1,store,1,2)
        await cl.send([m],"source","destination",1,store,1,2)
    asyncio.run(run())
    assert client.calls==1
    assert store.mapped(1,2,10)==100
    store.close()

def test_short_result():
    r=T.UpdateShortSentMessage(id=8,pts=1,pts_count=1,date=None)
    assert result_ids(r,[12])=={12:8}
