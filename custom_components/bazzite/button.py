import asyncio
from dataclasses import dataclass

import aiohttp

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_HOST, CONF_PORT, DOMAIN
from .coordinator import BazziteCoordinator


@dataclass(frozen=True)
class PowerButton:
    key: str
    name: str
    command: str
    icon: str


POWER_BUTTONS = (
    PowerButton("sleep", "Sleep", "sleep", "mdi:power-sleep"),
    PowerButton("shutdown", "Shut Down", "shutdown", "mdi:power"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Bazzite power buttons."""

    coordinator = hass.data[DOMAIN][entry.entry_id]

    async_add_entities(
        BazzitePowerButton(coordinator, button)
        for button in POWER_BUTTONS
    )


class BazzitePowerButton(ButtonEntity):
    """Send a power command (sleep, shut down) to the Bazzite PC."""

    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: BazziteCoordinator,
        button: PowerButton,
    ) -> None:
        """Initialize the button."""

        self.coordinator = coordinator
        self._command = button.command

        self._attr_name = button.name
        self._attr_icon = button.icon

        self._attr_unique_id = (
            f"{coordinator.entry.entry_id}_{button.key}"
        )

        self._attr_device_info = DeviceInfo(
            identifiers={
                (DOMAIN, coordinator.entry.entry_id)
            },
            name=coordinator.entry.data.get(
                "device_name",
                "Bazzite PC",
            ),
            manufacturer="Bazzite",
            model="Bazzite Gaming PC",
        )

    async def async_added_to_hass(self) -> None:
        """Follow the PC's online state."""

        self.coordinator.async_add_listener(
            self.async_write_ha_state
        )

    async def async_will_remove_from_hass(self) -> None:
        """Remove the coordinator listener."""

        self.coordinator.async_remove_listener(
            self.async_write_ha_state
        )

    @property
    def available(self) -> bool:
        """Only pressable while the PC is up."""

        return self.coordinator.is_up

    async def async_press(self) -> None:
        """Send the command to the Bazzite server."""

        session = async_get_clientsession(self.hass)

        data = self.coordinator.entry.data
        url = f"http://{data[CONF_HOST]}:{data[CONF_PORT]}/command"

        try:
            async with session.post(
                url,
                json={"command": self._command},
                timeout=aiohttp.ClientTimeout(total=5),
            ) as response:
                if response.status == 200:
                    return

                try:
                    body = await response.json(content_type=None)
                    error = body.get("error")
                except (aiohttp.ContentTypeError, ValueError, AttributeError):
                    error = None

                raise HomeAssistantError(
                    error
                    or f"Bazzite refused '{self._command}' "
                    f"(HTTP {response.status})"
                )

        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise HomeAssistantError(
                f"Could not reach Bazzite to {self._command}: {err}"
            ) from err
