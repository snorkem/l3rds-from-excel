# Lower Thirds Generator

Turn a spreadsheet of names and titles into lower-third graphics, one image per row. It can also turn a subtitle file (STL or SRT) into one image per subtitle.

There are two ways to run it, and they produce the same images:

- **The app** (`l3rds_gui.py`): a window with buttons and color pickers.
- **The command line** (`l3rds_from_excel.py`): better for repeat jobs and scripts.

## Contents

- [Quick start](#quick-start)
- [Install](#install)
- [Set up your spreadsheet](#set-up-your-spreadsheet)
- [Use the app](#use-the-app)
- [Use the command line](#use-the-command-line)
- [Subtitle images](#subtitle-images)
- [Colors](#colors)
- [Output files](#output-files)
- [Troubleshooting](#troubleshooting)

## Quick start

```
pip install -r requirements.txt
python l3rds_gui.py
```

In the app, click **Generate Excel Template**, fill in the template, choose it as the input, pick an output folder, and click **Generate Lower Thirds**.

On macOS and Linux you may need to type `python3` and `pip3` instead of `python` and `pip`.

## Install

1. **Install Python 3.10 or newer** from [python.org/downloads](https://www.python.org/downloads/). On Windows, tick "Add Python to PATH" in the installer.
2. **Get the code.** Download this folder, or clone it:
   ```
   git clone https://github.com/snorkem/l3rds-from-excel.git
   ```
   Keep the files together. Both programs need the `l3rds/` folder next to them.
3. **Install the dependencies.** Open a terminal in the folder and run:
   ```
   pip install -r requirements.txt
   ```

## Set up your spreadsheet

Use an Excel file (`.xlsx`) or a CSV file. Each row becomes one image.

The easiest start is the template, which comes with example rows and an instructions sheet. Create one with the **Generate Excel Template** button in the app, or with:

```
python l3rds_from_excel.py --generate-template template.xlsx
```

Type your rows into the template's **Data** sheet, which is the one the generator reads.

### Columns

Columns are matched by their heading, so the order does not matter. Only one column is required: **Main Text** or **Secondary Text**. Leave any other cell empty to use the app or command-line setting.

| Column | What it does | Example |
| --- | --- | --- |
| Main Text | The larger line, usually a name | `Jane Doe` |
| Secondary Text | The smaller line, usually a title | `Director` |
| Justification | Where the text sits (see below) | `lower left` |
| Main Font, Secondary Font | A font name, a path to a font file, or `Random` | `Helvetica` |
| Main Font Size, Secondary Font Size | Size in points | `72` |
| Main Color, Secondary Color | Text colors | `yellow` |
| Background Color | Image background | `#102030` |
| Bar Color | The bar behind the text | `blue,128` |
| Text Outline | `WIDTH,COLOR` with optional `,OPACITY` | `2,black` |
| Text Shadow | `yes` or `no` | `yes` |
| Shadow Color | Shadow color | `black` |
| Padding | Distance from the image edge, in pixels | `80` |
| Position Offset X, Position Offset Y | Nudge the text, in pixels. Positive moves right and down | `-20` |
| Wrap Text | `yes` to wrap long text onto more lines | `yes` |
| Wrap Padding | Distance from the image edge where text wraps, in pixels. Needed when wrapping is on | `300` |
| File Name | Name for the image file, without extension | `jane_doe_lt` |

### Positions

`lower left`, `lower center`, `lower right`, `upper left`, `upper center`, `upper right`, `center center`.

Capital letters don't matter. Anything else is treated as `lower left`.

## Use the app

Start it from a terminal in the project folder:

```
python l3rds_gui.py
```

1. On **Basic Settings**, choose your spreadsheet and an output folder.
2. Set the image size, fonts, text position, colors and output format.
3. Click **Test (Preview First)** to open the first image in your image viewer.
4. Adjust the settings until the preview looks right.
5. Click **Generate Lower Thirds** to make every image.

| Tab | What is there |
| --- | --- |
| Basic Settings | Input and output, image size, fonts, position, colors, output format |
| Advanced Settings | Letter spacing, text case, wrapping, shadow, outline, bar height, skip existing files, saving and loading settings |
| Logging | How much detail to log, and an optional log file |
| Log | Progress and any errors from the current run |

To reuse a look, save it with **Save Configuration** on the Advanced Settings tab and bring it back later with **Load Configuration**.

## Use the command line

```
python l3rds_from_excel.py input.xlsx output_folder
```

Add `--test` to preview only the first row before making everything:

```
python l3rds_from_excel.py input.xlsx output_folder --test
```

### Common options

| Option | What it does | Default |
| --- | --- | --- |
| `--width`, `--height` | Image size in pixels | 1920 x 1080 |
| `--bg-color` | Background color | `black` |
| `--text-color`, `--secondary-text-color` | Text colors | `white` |
| `--main-font`, `--secondary-font` | Font name or path to a font file | `Arial` |
| `--main-font-size`, `--secondary-font-size` | Size in points | Scaled to the image height |
| `--default-justification` | Position for rows that don't set one | `lower left` |
| `--bar-color` | Bar color, with optional opacity | No bar |
| `--text-shadow` | Add a drop shadow | Off |
| `--text-outline` | Outline as `WIDTH,COLOR` | None |
| `--letter-spacing` | Extra pixels between characters. Negative tightens | 0 |
| `--text-transform` | `upper`, `lower`, `title`, `capitalize`, `swapcase` | `none` |
| `--wrap-text` with `--wrap-padding` | Wrap long text | Off |
| `--transparent` | Transparent background (PNG and TIFF) | Off |
| `--format` | `png`, `jpg` or `tiff` | `png` |
| `--skip-existing` | Leave images that already exist | Off |

For the full list:

```
python l3rds_from_excel.py --help
```

### Examples

A 720p set with a semi-transparent blue bar:

```
python l3rds_from_excel.py credits.xlsx output --width 1280 --height 720 --bar-color "blue,150"
```

Transparent PNGs with a shadow and a white outline:

```
python l3rds_from_excel.py credits.xlsx output --transparent --text-shadow --text-outline "2,white"
```

16-bit TIFFs:

```
python l3rds_from_excel.py credits.xlsx output --format tiff --bit-depth 16
```

### Save and reuse settings

Save the options you like to a file:

```
python l3rds_from_excel.py --width 1280 --height 720 --text-shadow --save-config my_style.json
```

Then load them on later runs:

```
python l3rds_from_excel.py input.xlsx output --config my_style.json
```

Options you type on the command line win over the file. To switch off something the file turns on, use the `--no-` form: `--no-text-shadow`, `--no-transparent`, `--no-wrap-text`, `--no-skip-existing`.

Files saved here also load in the app, and the other way round.

### Logging

| Option | What it does |
| --- | --- |
| `--quiet` | Show only warnings and errors |
| `--verbose` or `--debug` | Show detailed progress |
| `--log-file run.log` | Also write the log to a file |

## Subtitle images

Give the generator an EBU STL (`.stl`) or SubRip (`.srt`) file and it makes one image per subtitle. In the app, set **Input Type** to **Subtitle File**. On the command line:

```
python l3rds_from_excel.py --subtitle-file subtitles.srt output_folder
```

The subtitle text is drawn as the main text, in the default position, using your font, color and effect settings. Italic, bold and color tags in SRT files are removed.

### Frame rate

SRT times are matched one-to-one to timeline timecode, so `01:00:00,000` is `01:00:00:00`. An SRT file does not record its frame rate, so 23.976 is assumed. STL files store their own.

To set it yourself, use **Frame Rate** in the app or `--subtitle-fps`:

```
python l3rds_from_excel.py --subtitle-file subtitles.srt output_folder --subtitle-fps 25
```

Choices are 23.976, 24, 25, 29.97, 30, 50, 59.94 and 60. The 29.97 and 59.94 choices are drop-frame. For a non-drop timeline at those rates, pick 30 or 60.

### File names

Choose with **Filename Format** in the app or `--subtitle-filename-format`:

| Format | Example |
| --- | --- |
| `timecode` (default) | `0001_01-00-05-12_01-00-08-00.png` |
| `text` | `0001_Hello_World.png` |
| `combined` | `0001_01-00-05-12_Hello_World.png` |

## Colors

Colors work the same way in the spreadsheet, the app and the command line.

| Style | Example |
| --- | --- |
| Name | `red`, `dark green`, `light blue` |
| Hex code | `#FF0000` |
| RGB | `255,0,0` |
| Any of these plus opacity, 0 to 255 | `red,128` |

- Two-word names need the space: `dark green`, not `darkgreen`.
- A color in a spreadsheet row wins over the app and command-line settings for that row.
- A color that isn't recognized is an error. Nothing is drawn in a substitute color.
- The bar is invisible unless you give it a color. `blue` is a solid bar and `blue,128` is half transparent.

## Output files

- **Names.** Each image is named after its File Name cell. Without one, the Main Text is used with spaces and punctuation removed, so "Jane Doe" becomes `JaneDoe.png`.
- **Same name twice.** Rows that would share a name get the Secondary Text added, such as `JaneDoe_Director.png` and `JaneDoe_Producer.png`.
- **Formats.** PNG and JPG are 8-bit. TIFF is 16-bit unless you set `--bit-depth 8`.
- **Transparency.** PNG and TIFF only. JPG always has a solid background.
- **Problem rows.** A row with a mistake is reported and skipped. The other rows still generate.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| "Python is not recognized" | Reinstall Python with "Add Python to PATH" ticked, or try `python3`. |
| Syntax errors on startup | Check `python --version`. It must be 3.10 or newer. |
| "Module not found" | Run `pip install -r requirements.txt` again. |
| The app does not open | Run `pip install PyQt5`. |
| Wrong font in the image | The font was not found, so a default was used. Check the spelling or give the full path to the font file. |
| A color is "not recognized" | Fix the color named in the message. See [Colors](#colors). |
| No transparency | Use PNG or TIFF, and turn on the transparent background. |
| Subtitle timecodes are slightly off | Set the frame rate to match your timeline. |
| Accented letters are wrong from an STL file | Export the subtitles as SRT instead. |
| Something else | Run again with `--debug --log-file run.log` and read the log. |
