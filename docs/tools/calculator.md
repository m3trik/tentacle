# Calculator

![The Calculator panel: the display, the keypad, and the animation and unit groups](images/calculator.png)

<!-- help:calculator -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Expression-based calculator with unit conversion and scene time helpers.

**Expression entry**

- Type, or click the keys, to build an expression in the display; keys insert at the cursor.
- Press **=** or <kbd>Enter</kbd> to evaluate. The footer keeps the expression that gave the result.
- After a result, a number key starts over and an operator key continues from it.
- Standard math operators plus functions: `sin`, `cos`, `tan`, `sqrt`, `pow`, `pi`, etc.
- An expression that can't be evaluated stays in the display, marked, with the reason in the footer.

**Unit conversion**

- Pick **From** and **To** units (mm, cm, m, km, in, ft, yd, mi); the arrow swaps them.
- Press **Convert** to convert the current display value.

**Animation helpers**

- **Get FPS** — read the scene's frame rate.
- **Get Time** — read the current frame.
- **Frames → Sec** / **Sec → Frames** — convert the display value using the scene FPS.
<!-- /help:calculator -->

Opened from the Utilities menu (**Calc**), in Maya and Blender.

## How it behaves

- **The footer is the tape**: it keeps the expression that gave the result on display.
- **An expression it cannot read stays put**, marked, with the reason in the footer, so nothing is retyped.
- **Animation Tools** convert frames and seconds at the scene's frame rate, and read the current frame.
- **Unit Conversion** converts between length units, and swaps the two with one button.
