"""Preserve existing HA identities when a synced Local device changes owner."""

from collections.abc import Iterable
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)

from .const import CONF_CONNECTION_TYPE, CONNECTION_TYPE_LOCAL, DOMAIN

_LOGGER = logging.getLogger(__name__)


class LocalRegistryMigration:
    """Move only unambiguous records linked to an authenticated hub's inventory."""

    def __init__(
        self, hass: HomeAssistant, registry: dr.DeviceRegistry, entry: ConfigEntry
    ) -> None:
        self.hass = hass
        self.registry = registry
        self.entry_id = entry.entry_id
        self.sources = {
            other.entry_id
            for other in hass.config_entries.async_entries(DOMAIN)
            if other.entry_id != entry.entry_id
            and (other.unique_id or "").startswith("local-")
            and other.options.get(
                CONF_CONNECTION_TYPE, other.data.get(CONF_CONNECTION_TYPE)
            )
            == CONNECTION_TYPE_LOCAL
        }
        self.conflicts: set[tuple[str, ...]] = set()

    def move(
        self,
        discoveries: Iterable[tuple[tuple[str, ...], tuple[str, ...] | None]],
        via_device_id: str | None = None,
    ) -> None:
        """Move matches in place, recognizing the old three-part endpoint IDs."""
        if not self.sources:
            return
        records = {
            device.id: device
            for entry_id in self.sources | {self.entry_id}
            for device in dr.async_entries_for_config_entry(self.registry, entry_id)
        }
        index: dict[tuple[str, ...], set[str]] = {}
        for device in records.values():
            for identifier in device.identifiers:
                index.setdefault(identifier, set()).add(device.id)
        for identifier, legacy_id in discoveries:
            matches = index.get(identifier, set())
            if legacy_id is not None:
                matches = matches | index.get(legacy_id, set())
            if not matches:
                continue
            if len(matches) != 1:
                # Either ID could be referenced by an automation. Don't choose or delete.
                self.conflicts.add(identifier)
                continue
            device = records[next(iter(matches))]
            if not self._move_one(device, {identifier, legacy_id}, via_device_id):
                self.conflicts.add(identifier)

    def _move_one(
        self,
        device: dr.DeviceEntry,
        allowed_identifiers: set[tuple[str, ...] | None],
        via_device_id: str | None,
    ) -> bool:
        modern_id = getattr(device, "config_entry_id", None)
        current = {modern_id} if modern_id is not None else device.config_entries
        sources = current & self.sources
        if not sources:
            return True
        if (
            current - (sources | {self.entry_id})
            or device.identifiers - allowed_identifiers
        ):
            return False

        entities = er.async_get(self.hass)
        foreign = [
            entity
            for entity in er.async_entries_for_device(
                entities, device.id, include_disabled_entities=True
            )
            if entity.config_entry_id in sources
        ]
        if any(
            entity.platform != DOMAIN or entity.config_subentry_id for entity in foreign
        ):
            return False

        moved = []
        added = False
        removed = []
        try:
            if modern_id is None and self.entry_id not in current:
                self.registry.async_update_device(
                    device.id, add_config_entry_id=self.entry_id
                )
                added = True
            # On modern Core the device-move event synchronously removes entities
            # still attached to the old config entry. Move them first, including
            # hidden and disabled entries that the new platform may never load.
            for entity in foreign:
                entities.async_update_entity(
                    entity.entity_id, config_entry_id=self.entry_id
                )
                moved.append(entity)
            if modern_id is not None:
                self.registry.async_update_device(
                    device.id,
                    new_config_entry_id=self.entry_id,
                    via_device_id=via_device_id,
                )
            else:
                for source in sorted(sources):
                    self.registry.async_update_device(
                        device.id, remove_config_entry_id=source
                    )
                    removed.append(source)
                self.registry.async_update_device(
                    device.id, via_device_id=via_device_id
                )
        except HomeAssistantError, ValueError:
            for source in removed:
                self.registry.async_update_device(device.id, add_config_entry_id=source)
            for entity in reversed(moved):
                entities.async_update_entity(
                    entity.entity_id,
                    config_entry_id=entity.config_entry_id,
                    disabled_by=entity.disabled_by,
                )
            if added:
                self.registry.async_update_device(
                    device.id, remove_config_entry_id=self.entry_id
                )
            return False
        return True

    def report_conflicts(self) -> None:
        """Leave ambiguous registry records intact and surface manual review."""
        if not self.sources:
            return
        issue_id = f"local_registry_migration_{self.entry_id}"
        if self.conflicts:
            _LOGGER.warning(
                "LifeSmart left %d ambiguous Local device registry match(es) for review",
                len(self.conflicts),
            )
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                config_entry_id=self.entry_id,
                severity=ir.IssueSeverity.WARNING,
                is_fixable=False,
                translation_key="local_registry_migration",
                translation_placeholders={"count": str(len(self.conflicts))},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
