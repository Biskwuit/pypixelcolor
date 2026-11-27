# iPixel Color for Home Assistant

Control an iPixel Color LED matrix over Bluetooth LE using `pypixelcolor` 0.5.0. Each device exposes a dimmable light for power and global brightness. Automations can also send colored text and set individual pixels.

## Install

- **HACS:** Publish this folder as a GitHub repository, then add its URL to HACS → Custom repositories as an **Integration**. Download **iPixel Color** and restart Home Assistant.
- **Manual:** Copy `custom_components/ipixel_color` into your Home Assistant configuration's `custom_components` directory, then restart.

Go to **Settings → Devices & services → Add integration → iPixel Color** and enter your matrix's Bluetooth MAC address. Keep the matrix powered and close the phone app while setting it up. You can find the address with a BLE scanner; the library also provides `python -m pypixelcolor scan`.

A local BLE adapter accessible to the Home Assistant process is required. This direct Bleak implementation does not support ESPHome Bluetooth proxies. With Docker on Linux, expose the host BlueZ D-Bus socket. Power and brightness are last-commanded values, not read back from the matrix; changes made by the phone app are not reflected. The light's brightness slider controls the existing content, not its RGB color.

## Automation examples

Replace the example entity ID with yours. Turn the matrix on before sending content if it is off.

```yaml
action: ipixel_color.send_text
target:
  entity_id: light.ipixel_color
data:
  text: "Doorbell!"
  color: "00ccff"
```

```yaml
action: ipixel_color.set_pixel
target:
  entity_id: light.ipixel_color
data:
  x: 0
  y: 0
  color: "ff0000"
```

Pixel coordinates must fit your panel. Firmware support can vary by model.

### Display media artwork

```yaml
action: ipixel_color.send_media_cover
target:
  entity_id: light.my_matrix
data:
  media_player: media_player.living_room
  resize_method: crop
```

Use `fit` for black padding instead of cropping. The player must expose artwork
through Home Assistant. This is a one-shot action; trigger it again on track
changes if you want the picture to follow playback. Turn the matrix light on
first if needed.

The first action opens the Bluetooth connection and subsequent actions reuse it.
A dropped connection is reopened on demand; a transport failure during an action
gets one retry. After a matrix or Home Assistant restart, the next action connects
again. Home Assistant restores its last assumed light state, but does not replay
old display content or automatically power the panel back on. Reloading the
integration or stopping Home Assistant closes the connection.
