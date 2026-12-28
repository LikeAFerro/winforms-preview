# winforms-preview

A single-file Python script that draws previews of WinForms forms from `*.Designer.cs` files. Read [docs/DESIGN.md](docs/DESIGN.md) before changing the parser, the drawing code or the way files are read and written.

## Commands

```sh
python3 winforms_preview.py examples   # regenerate the example image
```

There is no test suite. After a change, run the command above and look at `examples/PlantCare/1_MainForm.png`, which is also shown in the README. If the change should not affect the output, the image should not change either (fonts differ between machines).

## Rules

- Treat projects as untrusted input: keep the `MAX_*` limits, `IMAGE_FORMATS` and `save_png` behavior.
- Support both the classic and the .NET 6+ designer styles.
- Keep Pillow as the only required dependency.
- Examples must be invented: no real student code, names or screenshots.
- Output, code and documentation are in English.
- When behavior changes, update the README, including its Limitations section. Update `docs/DESIGN.md` only when a design decision changes.
- Releases are tagged `vX.Y.Z` with a matching GitHub release.
