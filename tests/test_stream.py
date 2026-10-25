import asyncio
import json

import websockets

from shineeye_hunter.stream import extract_domains, stream_domains


def test_extract_certificate_update():
    msg = json.dumps(
        {
            "message_type": "certificate_update",
            "data": {"leaf_cert": {"all_domains": ["inec-pvc.xyz", "www.inec-pvc.xyz"]}},
        }
    )
    assert extract_domains(msg) == ["inec-pvc.xyz", "www.inec-pvc.xyz"]


def test_extract_dns_entries():
    msg = json.dumps({"message_type": "dns_entries", "data": ["a.com", "b.com"]})
    assert extract_domains(msg) == ["a.com", "b.com"]


def test_extract_ignores_heartbeat_and_garbage():
    assert extract_domains(json.dumps({"message_type": "heartbeat"})) == []
    assert extract_domains("not json") == []
    assert extract_domains("[1, 2]") == []


def test_stream_from_local_server():
    messages = [
        {"message_type": "heartbeat"},
        {"message_type": "certificate_update", "data": {"leaf_cert": {"all_domains": ["one.com", "two.com"]}}},
        {"message_type": "certificate_update", "data": {"leaf_cert": {"all_domains": ["three.com"]}}},
    ]

    async def handler(ws):
        for m in messages:
            await ws.send(json.dumps(m))
        await ws.wait_closed()

    async def run():
        async with websockets.serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            got = []
            async for domain in stream_domains(f"ws://127.0.0.1:{port}"):
                got.append(domain)
                if len(got) == 3:
                    break
            return got

    assert asyncio.run(asyncio.wait_for(run(), 10)) == ["one.com", "two.com", "three.com"]
