# Design decisions

Why the script works the way it does. For usage and limitations, see the [README](../README.md).

## Overview

`find_designers` → `parse_designer` → `render_form` and `draw_table` → `compose` → `save_png`

Everything is in `winforms_preview.py`, and Pillow is the only required dependency, so installing means copying one file.

## Reading the code

- **Projects are never built or run.** The `Designer.cs` file is read as text. This works without Visual Studio or .NET, and no student code is executed. The cost is that anything created at runtime is missing.
- **A small tokenizer and expression parser, not a C# parser.** The designer generates a narrow subset of C#: assignments, `Add` and `AddRange` calls, and event handlers. Both the classic style (`this.button1`, full type names) and the .NET 6+ style are reduced to the same names, so nothing after the parser needs to know which one was used.
- **Only plain statements are applied.** Blocks such as `if` and `for` are skipped with a warning, because their result cannot be known without running the code.
- **The last parent wins** when a control is added to several containers, as in WinForms. Additions that would put a container inside itself are ignored.

## Drawing

- **Coordinates are designer pixels.** `Canvas` multiplies them by `SCALE` (2), so that text stays sharp when the image is enlarged or printed.
- **Saved positions are used as they are.** The designer writes the final `Location` and `Size` even for docked and anchored controls, so there is no layout engine.
- **Font, background and text color are inherited** from the parent, as in WinForms. Input controls such as `TextBox` keep their own default colors.
- **Every tab page is shown.** A `TabControl` hides all pages but one, so each additional page gets its own preview, with the outer tabs selected when tab controls are nested.
- **Display scaling is inferred only from known values.** Positions are saved in the pixels of the designer's display scaling, while font sizes are in points. `AutoScaleDimensions` reveals the scaling, but it also changes with the form's font. Only the pairs in `DESIGNED_AT` (default fonts) and `AutoScaleMode.Dpi` are therefore trusted, and anything else is drawn at 100%.

## Untrusted input

Projects come from other people, so a broken or malicious one must not cause damage or stop the others.

- **Output files are created new.** `save_png` deletes an existing file and creates another. Writing in place would follow a symlink planted in the project and overwrite its target.
- **Embedded images are limited to common formats** (`IMAGE_FORMATS`). In particular, Pillow would run Ghostscript on EPS data.
- **Sizes are capped** by the `MAX_*` constants, which are well above normal forms.
- **Parsing time stays proportional to file size.** Unterminated comments and strings end at the end of the file or line, and very long expressions are rejected.
- **Only regular files are read,** since a named pipe would block the script.
- **Failures stay local.** A control that cannot be drawn becomes a warning, and a form that fails does not stop the others. The exit code is then 1.

## Output

- **PNG** is lossless and opens everywhere, including in word processors. For the example image, lossless WebP was about four times smaller but is less widely supported. JPEG was larger and blurs text.
- **The `1_` prefix** puts previews near the top of a folder and leaves `0_` free for files that should come first. Version 1.0 used `0_`.
- **Names come from the file, not the class,** so a preview is easy to match to its source. With `-o`, duplicate names get a number.
- **All labels are in English.**

## Folder picker

On Linux the order is the GNOME dialog (through `zenity`), then tkinter, then a terminal prompt. Fedora packages tkinter separately from Python, so it cannot be assumed. Other systems start with tkinter.

`zenity` returns the same exit code for "cancelled" and "no display", so the error text is used to tell them apart. Cancelling ends the script and does not open the next dialog.
