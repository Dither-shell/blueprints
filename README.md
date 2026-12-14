# Arctic Blueprints

Shareable desktop looks for [Arctic](https://github.com/Dither-shell/Arctic-shell).
A blueprint is the whole visible desktop: Canvas widgets and stickers, the
wallpaper (image or video) and the look settings (dock, sidebar, topbar,
frame, notch). It fits any resolution. It never contains personal data or
code: only JSON, images and video, checked by CI and signed.

Browse and apply blueprints from Arctic's Blueprints page. To share yours,
use **Share** there (or `arctic blueprint submit`): it opens a pull request
here with everything filled in. A maintainer reviews it, CI validates it,
and once merged it appears in everyone's Blueprints page.

## Layout

```
blueprints/<id>/
  blueprint.json   name, description, tags, schema, minArctic, ref resolution
  layout.json      Canvas widgets ({ schema, ref, widgets })
  look.json        look settings (allow-listed)
  wallpaper.*      jpg, png, webp, mp4 or webm
  stickers/*.png
  preview.png
```

The format, validator rules and security model are specified in
`docs/spec.md` (to be written).
