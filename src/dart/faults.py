"""Loopback TCP disconnect proxy for development; not packet-level netem."""
import asyncio
import math
import time


def normalize_intervals(intervals):
    merged = []
    for pair in sorted(intervals):
        if (len(pair) != 2 or any(type(x) not in (int, float) or not math.isfinite(x) for x in pair)
                or not 0 <= pair[0] < pair[1]):
            raise ValueError("Outages must be finite nonnegative [start, end] intervals")
        if merged and pair[0] <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], pair[1])
        else:
            merged.append(list(pair))
    return merged


class DisconnectProxy:
    def __init__(self, host, port, intervals, connect_timeout=1):
        self.host, self.port = host, port
        self.intervals = normalize_intervals(intervals)
        self.connect_timeout = connect_timeout
        self.origin = None
        self.server = None
        self.scheduler = None
        self.tasks, self.writers = set(), set()
        self.events = []

    def down(self):
        if self.origin is None:
            return False
        now = time.perf_counter() - self.origin
        return any(a <= now < b for a, b in self.intervals)

    async def start(self):
        self.server = await asyncio.start_server(self.handle, "127.0.0.1", 0)
        return self.server.sockets[0].getsockname()[1]

    def arm(self, origin):
        self.origin = origin
        self.scheduler = asyncio.create_task(self.schedule())

    async def schedule(self):
        for begin, end in self.intervals:
            for offset, unavailable in ((begin, True), (end, False)):
                await asyncio.sleep(max(0, self.origin + offset - time.perf_counter()))
                self.events.append({"scheduled_offset": offset, "actual_offset": time.perf_counter() - self.origin,
                                    "unavailable": unavailable})
                if unavailable:
                    for writer in list(self.writers):
                        writer.transport.abort()

    async def handle(self, reader, writer):
        task = asyncio.current_task()
        self.tasks.add(task)
        self.writers.add(writer)
        upstream = None
        pumps = []
        try:
            if self.down():
                return
            upstream_reader, upstream = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port), self.connect_timeout)
            self.writers.add(upstream)
            if self.down():
                return

            async def pump(source, destination):
                while data := await source.read(65536):
                    if self.down():
                        return
                    destination.write(data)
                    await destination.drain()

            pumps = [asyncio.create_task(pump(reader, upstream)),
                     asyncio.create_task(pump(upstream_reader, writer))]
            await asyncio.wait(pumps, return_when=asyncio.FIRST_COMPLETED)
        except (OSError, asyncio.TimeoutError):
            pass
        finally:
            for pump_task in pumps:
                pump_task.cancel()
            await asyncio.gather(*pumps, return_exceptions=True)
            for stream in (writer, upstream):
                if stream:
                    self.writers.discard(stream)
                    stream.close()
                    try:
                        await stream.wait_closed()
                    except OSError:
                        pass
            self.tasks.discard(task)

    async def close(self):
        if self.server:
            self.server.close()
            await self.server.wait_closed()
        if self.scheduler:
            self.scheduler.cancel()
            await asyncio.gather(self.scheduler, return_exceptions=True)
        tasks = list(self.tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
