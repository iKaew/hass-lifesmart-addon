"""Use the real HA registries for Local Hub upgrade regressions."""

import asyncio
from types import MappingProxyType
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import bootstrap, loader
from homeassistant.config_entries import ConfigEntries, ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
    label_registry as lr,
)
from homeassistant.helpers.target import (
    TargetSelection,
    async_extract_referenced_entity_ids,
)

from custom_components.lifesmart.const import (
    CONF_CONNECTION_TYPE,
    CONNECTION_TYPE_LOCAL,
    DOMAIN,
)
from custom_components.lifesmart.registry_migration import LocalRegistryMigration

ENDPOINT = (DOMAIN, "HUB2:PLUG")
HUB = (DOMAIN, "HUB2")


async def setup_registries(path):
    """Start the registries without setting up network integrations."""
    hass = HomeAssistant(str(path))
    loader.async_setup(hass)
    hass.config_entries = ConfigEntries(hass, {})
    assert await bootstrap.async_load_base_functionality(hass)
    return hass


async def add_config(hass, hub, connection=CONNECTION_TYPE_LOCAL):
    entry = ConfigEntry(
        domain=DOMAIN,
        title=hub,
        unique_id=f"{connection}-{hub}",
        data={CONF_CONNECTION_TYPE: connection},
        options={},
        discovery_keys=MappingProxyType({}),
        subentries_data=None,
        source="user",
        version=1,
        minor_version=1,
    )
    with patch.object(ConfigEntries, "async_setup", AsyncMock(return_value=True)):
        await hass.config_entries.async_add(entry)
    return entry


def make_device(registry, entry, identifier, connections=None):
    return registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={identifier},
        connections=connections,
        name="LifeSmart device",
    )


@pytest.mark.parametrize("owner_first", [False, True])
def test_synced_endpoint_preserves_registry_and_existing_targets(tmp_path, owner_first):
    async def run():
        hass = await setup_registries(tmp_path)
        try:
            if owner_first:
                owner = await add_config(hass, "HUB2")
                source = await add_config(hass, "HUB1")
            else:
                source = await add_config(hass, "HUB1")
                owner = await add_config(hass, "HUB2")
            registry, entities = dr.async_get(hass), er.async_get(hass)
            hub = make_device(registry, source, HUB)
            endpoint = make_device(registry, source, ENDPOINT)
            unrelated = make_device(registry, source, (DOMAIN, "HUB1:PLUG"))
            area = ar.async_get(hass).async_create("Keep area")
            label = lr.async_get(hass).async_create("Keep label")
            registry.async_update_device(
                endpoint.id,
                name_by_user="Keep name",
                area_id=area.id,
                labels={label.label_id},
                via_device_id=hub.id,
            )
            entity = entities.async_get_or_create(
                "switch",
                DOMAIN,
                "hub2_plug",
                config_entry=source,
                device_id=endpoint.id,
            )
            disabled = entities.async_get_or_create(
                "sensor",
                DOMAIN,
                "hub2_disabled",
                config_entry=source,
                device_id=endpoint.id,
                disabled_by=er.RegistryEntryDisabler.USER,
            )

            for _ in range(2):
                migration = LocalRegistryMigration(hass, registry, owner)
                migration.move([(HUB, None)])
                migration.move([(ENDPOINT, (DOMAIN, "HUB2", "PLUG"))], hub.id)
                migration.report_conflicts()
                assert not migration.conflicts

            moved = registry.async_get(endpoint.id)
            assert moved.via_device_id == hub.id
            assert moved.name_by_user == "Keep name"
            assert moved.area_id == area.id
            assert moved.labels == {label.label_id}
            assert {
                d.id
                for d in dr.async_entries_for_config_entry(registry, owner.entry_id)
            } == {hub.id, endpoint.id}
            assert {
                d.id
                for d in dr.async_entries_for_config_entry(registry, source.entry_id)
            } == {unrelated.id}
            for original in (entity, disabled):
                converted = entities.async_get(original.entity_id)
                assert converted.id == original.id
                assert converted.config_entry_id == owner.entry_id
                assert converted.device_id == original.device_id
                assert converted.disabled_by == original.disabled_by
            for target in ({"entity_id": entity.entity_id}, {"device_id": endpoint.id}):
                # Use the same Core target resolver as a service action.
                selection = async_extract_referenced_entity_ids(
                    hass, TargetSelection(target)
                )
                assert (selection.referenced | selection.indirectly_referenced) == {
                    entity.entity_id
                }
        finally:
            await hass.async_stop(force=True)

    asyncio.run(run())


@pytest.mark.parametrize("collision", ["identifier", "connection"])
def test_collision_never_deletes_device_or_reparents_disabled_entity(
    tmp_path, collision
):
    if not hasattr(dr.DeviceEntry, "config_entry_id"):
        pytest.skip("Core before 2026.8 globally deduplicates devices")

    async def run():
        hass = await setup_registries(tmp_path)
        try:
            source = await add_config(hass, "HUB1")
            owner = await add_config(hass, "HUB2")
            registry, entities = dr.async_get(hass), er.async_get(hass)
            mac = {(dr.CONNECTION_NETWORK_MAC, "00:11:22:33:44:55")}
            first = make_device(registry, source, ENDPOINT, mac)
            second = make_device(
                registry,
                owner,
                ENDPOINT if collision == "identifier" else (DOMAIN, "OTHER"),
                mac,
            )
            disabled = entities.async_get_or_create(
                "switch",
                DOMAIN,
                "hub2_plug",
                config_entry=source,
                device_id=first.id,
                disabled_by=er.RegistryEntryDisabler.USER,
            )
            migration = LocalRegistryMigration(hass, registry, owner)
            migration.move([(ENDPOINT, None)])
            migration.report_conflicts()

            assert migration.conflicts == {ENDPOINT}
            assert registry.async_get(first.id).config_entry_id == source.entry_id
            assert registry.async_get(second.id).config_entry_id == owner.entry_id
            after = entities.async_get(disabled.entity_id)
            assert after.id == disabled.id
            assert after.device_id == first.id
            assert after.config_entry_id == source.entry_id
            assert after.disabled_by == disabled.disabled_by
            issue = ir.async_get(hass).async_get_issue(
                DOMAIN, f"local_registry_migration_{owner.entry_id}"
            )
            assert issue.translation_placeholders["count"] == "1"
        finally:
            await hass.async_stop(force=True)

    asyncio.run(run())


def test_local_migration_leaves_cloud_registry_alone(tmp_path):
    async def run():
        hass = await setup_registries(tmp_path)
        try:
            await add_config(hass, "HUB1")
            owner = await add_config(hass, "HUB2")
            cloud = await add_config(hass, "CLOUD", "cloud")
            registry = dr.async_get(hass)
            device = make_device(registry, cloud, ENDPOINT)
            migration = LocalRegistryMigration(hass, registry, owner)
            migration.move([(ENDPOINT, None)])
            assert not migration.conflicts
            assert not dr.async_entries_for_config_entry(registry, owner.entry_id)
            assert registry.async_get(device.id) is device
        finally:
            await hass.async_stop(force=True)

    asyncio.run(run())
