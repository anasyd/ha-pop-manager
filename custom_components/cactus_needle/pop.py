"""Run the Needle protocol directly over a pinned, restricted SSH session."""
import asyncio
import json
import struct
import time
from pathlib import Path

import asyncssh
from .tools import TOOLS




def credentials(folder):
    key = asyncssh.read_private_key(folder / "worker")
    alias, algorithm, value = (folder / "known_hosts").read_text().strip().split()
    if alias != "pop-needle" or algorithm != "ssh-ed25519":
        raise ValueError("Wrong Pop host key")
    return key, asyncssh.import_public_key(f"{algorithm} {value}")


class Pop:
    def __init__(self, hass, mac):
        self.mac = mac
        self.hass = hass
        self.lock = asyncio.Lock()
        self.conn = self.process = None
        self.host = None

    def close(self):
        if self.conn:
            self.conn.close()
        self.conn = self.process = None

    async def connect(self, host):
        key, server = await self.hass.async_add_executor_job(
            credentials, Path(self.hass.config.path(".pop_voice"))
        )
        return await asyncssh.connect(
            host, username="root", client_keys=[key], known_hosts=([server], [], []),
            agent_path=None, config=None, connect_timeout=6, keepalive_interval=20,
            keepalive_count_max=2, server_host_key_algs=["ssh-ed25519"],
        )

    async def action(self, action, model):
        entry = self.hass.config_entries.async_entry_for_domain_unique_id("esphome", self.mac)
        if not entry:
            raise RuntimeError("Pair the Pop through ESPHome first.")
        host = entry.data["host"]
        if action == "status" and model == "all":
            command = "status"
        elif model in ("needle","whistle") and action in ("restart","install","update","rollback"):
            command = "status" if action == "restart" else f"{action} {model}"
        else:
            raise ValueError("Unknown model action")
        async with self.lock:
            async with await self.connect(host) as link:
                response = await link.run(command, check=True, timeout=45)
                result = json.loads(response.stdout)
                if not isinstance(result,dict) or not all(
                    isinstance(result.get("models",{}).get(name),dict)
                    for name in ("needle","whistle")
                ):
                    raise ValueError("Incompatible Pop Manager worker")
            if action == "status":
                return result
            if model == "needle":
                self.close()
                try:
                    async with asyncio.timeout(20):
                        await self.open(host)
                except BaseException:
                    self.close()
                    raise
                return {"message":"Needle worker ready."}
            return {"message":"Whistle loads fresh on the next request."}

    async def open(self, host):
        self.conn = await self.connect(host)
        self.host = host
        self.process = await self.conn.create_process("needle", encoding=None)
        if await self.process.stdout.readline() != b"READY\n":
            raise OSError("Needle worker not ready")

    async def infer(self, text, tools=TOOLS):
        fields = [time.strftime("date: %Y-%m-%d %a %H:%M").encode(),
                  json.dumps(tools, ensure_ascii=False).encode(), text.encode()]
        if any(not x or len(x)>n or b"\0" in x for x,n in zip(fields,(128,32768,8192))):
            raise ValueError("Invalid request")
        async with self.lock:
            for attempt in range(2):
                try:
                    async with asyncio.timeout(22):
                        entry = self.hass.config_entries.async_entry_for_domain_unique_id("esphome", self.mac)
                        if not entry:
                            raise RuntimeError("Echo Pop is not paired")
                        host = entry.data["host"]
                        if not self.conn or self.conn.is_closed() or self.host != host:
                            self.close()
                            await self.open(host)
                        start = time.monotonic()
                        p = self.process
                        p.stdin.write(b"".join(struct.pack("<I",len(x))+x for x in fields))
                        await p.stdin.drain()
                        size, = struct.unpack("<I",await p.stdout.readexactly(4))
                        if not 0 < size < 65536:
                            raise ValueError("Invalid worker response")
                        response = json.loads(await p.stdout.readexactly(size))
                        self.hass.data.setdefault("pop_manager_timings", {})["needle"] = round((time.monotonic()-start)*1000)
                        return response
                except (asyncssh.Error, EOFError, OSError, ValueError):
                    self.close()
                    if attempt:
                        raise
                except BaseException:
                    self.close()
                    raise

    async def select(self, query, choices):
        ids = [c["id"] for c in choices]
        if not 1 <= len(ids) <= 8:
            return {}
        tool = {"name":"select_media_result",
                "description":"Choose the single best matching Music Assistant item from this candidate list: "+json.dumps(choices, ensure_ascii=False),
                "parameters":{"type":"object","properties":{"candidate_id":{"type":"string","enum":ids}},"required":["candidate_id"]}}
        result = await self.infer("The user asked for: "+query+". Choose the closest matching result by title and artist. Use the listed candidate ID exactly.", [tool])
        call = (result.get("function_calls") or [{}])[0]
        ident = call.get("arguments",{}).get("candidate_id")
        return {"candidate_id":ident if call.get("name")=="select_media_result" and ident in ids else None}
