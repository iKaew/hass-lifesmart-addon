[![GitHub Release](https://img.shields.io/github/v/release/ikaew/hass-lifesmart-addon?logo=homeassistantcommunitystore)](https://github.com/ikaew/hass-lifesmart-addon/releases/latest)
![Tests](https://img.shields.io/github/actions/workflow/status/ikaew/hass-lifesmart-addon/tests.yml?label=tests)
![HACS Validation](https://img.shields.io/github/actions/workflow/status/ikaew/hass-lifesmart-addon/hacs.yaml?label=HACS)
![Hassfest](https://img.shields.io/github/actions/workflow/status/ikaew/hass-lifesmart-addon/hass.yml?label=hassfest)
[![FOSSA Status](https://app.fossa.com/api/projects/git%2Bgithub.com%2FiKaew%2Fhass-lifesmart-addon.svg?type=shield)](https://app.fossa.com/projects/git%2Bgithub.com%2FiKaew%2Fhass-lifesmart-addon?ref=badge_shield)
[![codecov](https://codecov.io/github/iKaew/hass-lifesmart-addon/graph/badge.svg?token=RBLBCNEPI2)](https://codecov.io/github/iKaew/hass-lifesmart-addon)

# LifeSmart for Home Assistant <img src="https://github.com/user-attachments/assets/7a41b98e-08a7-4a5a-9f43-8038c4b95a4c" width="40" height="40" alt="LifeSmart" /> 


Home Assistant integration for LifeSmart devices with a choice of direct local hub communication or the LifeSmart Open Platform cloud API.

## Local or cloud?

| Feature | Local | Cloud |
| --- | --- | --- |
| Internet required | No; Home Assistant must reach the hub on your LAN | Yes |
| API Key required | No | Yes |
| Device control and live status updates | Yes, for supported devices | Yes, for supported devices |
| LifeSmart scenes | Scenes stored on the connected hub | Scenes available through your account |
| Multiple hubs | Add each hub separately | Access hubs through one account |
| Send saved infrared commands | Experimental | Yes |
| Online infrared profiles and profile-based A/C control | No | Yes |
| Hub status and information | Connection status and IP address | Status and additional hub details |
| Restart hub from Home Assistant | No | Yes |

Device and scene availability depends on what your hub or LifeSmart account exposes.

## Prerequisites

For a local connection, Home Assistant must be able to reach the LifeSmart hub on your LAN. The setup flow automatically searches the local network and still allows manual entry if broadcast discovery is unavailable. Have the TCP port (normally `8888`) and local password ready. The local username is `admin`, and the default local password is `admin`.

For a cloud connection:

1. Confirm your LifeSmart account email/user ID and country/region in the LifeSmart mobile app account/profile screen. See the screenshot below.
1. Create an application in the [LifeSmart Open Platform](https://www.ilifesmart.com/open/login) to obtain an `app key` and `app token`.
1. Use the same LifeSmart account that you use in the mobile app. You will enter its email/user ID and password during Home Assistant setup.

The LifeSmart Open Platform page may open in Chinese; use the language menu in the top-right corner if needed.

Important: LifeSmart Open Platform applications usually do not return door lock devices by default. Contact LifeSmart and ask them to enable lock device access for your application if you need lock support.

## Installation

### HACS

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?category=integration&repository=hass-lifesmart-addon&owner=iKaew)

OR

1. Open Home Assistant.
1. Go to `HACS` -> `Integrations`.
1. Click `Explore & Download Repositories`.
1. Search for `LifeSmart`.
1. Select the LifeSmart integration and click `Download`.
1. Restart Home Assistant when HACS asks you to.

Installing from HACS lets Home Assistant notify you when a new version is available.

### Manual

Use manual installation only if you cannot use HACS.

1. Copy the `custom_components/lifesmart` directory to `config/custom_components/` in Home Assistant.
1. Restart Home Assistant.

## Setup

1. Go to `Settings` → `Devices & Services`.
1. Click `Add Integration`.
1. Search for `LifeSmart` and select it.
1. Choose **Local connection** or **Cloud connection**.
1. For a local connection, select an automatically discovered hub or enter:
   - **Hub IP Address**: A static/reserved LAN address for the LifeSmart hub when automatic discovery is unavailable
   - **Hub Port**: `8888` unless your hub uses another port
   - **Local Password**: Defaults to `admin`
1. For a cloud connection, enter your LifeSmart Platform credentials:
   - **App Key**: From your LifeSmart Open Platform application
   - **App Token**: From your LifeSmart Open Platform application  
   - **Email/User ID**: Your LifeSmart account email address or user ID (see below)
   - **User Password**: Your LifeSmart account password
   - **LifeSmart Account Country/Region**: Select the country or region shown in the LifeSmart mobile app account/profile screen (see below)
1. Click `Submit` and wait for device discovery.

The integration automatically discovers and creates entities for the devices returned by the selected connection. Scenes stored on the connected hub are available in local mode. LifeSmart's online IR profile catalog requires cloud mode.

### Upgrading installations with multiple Local Hubs

On upgrade, a device previously registered under the wrong Local Hub moves to its owning hub when Home Assistant can identify a single registry record. Its device ID, entity IDs, and user metadata stay in place. Back up Home Assistant before upgrading if your installation was affected.

If Home Assistant shows a LifeSmart warning in **Settings → System → Repairs**, the integration could not safely migrate one or more records. This can happen if an earlier build already created a second device record. Both records are kept because existing automations may point to either ID. Verify device-targeted automations and check device names, labels, and areas before removing any unused record. Do not remove and re-add a hub to clear the warning.

### Finding Your LifeSmart Email/User ID And Country/Region

Your email/user ID and account country/region are available in the LifeSmart mobile app account/profile area.

<img src="https://raw.githubusercontent.com/iKaew/hass-lifesmart-addon/master/docs/userid-on-mobile.png" alt="LifeSmart mobile app email/user ID and country/region screen" width="420">

### Battery percentages

For documented water-leak, environmental, door, motion and CUBE Clicker battery channels, raw
voltage counts are not interpreted as percentages. Without a valid `V.v`, the battery state is
unknown, even when OpenDev is not configured. See [battery values and missing
readings](./docs/battery-values.md).

Optional [OpenDev battery readings](./docs/opendev-battery.md) can supply the missing
percentage over the LAN. They require additional QR-mode configuration on the
Station and a matching model/token in the integration options. Upgrading this
integration does not enable OpenDev on the Station automatically.

## Supported Devices

Support is based on the attributes returned by the LifeSmart API. Some models create more than one Home Assistant entity.

Indicator settings (`bright` / `dark` and their numbered variants) appear under **Configuration**, with separate names for the on-state and off-state indicators. Numbered channels retain their number. Default switch names no longer display the gateway's `{$EPN}` device-name template prefix. Existing entity IDs and names customized in Home Assistant are preserved.

| Family | Models | Entities / support | Notes |
| ------ | ------ | ------------------ | ----- |
| Switches and relay outputs | `OD_WE_OT1`, `SL_MC_ND1`, `SL_MC_ND2`, `SL_MC_ND3`, `SL_OL`, `SL_OL_3C`, `SL_OL_DE`, `SL_OL_UK`, `SL_OL_UL`, `SL_OL_W`, `SL_P_SW`, `SL_S`, `SL_SF_IF1`, `SL_SF_IF2`, `SL_SF_IF3`, `SL_SF_RC`, `SL_SPWM`, `SL_SW_CP1`, `SL_SW_CP2`, `SL_SW_CP3`, `SL_SW_DM1`, `SL_SW_FE1`, `SL_SW_FE2`, `SL_SW_IF1`, `SL_SW_IF2`, `SL_SW_IF3`, `SL_SW_MJ1`, `SL_SW_MJ2`, `SL_SW_MJ3`, `SL_SW_ND1`, `SL_SW_ND2`, `SL_SW_ND3`, `SL_SW_NS1`, `SL_SW_NS2`, `SL_SW_NS3`, `SL_SW_RC`, `SL_SW_RC1`, `SL_SW_RC2`, `SL_SW_RC3`, `V_IND_S` | Switch entities for supported `L1-L3` / `P1-P3` outputs | `SL_SW_MJ1` and `SL_SW_MJ2` have been tested with real devices. |
| Smart Switch Air (BJ84) | `SL_SW_BJ84` | Switch entities for reported `P1-P8` channels, using their reported names | Four lighting circuits and eight configurable keys, not eight relay outputs. Model-specific API mapping observed on `SL_SW_BJ84_V1`; see [product and support notes](./docs/bj84.md). |
| Lights | `SL_OL_W`, `SL_SW_IF1`, `SL_SW_IF2`, `SL_SW_IF3`, `SL_CT_RGBW`, `SL_LI_WW` | RGB/RGBW, brightness, and dimmer entities where attributes are reported | Light support depends on the device exposing the expected light attributes. |
| Smart plug | `SL_OE_DE`, `ZG#TS011F`, `ZG#TS0121` | Switch, energy, and power sensors | Switch entities are created from the reported `P1` or `O*` outputs. `ZG#TS011F` and `ZG#TS0121` expose cumulative energy in kWh through `EE1` when available. |
| Generic controllers | `SL_P`, `SL_JEMA` | `P2-P4` switch outputs, `P5-P7` binary inputs, `P1` diagnostic configuration sensor | `P1` is disabled by default because it exposes configuration bits. `SL_JEMA` also supports independent HA switch outputs `P8-P10`. |
| Covers and garage doors | `SL_DOOYA`, `SL_DOOYA_V2`, `SL_DOOYA_V3`, `SL_DOOYA_V4`, `SL_SW_WIN`, `SL_CN_IF`, `SL_CN_FE`, `SL_P_V2`, `SL_ETDOOR` | Cover entities | Position support is available on DOOYA variants. Other controllers generally support open/close/stop. See [CURTAIN_SUPPORT.md](./CURTAIN_SUPPORT.md). |
| Door locks | `SL_LK_LS`, `SL_LK_GTM`, `SL_LK_AG`, `SL_LK_SG`, `SL_LK_YL`, `SL_LK_TY`, `SL_LK_DJ` | Battery sensor, lock/alarm binary sensors, doorbell where reported, operation/history details where reported | `SL_LK_LS` has been tested with real devices. Supported attributes vary by lock model. |
| Motion and presence sensors | `SL_SC_MHW`, `SL_SC_BM`, `SL_SC_CM`, `SL_P_RM`, `SL_DF_MM` | Motion binary sensors; battery/temperature where reported | `SL_SC_CM` and `SL_P_RM` use model-specific attribute keys. |
| Door, guard, and vibration sensors | `SL_SC_G`, `SL_SC_BG`, `SL_DF_GG` | Door/opening, button/occupancy, vibration/tamper, battery, temperature where reported | `SL_SC_BG` supports `G`, `V`, `B`, and `AXS`. |
| Safety sensors | `SL_P_A`, `SL_SC_WA`, `SL_SC_CH`, `SL_SC_CP`, `SL_DF_SR`, `SL_ALM` | Smoke, water leak, gas, siren/alarm binary sensors; battery/sensor values where reported | Gas/noise/alarm devices expose both measurement and alarm attributes when available. |
| Smart cameras | `LSI_CAM_GOS1`, `LSI_CAM_EZ1`, `LSI_CAM_EZ2`, `SL_CAM` | Motion binary sensor, battery sensor, and camera status bit binary sensors where reported | `CFST` is exposed as external power, rotary PTZ, and rotating binary sensors. The LifeSmart docs list camera attributes only; no cloud stream/snapshot endpoint is documented for a Home Assistant camera entity. |
| Environmental sensors | `SL_SC_THL`, `SL_SC_BE`, `SL_SC_CQ`, `SL_SC_CA`, `SL_SC_CN` | Temperature, humidity, illuminance, battery, CO2, TVOC, noise, USB/voltage where reported | Attribute coverage follows the LifeSmart device attribute list. |
| CUBE Clicker / free button | `SL_SC_BB`, `SL_SC_BB_V2` | Battery sensor when `V` is reported; optional OpenDev percentage | Button events and automation triggers are not included. |
| Electricity meters | `ELIQ_EM`, `V_DLT_645_P`, `V_DLT645_P` | Power and/or energy sensors | DLT values are decoded from LifeSmart float values when needed. |
| 485 controller | `V_485_P` | Relay outputs plus Modbus-style sensors for power, energy, voltage, current, frequency, temperature, humidity, PM, gas, CO2, TVOC, sound, and smoke keys | Supports documented base keys and numbered variants such as `EE1`, `EP2`, `PM10`. |
| Air purifier | `OD_MFRESH_M8088` | Switch plus mode, temperature, humidity, PM2.5, filter life, and UV sensors | Mode sensor is an enum. |
| Nature series | `SL_NATURE` | Switch-board variants create `P1-P3` switches; thermostat variants create a climate entity; `P4` temperature is exposed when reported | Variant is detected from the reported attributes. |
| Native A/C panels | `V_AIR_P`, `V_SZJSXR_P`, `V_T8600_P`, `SL_CP_DN` | Climate entities | These use LifeSmart native `EpSet` control, not SPOT IR profiles. |
| SPOT and IR remotes | `SL_SPOT`, `MSL_IRCTL`, `OD_WE_IRCTL`, `SL_P_IR`, `SL_P_IR_V2` | Infrared emitter entities for Home Assistant IR device integrations; existing remote entities for IR command storage/sending; optional A/C climate entities; light entities only on SPOT models with light attributes | Raw and Pronto IR sending supports cloud connections and experimental local connections; LifeSmart A/C profile lookup remains cloud-only. Requires Home Assistant 2026.6 or newer. `SL_P_IR` and `SL_P_IR_V2` do not create light entities. `SL_P_IR_V2` exposes pairing-button `P2` as a binary sensor when reported. |

## LifeSmart Scenes

Scenes configured in the LifeSmart app are discovered automatically for each included hub and exposed as native Home Assistant `scene` entities. Activate one from a dashboard, script, or automation with `scene.turn_on`:

```yaml
action: scene.turn_on
target:
  entity_id: scene.movie_night
```

LifeSmart remains responsible for executing the scene actions. In local mode, executable scenes stored on the connected hub are discovered over the LAN and run without the cloud. Scene changes made in the LifeSmart app appear after reloading the LifeSmart integration. The legacy `lifesmart.scene_set` action remains available for automations that use raw hub and scene IDs.

## FAQ

<details>
<summary>Why can't I see my door lock?</summary>

LifeSmart door lock devices require additional LifeSmart Open Platform permissions before they are returned by the API. If your other LifeSmart devices appear but your door lock is missing, contact the LifeSmart team and ask them to enable the `DoorLock` / `DoorLockCtl` permissions for your Open Platform application.

You can email `service@ilifesmart.com` with your Open Platform application details. After LifeSmart approves the request, your app permission list on the ilifesmart website should include the additional lock permissions, and the integration should be able to discover your lock devices after setup or reload.

<img src="https://github.com/user-attachments/assets/9bf9345d-986c-4176-b730-0ec47dfbe8ca" alt="LifeSmart Open Platform lock permissions" width="482">

If the lock still does not appear after LifeSmart grants the permissions, collect a debug log so the issue can be checked.

</details>

<details>
<summary>How do I collect debug logs for LifeSmart?</summary>

1. Go to `Settings` -> `Devices & services` -> `Integrations`.
1. Find the LifeSmart integration.
1. Click the three-dot menu for the integration.
1. Select `Enable debug logging`.
1. Reproduce the issue, or reload the LifeSmart integration if the issue happens during setup or reload.
1. Go back to the same three-dot menu.
1. Select `Disable debug logging`.

</details>

## Screenshots

### Configuration Interface

The integration features a clean, user-friendly configuration interface with clear field labels and helpful descriptions:

<img src="https://raw.githubusercontent.com/iKaew/hass-lifesmart-addon/master/docs/lifesmart-options-menu.png" alt="LifeSmart integration options menu" width="400">
<img src="https://raw.githubusercontent.com/iKaew/hass-lifesmart-addon/master/docs/lifesmart-connection-settings.png" alt="LifeSmart connection settings form" width="500">

### Device Examples

<img src="https://raw.githubusercontent.com/iKaew/hass-lifesmart-addon/master/docs/lifesmart-devices.png" alt="LifeSmart device example" width="640">
<img src="https://raw.githubusercontent.com/iKaew/hass-lifesmart-addon/master/docs/example-image-5.png" alt="LifeSmart integration example overview" width="460">
<img src="https://raw.githubusercontent.com/iKaew/hass-lifesmart-addon/master/docs/example-image-6.png" alt="SPOT setup example" width="460">
<img src="https://raw.githubusercontent.com/iKaew/hass-lifesmart-addon/master/docs/example-image-7.png" alt="SPOT A/C setup example" width="460">

### SPOT A/C Setup

Easy step-by-step A/C remote configuration:

<img src="https://raw.githubusercontent.com/iKaew/hass-lifesmart-addon/master/docs/lifesmart-spot-device-selection.png" alt="SPOT device selection for A/C setup" width="400">
<img src="https://raw.githubusercontent.com/iKaew/hass-lifesmart-addon/master/docs/lifesmart-configured-ac-remotes.png" alt="Configured A/C remotes management" width="400">

- Uses LifeSmart cloud IR profiles for reliable A/C control
- Restores last Home Assistant state after reloads
- Supports power on/off, mode selection, temperature, and fan speed
- Does not show current room temperature (SPOT devices lack built-in sensors)

For detailed SPOT device information, see [SPOT_SUPPORT.md](./SPOT_SUPPORT.md)..

## Native A/C Control Panels

Native LifeSmart A/C control panels are discovered automatically as climate entities.

| Model  | Remark |
| ------ | ------ |
| V_AIR_P | Central air board |
| V_SZJSXR_P | Uses the V_AIR_P attribute specification |
| V_T8600_P | Uses the V_AIR_P attribute specification |
| SL_CP_DN | Thermostat |

Supported controls:
- Power on/off
- HVAC mode: Auto, Fan, Cool, Heat, Dry
- Target temperature
- Current temperature
- Fan speed: Low, Medium, High

These devices use the LifeSmart `EpSet` API directly, rather than SPOT IR profiles.

## Credits

This project combines and builds on work from:

- https://github.com/skyzhishui/custom_components by @skyzhishui
- https://github.com/Blankdlh/hass-lifesmart by @Blankdlh
- https://github.com/likso/hass-lifesmart by @likso


## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

[![FOSSA Status](https://app.fossa.com/api/projects/git%2Bgithub.com%2FiKaew%2Fhass-lifesmart-addon.svg?type=large)](https://app.fossa.com/projects/git%2Bgithub.com%2FiKaew%2Fhass-lifesmart-addon?ref=badge_large)
