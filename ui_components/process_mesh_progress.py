"""Forward CAD-worker surface blocks to the shared progressive renderer."""

import json
from types import SimpleNamespace

from PySide6.QtCore import QObject

from services.process_mesh_progress import PREFIX, read_process_mesh_block


class ProcessMeshReceiver(QObject):
    def __init__(self, app, process, directory, preview):
        super().__init__(process)
        self.app = app
        self.process = process
        self.directory = directory
        self.buffer = ""
        self.active = True
        self.generation_id = app._next_generation_id()
        app.chunked_generation.start(SimpleNamespace(generation_id=self.generation_id,
                                                    mode="Region Studio", preview=preview))
        process.readyReadStandardOutput.connect(self.read)

    def read(self):
        self.buffer += bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace")
        while "\n" in self.buffer:
            line, self.buffer = self.buffer.split("\n", 1)
            if not line.startswith(PREFIX) or not self.active:
                continue
            try:
                sequence = json.loads(line[len(PREFIX):])
            except ValueError:
                self.failed("Invalid CAD mesh block notification.")
                return
            self.app.submit_background(
                "region-mesh-block", lambda seq=sequence: read_process_mesh_block(self.directory, seq),
                self.receive, self.failed, latest=False, lane="region-mesh-block",
            )

    def receive(self, progress):
        if self.active:
            self.app.chunked_generation.receive_chunk(self.generation_id, progress)

    def failed(self, reason):
        if self.active:
            self.process.kill()
            self.finish()
            self.app.status.setText(f"CAD progressive generation failed: {reason}")

    def finish(self, model=None):
        if self.active:
            self.active = False
            self.app.chunked_generation.finish(model)
