"""One supervised, read-only GPU session, started by the player's button."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from queue import Queue, Full
import subprocess
import tempfile
import threading

from package_paths import READER_ROOT, CACHE_ROOT, DOTNET
from visual_runtime.owned_process import OwnedJob
from .frame import SCHEMA

class Session:
    def __init__(self, *, spec="havoc"):
        schema = {"havoc": SCHEMA, "augmentation": "augmentation-visual/1",
                  "affliction": "affliction-visual/1", "destruction": "destruction-visual/1",
                  "vengeance": "vengeance-visual/1", "devastation": "flameshaper-visual/1"}[spec]
        binding = {spec + "Layout": schema}
        parent = CACHE_ROOT/spec
        parent.mkdir(parents=True,exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=parent)
        self.path = Path(self.temp.name)
        self.events = Queue(maxsize=32)
        self.closed = threading.Event()
        self.job = self.proc = self.worker = None
        try:
            ready = self.path/"ready.json"
            ready.write_text(json.dumps(dict(candidateRoot=str(READER_ROOT),humanReady=True,
                intervalMs=500,seconds=0,**binding,readyUTC=datetime.now(timezone.utc).isoformat())), "utf8")
            env = os.environ.copy()
            env.pop("DASH_OFFLINE_ORT_TRACE",None)
            env["DOTNET_CLI_TELEMETRY_OPTOUT"]="1"
            self.proc = subprocess.Popen([str(DOTNET),str(READER_ROOT/"bin/GpuDash.dll"),
                f"--{spec}-live",str(ready),"500","0"],cwd=str(READER_ROOT),env=env,
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                text=True,encoding="utf8",errors="replace",creationflags=subprocess.CREATE_NO_WINDOW)
            self.job = OwnedJob(self.proc)
            self.worker = threading.Thread(target=self._read,name=spec+" visual facts",daemon=True)
            self.worker.start()
            self.send("begin_recommendations")
        except BaseException:
            self.close()
            raise

    def _put(self, packet):
        while not self.closed.is_set():
            try:
                self.events.put(packet, timeout=.10)
                return
            except Full:
                continue

    def _read(self):
        last = ""
        try:
            for line in self.proc.stdout:
                if self.closed.is_set(): break
                try: row = json.loads(line)
                except ValueError:
                    if not last: last=line.strip()[:300]
                    continue
                if isinstance(row,dict) and row.get("kind")!="tick":
                    self._put(row)
        except (ValueError,OSError) as exc: last=str(exc)
        finally:
            self._put({"kind":"eof","reason":last})

    def send(self,command,**fields):
        self.proc.stdin.write(json.dumps(dict(command=command,**fields))+"\n")
        self.proc.stdin.flush()

    def close(self):
        if self.closed.is_set():return
        self.closed.set()
        try:
            if self.proc:
                try:
                    if self.proc.poll() is None: self.send("stop")
                except (ValueError,OSError): pass
                # TextIOWrapper can flush again on close after the game/reader exited.
                try: self.proc.stdin.close()
                except (ValueError,OSError): pass
                try: self.proc.wait(timeout=.45)
                except subprocess.TimeoutExpired:
                    if self.job: self.job.close()
                    else: self.proc.kill()
                    self.proc.wait(timeout=5)
                if self.worker: self.worker.join(timeout=1)
                self.proc.stdout.close()
        finally:
            if self.job: self.job.close()
            self.temp.cleanup()
