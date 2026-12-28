# winforms-preview

Draws approximate previews of WinForms forms from their `*.Designer.cs` files, without building or running the project. Handy for grading or documenting student work.

![Preview of the example form, with its table of controls](examples/PlantCare/1_MainForm.png)

*Generated from the made-up project in [`examples/PlantCare`](examples/PlantCare).*

## Why

To show what a form looks like, you normally open the project in Visual Studio, wait for the designer and take a screenshot, one form at a time. Reading `Designer.cs` instead is not much better: it is mostly boilerplate. This script reads that file as text and draws the form from it.

## Output

One `1_<FormName>.png` per form, saved next to its `Designer.cs` file. The `1_` prefix makes it sort near the top in alphabetical order, and leaves `0_` free for files you want before the previews. Each image contains:

- a preview of the form, plus one for each additional tab page
- a list of non-visual components, such as timers
- a table of controls with their type, text, properties set in the designer, and event handlers

`<FormName>` is the name of the file: `MainForm.Designer.cs` becomes `1_MainForm.png`. An existing file with that name is replaced.

## Requirements

- Python 3
- Pillow 10.1 or later

```sh
python -m pip install -r requirements.txt
```

## Usage

```sh
python winforms_preview.py MyProject               # one folder, searched recursively
python winforms_preview.py ProjectA ProjectB       # several folders
python winforms_preview.py */                      # wildcards: every folder here
python winforms_preview.py MyProject -o previews   # all PNGs in one folder
python winforms_preview.py                         # opens a folder picker
```

- `bin`, `obj`, `packages`, `.git` and `.vs` folders are skipped.
- With `-o`, forms with the same name get a number: `1_Form1.png`, `1_Form1_2.png`. The terminal output shows which source file each one came from.
- The exit code is 1 if any form failed.
- On Linux, the folder picker is the GNOME dialog if `zenity` is installed. Otherwise, and on other systems, it uses tkinter. If neither works, the script asks for the path in the terminal.

## Installing on Linux

```sh
install -Dm755 winforms_preview.py ~/.local/bin/winforms-preview
```

If `~/.local/bin` is in your `PATH`, you can then run `winforms-preview MyProject` from any folder. Pillow must be available to the system `python3`.

## Limitations

- Rendering is approximate. Fonts that are not installed are replaced, and unsupported controls are drawn as labeled boxes.
- For forms designed at 125%, 150% or 200% display scaling, the text is enlarged only when the scaling can be recognized, which usually means the form uses the default font.
- Transparency in colors is ignored, except for fully transparent ones.
- System colors are those of the default Windows theme.
- Controls created at runtime are missing: only `InitializeComponent()` is read. Blocks such as `if` or `for` inside it are skipped with a warning.
- The contents of `ToolStripContainer` and the rows of `ListView` are not drawn.
- Unusually large forms, images and tables are reduced or left out to keep memory use in check.
- `Localizable` forms are not supported, because their properties are stored in the `.resx` file. The script prints a warning for them.

The reasons behind the main choices are in [docs/DESIGN.md](docs/DESIGN.md).

## License

[MIT](LICENSE)
