-- OPPO Pad 4 Pro (OPD2409 / erhai) tablet defaults for Omarchy 4.6.1 (Hyprland)
-- Loaded from ~/.config/hypr/hyprland.lua after Omarchy defaults.

-- 3392x2400 internal panel at crisp 2x HiDPI scaling (1696x1200 logical).
-- External USB-C / DisplayPort monitors stay on Omarchy's automatic scaling.
hl.monitor({ output = "DSI-1", mode = "preferred", position = "auto", scale = 2 })

-- Bind touchscreen and stylus coordinates to the internal panel so rotation stays aligned.
hl.config({
  input = {
    touchdevice = {
      output = "DSI-1",
    },
    tablet = {
      output = "DSI-1",
    },
  },
})

-- Tablet hotkeys: toggle OSK and rotation lock.
o.bind("SUPER + SHIFT + K", "Toggle on-screen keyboard", "/usr/bin/erhai-osk-toggle")
o.bind("SUPER + SHIFT + R", "Toggle auto-rotation lock", "/usr/bin/erhai-autorotate-toggle")

-- Tablet background helpers: OSK auto-toggle on pogo keyboard + SensorProxy auto-rotation.
hl.on("hyprland.start", function()
  hl.exec_cmd("/usr/bin/erhai-pogo-osk-hyprland")
  hl.exec_cmd("/usr/bin/erhai-hypr-autorotate")
end)
