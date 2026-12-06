# Snip

A simple snipping tool for Ubuntu (Wayland) and Linux Mint (X11), like the one in Windows.

Pick an area of the screen, draw on it, then copy it or save it.

I built it with AI after Flameshot wouldn't save anything on my fresh Ubuntu install. Part of the [GazLabs](https://gazlabs.co.uk) blog post on tools I vibe coded instead of downloading.

## What it does

- Pick an area using the desktop's own screenshot selector (the desktop portal on Wayland, `gnome-screenshot` on X11)
- Pen, highlighter, arrow, box, text and eraser
- Ten pen colours, six highlighter colours, three pen sizes
- Copy to clipboard (Ctrl+C), save as PNG (Ctrl+S), print or save as PDF (Ctrl+P)
- Undo (Ctrl+Z), close with Esc
- Saves to `~/Pictures/Screenshots`

## Install

On Ubuntu or Linux Mint, in a terminal, from the folder you downloaded this to:

```
bash install.sh
```

Then search for **Snip** in your apps, or use the icon it puts on your desktop. To start it from the keyboard, add a custom shortcut in Settings, Keyboard, with the command `~/bin/snip-tool`.

## Why Wayland needs its own tool

On Wayland, apps can't grab the screen the old way. Snip asks the desktop for the screenshot through the XDG desktop portal instead, which is why it works where older tools don't. On X11 (Linux Mint) it uses `gnome-screenshot`, and copies with `xclip` so the image stays on the clipboard after Snip closes.

## Tested on

Ubuntu with Wayland (GNOME), and Linux Mint on X11. Other desktops may work but haven't been tested.

## Licence

MIT, see LICENSE.
