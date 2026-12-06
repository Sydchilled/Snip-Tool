#!/usr/bin/env bash
# Installs Snip on Ubuntu (Wayland) and Linux Mint (X11). Run from this folder: bash install.sh
set -e
sudo apt install -y python3-gi gir1.2-gtk-3.0 python3-gi-cairo python3-cairo wl-clipboard xclip
if [ "${XDG_SESSION_TYPE:-}" != "wayland" ]; then sudo apt install -y gnome-screenshot; fi
mkdir -p "$HOME/bin" "$HOME/.local/share/applications"
if [ -f "$HOME/bin/snip-tool" ]; then cp "$HOME/bin/snip-tool" "$HOME/bin/snip-tool.bak"; fi
cp snip-tool.py "$HOME/bin/snip-tool"
chmod +x "$HOME/bin/snip-tool"
cat > "$HOME/.local/share/applications/snip.desktop" <<DEOF
[Desktop Entry]
Type=Application
Name=Snip
Comment=Screenshot and annotate
Exec=$HOME/bin/snip-tool
Icon=edit-cut
Terminal=false
Categories=Utility;Graphics;
DEOF
update-desktop-database "$HOME/.local/share/applications" || true
DESK="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
if [ -d "$DESK" ]; then
  cp "$HOME/.local/share/applications/snip.desktop" "$DESK/snip.desktop"
  chmod +x "$DESK/snip.desktop"
  gio set "$DESK/snip.desktop" metadata::trusted true 2>/dev/null || true
fi
echo "Installed. Snip is in the app menu and on the desktop."
