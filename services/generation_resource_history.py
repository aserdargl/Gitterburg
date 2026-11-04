"""Resource samples for the current or most recently completed generation."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ResourceSample:
    """One application-process measurement on the generation timeline."""

    elapsed: float
    memory_bytes: int | None
    cpu_cores: float


@dataclass
class GenerationResourceHistory:
    """Retain a run independently of the lifetime of its analysis window."""

    title: str = "No generation recorded"
    running: bool = False
    cpu_count: int = 1
    samples: list[ResourceSample] = field(default_factory=list)

    def start(self, title: str, cpu_count: int) -> None:
        """Replace the previous run when a new generation begins."""
        self.title = title
        self.cpu_count = cpu_count
        self.samples.clear()
        self.running = True

    def record(self, elapsed: float, memory_bytes: int | None, cpu_cores: float) -> None:
        """Append measurements only while a generation is active."""
        if self.running:
            self.samples.append(ResourceSample(elapsed, memory_bytes, cpu_cores))

    def finish(self) -> None:
        """Freeze the timeline on completion, cancellation, or failure."""
        self.running = False
