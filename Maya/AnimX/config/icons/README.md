# AnimX Shelf Icons

This directory should contain icon images for the AnimX shelf buttons.

## Recommended Icons

- `animX_icon_reload.png` - For the Reload button
- `animX_icon_transfer_anim.png` - For the Transfer Animation button
- `animX_icon_transfer_attrs.png` - For the Transfer Attributes button

## Icon Specifications

- Format: PNG with transparency
- Recommended size: 64x64 pixels
- Background: Transparent or matching shelf theme

## Usage

Once icons are added, update `config/shelves/shelf_AnimX.mel` to reference them:

```mel
-image "path/to/animX_icon_reload.png"
-image1 "path/to/animX_icon_reload.png"
```

For now, the shelf uses Maya's default `commandButton.png` icons.

