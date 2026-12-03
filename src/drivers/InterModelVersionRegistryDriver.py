from abc import ABC, abstractmethod

from src.dto.ModelVersionExistsDriverDTO import ModelVersionExistsDriverDTO
from src.dto.ModelVersionRegistrationDriverDTO import ModelVersionRegistrationDriverDTO


class InterModelVersionRegistryDriver(ABC):
    @abstractmethod
    def registerModelVersion(self, dto: ModelVersionRegistrationDriverDTO) -> None:
        """Reconcile the active configuration without changing accepted snapshots.

        A logical version may be updated after restart even if its name is reused.
        Simultaneously available workers with conflicting configurations must not
        silently replace one another; serialize reconciliation and reject conflicts
        until the previous availability is withdrawn or expires. Jobs already
        accepted retain their own snapshots and never resolve to different hashes.
        """
        ...

    @abstractmethod
    def findModelVersion(self, dto: ModelVersionExistsDriverDTO) -> ModelVersionRegistrationDriverDTO | None: ...

    @abstractmethod
    def findCompatibleWorker(
        self, versions: list[ModelVersionExistsDriverDTO]
    ) -> list[ModelVersionRegistrationDriverDTO] | None:
        """Find all requested active bindings on one live worker in one observation.

        Return matching active snapshots with the same worker_id and individually
        fresh DB-timed heartbeats, or None when no worker can run the combination.
        Reject empty or duplicate requests. Do not infer a compatible pair from
        separate latest-worker queries, which can select different processes.
        """
        ...

    @abstractmethod
    def heartbeatModelVersion(self, dto: ModelVersionRegistrationDriverDTO) -> None:
        """Refresh availability for the matching loaded configuration, using DB time."""
        ...
