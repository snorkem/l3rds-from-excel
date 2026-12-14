"""Command-line argument parser for lower thirds generator.

This module provides a unified parser for converting command-line arguments
into configuration objects.
"""

from __future__ import annotations

import argparse
from typing import Any

from l3rds.config.models import (
    DefaultConfig,
    TextConfig,
    ShadowConfig,
    OutlineConfig,
    BarConfig,
    OutputConfig,
)
from l3rds.data.subtitle_loader import SUBTITLE_FRAME_RATES
from l3rds.utils.logger import get_logger

logger = get_logger(__name__)


def _subtitle_frame_rate(value: str) -> float:
    """argparse type for --subtitle-fps: a supported timeline frame rate."""
    try:
        rate = float(value)
    except ValueError:
        rate = None

    # 23.98 is the usual shorthand for 23.976
    if rate == 23.98:
        rate = 23.976

    if rate not in SUBTITLE_FRAME_RATES:
        choices = ", ".join(f"{supported:g}" for supported in SUBTITLE_FRAME_RATES)
        raise argparse.ArgumentTypeError(f"invalid frame rate {value!r} (choose from {choices})")

    return rate


class ConfigParser:
    """Parser for command-line arguments.

    This class creates an argparse parser and converts the parsed arguments
    into a DefaultConfig object.

    Example:
        >>> parser = ConfigParser()
        >>> config = parser.parse_args(['input.xlsx', 'output/'])
    """

    def __init__(self) -> None:
        """Initialize the argument parser."""
        self.parser = self._create_parser()

    def _create_parser(self) -> argparse.ArgumentParser:
        """Create the argument parser with all options.

        Returns:
            Configured ArgumentParser
        """
        parser = argparse.ArgumentParser(
            description="Generate lower third graphics from CSV or Excel data.",
            formatter_class=argparse.RawDescriptionHelpFormatter,
            epilog=self._get_epilog(),
        )

        # Required arguments (unless using --generate-template)
        parser.add_argument("input_file", nargs="?", help="Path to CSV or Excel file")
        parser.add_argument("output_dir", nargs="?", help="Directory to save generated images")

        # Configuration file
        parser.add_argument(
            "--config",
            type=str,
            help="Load settings from JSON configuration file",
        )
        parser.add_argument(
            "--save-config",
            type=str,
            metavar="PATH",
            help="Save current CLI settings to JSON config file and exit",
        )

        # Dimensions
        dims_group = parser.add_argument_group("Dimensions")
        dims_group.add_argument(
            "--width", type=int, default=None, help="Image width (default: 1920)"
        )
        dims_group.add_argument(
            "--height", type=int, default=None, help="Image height (default: 1080)"
        )

        # Colors
        color_group = parser.add_argument_group("Colors")
        color_group.add_argument(
            "--bg-color",
            default=None,
            help="Background color (default: black)",
        )
        color_group.add_argument(
            "--text-color",
            default=None,
            help="Main text color (default: white)",
        )
        color_group.add_argument(
            "--secondary-text-color",
            default=None,
            help="Secondary text color (default: same as text-color)",
        )
        color_group.add_argument(
            "--bar-color",
            default=None,
            help="Lower third bar color with optional alpha (default: black,0)",
        )

        # Font settings
        font_group = parser.add_argument_group("Font Settings")
        font_group.add_argument(
            "--main-font",
            default=None,
            help="Main font name or path to font file (default: Arial)",
        )
        font_group.add_argument(
            "--secondary-font",
            default=None,
            help="Secondary font name or path (default: same as main font)",
        )
        font_group.add_argument(
            "--main-font-size",
            type=int,
            default=None,
            help="Main font size in points (default: auto-calculate from height)",
        )
        font_group.add_argument(
            "--secondary-font-size",
            type=int,
            default=None,
            help="Secondary font size in points (default: auto-calculate from height)",
        )

        # Text settings
        text_group = parser.add_argument_group("Text Settings")
        text_group.add_argument(
            "--letter-spacing",
            type=int,
            default=None,
            help="Character spacing in pixels (default: 0)",
        )
        text_group.add_argument(
            "--vertical-spacing",
            type=int,
            default=None,
            help="Space between main and secondary text in pixels",
        )
        text_group.add_argument(
            "--text-transform",
            default=None,
            choices=["none", "upper", "lower", "title", "capitalize", "swapcase"],
            help="Text case transformation (default: none)",
        )
        text_group.add_argument(
            "--wrap-text",
            action=argparse.BooleanOptionalAction,
            default=None,
            help="Enable text wrapping (--no-wrap-text to turn off a config-file setting)",
        )
        text_group.add_argument(
            "--wrap-padding",
            type=int,
            default=None,
            help="Distance from image border where text wraps in pixels (required if wrapping enabled)",
        )
        text_group.add_argument(
            "--position-offset-x",
            type=int,
            default=None,
            help="Horizontal text position offset in pixels (positive=right, negative=left)",
        )
        text_group.add_argument(
            "--position-offset-y",
            type=int,
            default=None,
            help="Vertical text position offset in pixels (positive=down, negative=up)",
        )
        text_group.add_argument(
            "--default-justification",
            default=None,
            choices=[
                "lower left", "lower center", "lower right",
                "upper left", "upper center", "upper right",
                "center center"
            ],
            help="Default text position/justification (default: lower left)",
        )
        text_group.add_argument(
            "--padding",
            type=int,
            default=None,
            help="Padding from edges in pixels (default: auto-calculate from dimensions)",
        )

        # Effects
        effects_group = parser.add_argument_group("Text Effects")
        effects_group.add_argument(
            "--text-shadow",
            action=argparse.BooleanOptionalAction,
            default=None,
            help="Enable text shadow effect (--no-text-shadow to turn off a config-file setting)",
        )
        effects_group.add_argument(
            "--shadow-offset",
            default=None,
            help="Shadow offset as X,Y in pixels (default: 2,2)",
        )
        effects_group.add_argument(
            "--shadow-blur",
            type=int,
            default=None,
            help="Shadow blur amount 1-100 (default: 20)",
        )
        effects_group.add_argument(
            "--shadow-color",
            default=None,
            help="Shadow color (default: black)",
        )
        effects_group.add_argument(
            "--shadow-opacity",
            type=int,
            default=None,
            help="Shadow opacity 0-255 (default: 128)",
        )
        effects_group.add_argument(
            "--text-outline",
            default=None,
            help="Text outline as WIDTH,COLOR[,ALPHA] (e.g., 2,black,255)",
        )

        # Bar settings
        bar_group = parser.add_argument_group("Bar Settings")
        bar_group.add_argument(
            "--bar-height",
            type=int,
            default=None,
            help="Custom bar height in pixels",
        )
        bar_group.add_argument(
            "--bar-opacity",
            type=int,
            default=None,
            help="Bar transparency 0-255",
        )

        # Output settings
        output_group = parser.add_argument_group("Output Settings")
        output_group.add_argument(
            "--format",
            default=None,
            choices=["png", "jpg", "tiff"],
            help="Output format (default: png)",
        )
        output_group.add_argument(
            "--bit-depth",
            type=int,
            default=None,
            choices=[8, 16],
            help="Bit depth for TIFF images (default: 16). JPG is always 8-bit.",
        )
        output_group.add_argument(
            "--transparent",
            action=argparse.BooleanOptionalAction,
            default=None,
            help="Use transparent background (PNG and TIFF only, ignored for JPG)",
        )
        output_group.add_argument(
            "--skip-existing",
            action=argparse.BooleanOptionalAction,
            default=None,
            help="Skip generation if output file already exists",
        )

        # Subtitle input (alternative to Excel/CSV)
        subtitle_group = parser.add_argument_group("Subtitle Input (alternative to Excel/CSV)")
        subtitle_group.add_argument(
            "--subtitle-file",
            type=str,
            default=None,
            metavar="PATH",
            help="Path to STL or SRT subtitle file (alternative to Excel/CSV input)",
        )
        subtitle_group.add_argument(
            "--subtitle-fps",
            type=_subtitle_frame_rate,
            default=None,
            metavar="FPS",
            help="Timeline frame rate of the subtitle file: "
                 + ", ".join(f"{rate:g}" for rate in SUBTITLE_FRAME_RATES)
                 + ". 29.97 and 59.94 are drop-frame; for a non-drop timeline use 30 or 60. "
                 "(default: read from the STL file; 23.976 for SRT)",
        )
        subtitle_group.add_argument(
            "--subtitle-filename-format",
            type=str,
            default="timecode",
            choices=["timecode", "text", "combined"],
            help="Subtitle image filename format: 'timecode' (0001_01-00-05-12_01-00-08-00), "
                 "'text' (0001_Hello_World), or 'combined' (0001_01-00-05-12_Hello_World) (default: timecode)",
        )

        # Modes and logging
        mode_group = parser.add_argument_group("Modes and Logging")
        mode_group.add_argument(
            "--test",
            action="store_true",
            help="Preview only the first image to check settings",
        )
        mode_group.add_argument(
            "--debug",
            action="store_true",
            help="Show detailed debug information",
        )
        mode_group.add_argument(
            "--verbose",
            action="store_true",
            help="Enable verbose logging output",
        )
        mode_group.add_argument(
            "--quiet",
            action="store_true",
            help="Minimize logging output",
        )
        mode_group.add_argument(
            "--log-file",
            type=str,
            default=None,
            help="Write log output to file",
        )
        mode_group.add_argument(
            "--generate-template",
            type=str,
            metavar="OUTPUT_FILE",
            default=None,
            help="Generate Excel template file and exit (e.g., template.xlsx)",
        )

        return parser

    def _get_epilog(self) -> str:
        """Get epilog text for help message.

        Returns:
            Epilog text
        """
        return """
Excel/CSV Format:
  Columns are matched by their heading, so the order does not matter.
  Each row becomes one image.

  Required (at least one of):
    Main Text      - Primary text (typically a name)
    Secondary Text - Secondary text (typically a title)

  Optional columns (an empty cell uses the command-line setting):
    - Justification (e.g. "lower left", "upper center", "center center")
    - Main Font, Secondary Font, Main Font Size, Secondary Font Size
    - Main Color, Secondary Color, Background Color, Bar Color
    - Text Outline, Text Shadow, Shadow Color
    - Padding, Position Offset X, Position Offset Y
    - Wrap Text, Wrap Padding, File Name

  Note: A value in a row overrides the command-line option for that row.
  Text Shadow and Wrap Text can turn the effect on for a row, not off.
  Use --generate-template for a spreadsheet with examples and instructions.

Examples:
  Generate Excel template (no input/output required):
    python l3rds_from_excel.py --generate-template template.xlsx

  Generate subtitle images from STL file:
    python l3rds_from_excel.py --subtitle-file subtitles.stl output/

  Generate subtitle images from SRT file:
    python l3rds_from_excel.py --subtitle-file subtitles.srt output/

  SRT file from a 25 fps timeline (SRT assumes 23.976 unless told):
    python l3rds_from_excel.py --subtitle-file subtitles.srt output/ \\
      --subtitle-fps 25

  Subtitle images with text-based filenames:
    python l3rds_from_excel.py --subtitle-file subtitles.stl output/ \\
      --subtitle-filename-format text

  Basic usage (Excel/CSV):
    python l3rds_from_excel.py input.xlsx output/

  Custom dimensions and colors:
    python l3rds_from_excel.py input.xlsx output/ --width 1280 --height 720 \\
      --bg-color black --text-color white --bar-color "blue,150"

  With text effects:
    python l3rds_from_excel.py input.xlsx output/ --text-shadow \\
      --shadow-color black --text-outline "2,white"

  Test mode (preview first image):
    python l3rds_from_excel.py input.xlsx output/ --test

  Using configuration file:
    python l3rds_from_excel.py input.xlsx output/ --config settings.json

  16-bit TIFF for professional workflows:
    python l3rds_from_excel.py input.xlsx output/ --format tiff --bit-depth 16
"""

    def parse_args(self, args: list[str] | None = None) -> tuple[DefaultConfig, dict[str, Any]]:
        """Parse command-line arguments.

        Args:
            args: Arguments to parse (None = use sys.argv)

        Returns:
            Tuple of (config, extra_args) where extra_args contains
            input_file, output_dir, and test mode flag

        Example:
            >>> parser = ConfigParser()
            >>> config, extra = parser.parse_args(['input.xlsx', 'output/'])
        """
        parsed = self.parser.parse_args(args)

        # Load base config from file if specified
        if parsed.config:
            logger.info(f"Loading configuration from {parsed.config}")
            config = DefaultConfig.from_json(parsed.config)
        else:
            config = DefaultConfig()

        # Override with the command-line arguments that were actually given
        self._apply_args_to_config(config, parsed)

        # In subtitle mode the only positional is the output directory, but
        # argparse binds a lone positional to input_file - move it across.
        input_file = parsed.input_file
        output_dir = parsed.output_dir
        if parsed.subtitle_file and output_dir is None and input_file is not None:
            output_dir, input_file = input_file, None

        # Extra arguments not in DefaultConfig
        extra_args = {
            "input_file": input_file,
            "output_dir": output_dir,
            "test_mode": parsed.test,
            "generate_template": parsed.generate_template,
            "subtitle_file": parsed.subtitle_file,
            "subtitle_filename_format": parsed.subtitle_filename_format,
            "subtitle_fps": parsed.subtitle_fps,
            "save_config": parsed.save_config,
        }

        return config, extra_args

    def _apply_args_to_config(self, config: DefaultConfig, args: argparse.Namespace) -> None:
        """Apply parsed arguments to configuration object.

        Only options the user actually passed are applied; everything else
        keeps the value already in the config (from --config or the defaults).

        Args:
            config: Configuration to modify
            args: Parsed arguments
        """
        def set_if_given(target: object, attr: str, value: Any) -> None:
            """Set an attribute only when the option was passed on the command line.

            Options default to None, so values loaded from --config (or the
            DefaultConfig defaults) survive unless explicitly overridden.
            """
            if value is not None:
                setattr(target, attr, value)

        # Basic settings
        set_if_given(config, "width", args.width)
        set_if_given(config, "height", args.height)
        set_if_given(config, "bg_color", args.bg_color)

        # Logging
        if args.quiet:
            config.log_level = "WARNING"
        elif args.verbose or args.debug:
            config.log_level = "DEBUG"

        if args.debug:
            config.debug = True
        set_if_given(config, "log_file", args.log_file)

        # Text configuration
        set_if_given(config.text, "text_color", args.text_color)
        set_if_given(config.text, "secondary_text_color", args.secondary_text_color)
        set_if_given(config.text, "letter_spacing", args.letter_spacing)
        set_if_given(config.text, "vertical_spacing", args.vertical_spacing)
        set_if_given(config.text, "text_transform", args.text_transform)
        set_if_given(config.text, "wrap_text", args.wrap_text)
        set_if_given(config.text, "wrap_padding", args.wrap_padding)
        set_if_given(config.text, "position_offset_x", args.position_offset_x)
        set_if_given(config.text, "position_offset_y", args.position_offset_y)

        # Font configuration
        set_if_given(config.text, "main_font", args.main_font)
        set_if_given(config.text, "secondary_font", args.secondary_font)
        set_if_given(config.text, "main_font_size", args.main_font_size)
        set_if_given(config.text, "secondary_font_size", args.secondary_font_size)

        # Position configuration
        set_if_given(config, "default_justification", args.default_justification)
        set_if_given(config, "padding", args.padding)

        # Shadow configuration
        set_if_given(config.text.shadow, "enabled", args.text_shadow)
        if args.shadow_offset:
            parts = args.shadow_offset.split(",")
            if len(parts) >= 1:
                config.text.shadow.offset_x = int(parts[0])
            if len(parts) >= 2:
                config.text.shadow.offset_y = int(parts[1])

        set_if_given(config.text.shadow, "blur", args.shadow_blur)
        set_if_given(config.text.shadow, "color", args.shadow_color)
        set_if_given(config.text.shadow, "opacity", args.shadow_opacity)

        # Outline configuration
        if args.text_outline:
            config.text.outline = OutlineConfig.from_string(args.text_outline)

        # Bar configuration
        set_if_given(config.bar, "color", args.bar_color)
        set_if_given(config.bar, "height", args.bar_height)
        set_if_given(config.bar, "opacity", args.bar_opacity)

        # Output configuration
        set_if_given(config.output, "format", args.format)
        set_if_given(config.output, "bit_depth", args.bit_depth)
        set_if_given(config.output, "transparent", args.transparent)
        set_if_given(config.output, "skip_existing", args.skip_existing)

        # Enforce JPG format constraints
        if config.output.format.lower() in ("jpg", "jpeg"):
            if config.output.bit_depth != 8:
                logger.warning(
                    f"JPG format does not support {config.output.bit_depth}-bit depth. "
                    f"Forcing to 8-bit."
                )
                config.output.bit_depth = 8

            if config.output.transparent:
                logger.warning(
                    "JPG format does not support transparency. "
                    "Disabling transparent background."
                )
                config.output.transparent = False
