from typing import Protocol
from src.models import UniverseCompany, JobPosting


class JobSource(Protocol):
    name: str

    def fetch(self, company: UniverseCompany) -> list[JobPosting]:
        ...
